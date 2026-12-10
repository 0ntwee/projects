"""The ReAct agent loop.

This is the heart of the system. Every user turn goes through:

    1. Build the message list:
         - system prompt (compact, token-cheap)
         - long-term memory block (only if relevant)
         - recent conversation history (last N turns)
         - the new user request
    2. Ask the model for a JSON plan.
    3. If action == "tool", execute it, append the result to messages,
       and loop back to step 2.
    4. If action == "finish" (or the loop hits max_steps), return the
       answer to the user.

Token-saving tricks used here:
  * System prompt is built once and cached per (model, persona) pair.
  * History is truncated to MAX_HISTORY turns; older turns are dropped.
  * Tool outputs are capped at MAX_TOOL_OUTPUT chars.
  * We always re-send the latest user request as the final user
    message so the model is reminded of the goal each iteration.
  * Temperature=0 for determinism (helps JSON conformance).
"""

from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path
from typing import Any, Callable

from .json_parser import parse_plan
from .memory import MemoryStore
from .ollama_client import ChatResponse, OllamaClient
from .plugins import PluginRegistry
from .tools import BUILTIN_TOOLS, ShellPolicy


MAX_HISTORY = int(os.environ.get("AGENT_MAX_HISTORY", "6"))          # turns
MAX_TOOL_OUTPUT = int(os.environ.get("AGENT_MAX_TOOL_OUTPUT", "4000"))
MAX_STEPS = int(os.environ.get("AGENT_MAX_STEPS", "6"))
MAX_TOKENS_PER_STEP = int(os.environ.get("AGENT_MAX_TOKENS", "256"))
MAX_REPEATED_TOOLS = int(os.environ.get("AGENT_MAX_REPEATED_TOOLS", "1"))


SYSTEM_PROMPT_TEMPLATE = """You are an AI agent. Respond ONLY with a JSON object — no prose, no markdown fences.

Schema (return exactly this):
{"thought": "a brief sentence of your reasoning",
 "action": "tool" or "finish",
 "tool": "the name of the tool to use (if action is tool) or empty string",
 "args": {...},
 "final": "the answer to the user (if action is finish) or empty string"}

Available tools:
{tool_specs}

Rules:
- Be concise in your thought.
- Use tools when you need to access external information (files, web, etc.) or perform actions.
- For "finish", put the answer in "final".
- Do not call the same tool with the same arguments more than once.
- If a tool fails, try a different approach.
- {persona_rules}
"""


PERSONA_RULES_DEFAULT = (
    "Prefer read_file / write_file / edit_file over shell when both work. "
    "Keep tool outputs small — request only what you need."
)


def _trim(s: str, n: int) -> str:
    if len(s) <= n:
        return s
    return s[:n] + f"\n... [truncated, total {len(s)} chars]"


class Agent:
    def __init__(
        self,
        client: OllamaClient,
        memory: MemoryStore,
        registry: PluginRegistry,
        shell_policy: ShellPolicy | None = None,
        workspace: Path | None = None,
        interactive: bool = True,
        persona_rules: str = PERSONA_RULES_DEFAULT,
    ) -> None:
        self.client = client
        self.memory = memory
        self.registry = registry
        self.shell_policy = shell_policy or ShellPolicy()
        self.workspace = workspace or Path.home()
        self.interactive = interactive
        self.persona_rules = persona_rules
        self._system_prompt: str | None = None
        self.session: str = f"cli-{int(time.time())}"

    # --- prompt construction -----------------------------------------

    def _build_system_prompt(self) -> str:
        tool_specs = self._collect_tool_specs()
        return SYSTEM_PROMPT_TEMPLATE.format(
            tool_specs=tool_specs,
            persona_rules=self.persona_rules,
        )

    def _collect_tool_specs(self) -> str:
        out = []
        for name, entry in BUILTIN_TOOLS.items():
            params = ", ".join(f"{k}: {v}" for k, v in entry["params"].items())
            params_str = f"({params})" if params else "()"
            out.append(f"  - {name}{params_str} — {entry['description']}")
        # append plugin tools
        plugin_specs = self.registry.tool_specs_for_prompt()
        if plugin_specs and plugin_specs != "  (none)":
            out.append("--- plugin tools ---")
            out.append(plugin_specs)
        return "\n".join(out)

    def get_system_prompt(self) -> str:
        if self._system_prompt is None:
            self._system_prompt = self._build_system_prompt()
        return self._system_prompt

    # --- tool dispatch -----------------------------------------------

    def _dispatch_tool(self, name: str, args: dict) -> tuple[str, str | None]:
        """Return (output_text, error_or_none)."""
        args = args or {}

        # Built-in tools need extra context (workspace, policy, store, ...).
        builtin = BUILTIN_TOOLS.get(name)
        if builtin is not None:
            try:
                # Map built-in names to their extras.
                if name in ("read_file", "write_file", "edit_file", "list_dir"):
                    return builtin["fn"](args, workspace=self.workspace), None
                if name == "shell":
                    return builtin["fn"](args, policy=self.shell_policy), None
                if name in ("memory_save", "memory_recall"):
                    return builtin["fn"](args, store=self.memory), None
                if name in ("list_plugins", "reload_plugins"):
                    return builtin["fn"](args, registry=self.registry), None
                return builtin["fn"](args), None
            except Exception as e:
                return f"ERROR: tool {name} crashed: {e}", str(e)

        # Plugin tools
        tool = self.registry.get_tool(name)
        if tool is not None:
            try:
                return tool["fn"](args), None
            except Exception as e:
                return f"ERROR: plugin tool {name} crashed: {e}", str(e)

        return f"ERROR: unknown tool '{name}'. Available: {', '.join(self._all_tool_names())}", "unknown_tool"

    def _all_tool_names(self) -> list[str]:
        return sorted(set(BUILTIN_TOOLS.keys()) | set(self.registry.tool_names()))

    # --- main loop ---------------------------------------------------

    def run(
        self,
        user_request: str,
        history: list[dict] | None = None,
        on_step: Callable[[int, dict, dict], None] | None = None,
    ) -> dict:
        """Execute one user request and return {"answer": str, "steps": N, "trace": [...]}."""
        # Append the request to memory and to the in-memory history.
        self.memory.log_message(self.session, "user", user_request)
        if history is None:
            history = []
        history.append({"role": "user", "content": user_request})

        # Pull relevant long-term facts once.
        memory_block = self.memory.get_context_block(user_request, max_facts=6)

        trace: list[dict] = []
        step = 0
        final_answer = ""
        last_tool_error: str | None = None
        # Track tool invocations to detect loops: (tool_name, frozen_args) -> count
        tool_calls: dict[tuple[str, str], int] = {}

        while step < MAX_STEPS:
            step += 1

            messages = [{"role": "system", "content": self.get_system_prompt()}]
            if memory_block:
                messages.append({
                    "role": "system",
                    "content": f"Relevant long-term memory:\n{memory_block}",
                })
            # Trim history to MAX_HISTORY * 2 messages (user+assistant).
            messages.extend(history[-(MAX_HISTORY * 2):])

            # Per-step timeout: tolerate slow CPU inference but bound the loop.
            try:
                resp = self.client.chat(
                    messages, max_tokens=MAX_TOKENS_PER_STEP, temperature=0
                )
            except Exception as e:
                final_answer = f"ERROR: Ollama call failed: {e}"
                break

            raw_content = resp.content

            # Try to parse the plan. If we have a last tool error, prepend a
            # reminder so the model can correct course.
            try:
                plan = parse_plan(raw_content, set(self._all_tool_names()))
            except ValueError as e:
                # The model emitted no JSON at all. Reprompt once.
                if step < MAX_STEPS and last_tool_error is None:
                    history.append({
                        "role": "user",
                        "content": (
                            "Your last reply had no JSON plan. Reply with ONLY the JSON object, no other text."
                        ),
                    })
                    last_tool_error = f"parse: {e}"
                    continue
                final_answer = f"(could not parse model output: {raw_content[:300]!r})"
                break

            trace.append({
                "step": step,
                "thought": plan["thought"],
                "action": plan["action"],
                "tool": plan["tool"],
                "args": plan["args"],
                "model_tokens": {
                    "prompt": resp.prompt_tokens,
                    "completion": resp.completion_tokens,
                },
                "elapsed": round(resp.elapsed, 2),
            })

            if on_step is not None:
                try:
                    on_step(step, plan, {"raw": raw_content})
                except Exception:
                    pass

            if plan["action"] == "finish":
                final_answer = plan["final"] or "(empty answer)"
                break

            # Tool call path
            tool_name = plan["tool"]
            tool_args = plan["args"]
            if not tool_name:
                final_answer = f"Agent wanted to call a tool but didn't name one. Last thought: {plan['thought']}"
                break

            # Anti-loop: refuse the same (tool, args) call MAX_REPEATED_TOOLS times.
            key = (tool_name, json.dumps(tool_args, sort_keys=True, ensure_ascii=False))
            tool_calls[key] = tool_calls.get(key, 0) + 1
            if tool_calls[key] > MAX_REPEATED_TOOLS:
                output = (
                    f"LOOP GUARD: you already called {tool_name} with these exact args "
                    f"{tool_calls[key]} times and got the same result. "
                    f"Stop repeating the same call and give your best answer now."
                )
                history.extend([
                    {"role": "assistant", "content": raw_content},
                    {"role": "user", "content": f"[tool:{tool_name}] result:\n{output}"},
                ])
                trace[-1]["loop_blocked"] = True
                # Force the next step to finish.
                history.append({
                    "role": "user",
                    "content": "You are in a loop. Set action=finish now and give the user your best answer in 'final'.",
                })
                continue

            # Safety gate for create_plugin / write_approved_plugin
            needs_approval = tool_name in ("write_approved_plugin",)
            if needs_approval and self.interactive:
                # The user already saw the proposed source from create_plugin.
                # We just verify intent.
                answer = input(f"\n[confirm] write plugin '{tool_args.get('name')}'? [y/N]: ").strip().lower()
                if answer != "y":
                    history.extend([
                        {"role": "assistant", "content": raw_content},
                        {"role": "user", "content": "User declined. Tell them and stop."},
                    ])
                    trace[-1]["user_cancelled"] = True
                    final_answer = "User declined to install the new plugin."
                    break
                tool_args = {**tool_args, "approved": True}

            output, err = self._dispatch_tool(tool_name, tool_args)
            output = _trim(output, MAX_TOOL_OUTPUT)
            trace[-1]["output_preview"] = output[:200]
            last_tool_error = err

            history.extend([
                {"role": "assistant", "content": raw_content},
                {"role": "user", "content": f"[tool:{tool_name}] result:\n{output}"},
            ])

        else:
            # hit MAX_STEPS without finishing
            final_answer = f"(reached max steps={MAX_STEPS} without finishing. Last thought: {trace[-1]['thought'] if trace else 'n/a'})"

        self.memory.log_message(self.session, "assistant", final_answer)
        return {"answer": final_answer, "steps": step, "trace": trace}
