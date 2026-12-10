#!/usr/bin/env python3
"""LocalAgent CLI.

Usage:
    agent chat                    # start a REPL
    agent run "do something"      # one-shot, print answer
    agent plugins                 # list loaded plugins + tools
    agent plugins reload         # reload ~/agent/plugins/
    agent memory list             # list long-term facts
    agent memory search QUERY     # search facts
    agent memory add "FACT"       # add a fact
    agent memory sessions         # list past sessions
    agent stats                   # token usage

Environment:
    OLLAMA_HOST         default http://localhost:11434
    AGENT_MODEL         default qwen2.5:1.5b-instruct-q4_K_M
    AGENT_BASE_DIR      default ~/agent
    AGENT_EXTRA_SHELL_CMDS  comma-separated allow-list additions
    AGENT_DENY_SHELL_CMDS   comma-separated removals from the default deny list
    AGENT_ALLOW_DANGEROUS   if "1", allow `rm` and skip interactive confirmations
"""

from __future__ import annotations

import argparse
import os
import shlex
import sys
import time
from pathlib import Path


def _base_dir() -> Path:
    return Path(os.environ.get("AGENT_BASE_DIR") or Path.home() / "agent").resolve()


def _model() -> str:
    return os.environ.get("AGENT_MODEL", "qwen2.5:1.5b-instruct-q4_K_M")


def _shell_policy():
    from core.tools import ShellPolicy
    extra = [s.strip() for s in os.environ.get("AGENT_EXTRA_SHELL_CMDS", "").split(",") if s.strip()]
    deny = [s.strip() for s in os.environ.get("AGENT_DENY_SHELL_CMDS", "").split(",") if s.strip()]
    allow_dangerous = os.environ.get("AGENT_ALLOW_DANGEROUS") == "1"
    return ShellPolicy(extra_allow=extra, deny=deny, allow_dangerous=allow_dangerous)


def _build_agent(interactive: bool = True):
    from core import Agent, MemoryStore, OllamaClient, PluginRegistry
    base = _base_dir()
    memory = MemoryStore(base / "memory.db")
    client = OllamaClient(model=_model())
    if not client.is_alive():
        print(f"[!] Cannot reach Ollama at {client.host}. Is it running?")
        sys.exit(2)
    registry = PluginRegistry(base)
    errors = registry.load_all()
    if errors:
        for e in errors:
            print(f"[plugin error]\n{e}\n")
    return Agent(
        client=client,
        memory=memory,
        registry=registry,
        shell_policy=_shell_policy(),
        workspace=base,
        interactive=interactive,
    )


# ---------------------------------------------------------------------------
# Subcommands
# ---------------------------------------------------------------------------


def cmd_run(args) -> int:
    agent = _build_agent(interactive=False)
    if not args.request:
        print("Usage: agent run <request>")
        return 2
    request = " ".join(args.request)
    print(f"[model]   {_model()}")
    print(f"[request] {request}\n")
    t0 = time.time()
    result = agent.run(request)
    dt = time.time() - t0
    print(f"\n[answer in {result['steps']} step(s), {dt:.1f}s]\n{result['answer']}\n")
    print(_format_stats(agent))
    return 0


def cmd_chat(args) -> int:
    agent = _build_agent(interactive=True)
    print(f"LocalAgent REPL — model: {agent.client.model}")
    print(f"Workspace: {agent.workspace}")
    print(f"Tools: {len(agent._all_tool_names())} available. Type /help for commands.\n")
    history: list[dict] = []
    session_name = args.session or f"repl-{int(time.time())}"
    agent.session = session_name
    while True:
        try:
            user = input("agent> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if not user:
            continue
        if user.startswith("/"):
            if _handle_repl_command(user, agent, history):
                continue
            else:
                break
        result = agent.run(user, history=history)
        print(f"\n[step {result['steps']}]\n{result['answer']}\n")
        # Keep history manageable.
        history.extend([
            {"role": "user", "content": user},
            {"role": "assistant", "content": result["answer"]},
        ])
        if len(history) > 30:
            history = history[-30:]
    return 0


def _handle_repl_command(line: str, agent, history) -> bool:
    """Return True to continue REPL, False to exit."""
    parts = shlex.split(line)
    cmd = parts[0].lower()
    if cmd in ("/quit", "/exit", "/q"):
        return False
    if cmd in ("/help", "/h", "/?"):
        print("""\
/help                 show this help
/stats                token usage
/memory               show long-term memory
/plugins              list loaded plugins
/reload               reload plugins
/forget               clear in-memory history
/quit                 exit""")
        return True
    if cmd == "/stats":
        print(_format_stats(agent))
        return True
    if cmd == "/memory":
        for f in agent.memory.list_facts(limit=20):
            print(f"  #{f['id']}: {f['fact']}")
        return True
    if cmd == "/plugins":
        for p in agent.registry.list_plugins():
            print(f"  - {p['name']}: {p['description']}")
            for t in p['tools']:
                print(f"      tool: {t}")
        return True
    if cmd == "/reload":
        errors = agent.registry.reload_all()
        print(f"reloaded; {len(agent.registry.list_plugins())} plugins active")
        for e in errors:
            print(f"  error: {e}")
        return True
    if cmd == "/forget":
        history.clear()
        print("history cleared")
        return True
    print(f"unknown command: {cmd}. Try /help.")
    return True


def cmd_plugins(args) -> int:
    from core import PluginRegistry
    base = _base_dir()
    registry = PluginRegistry(base)
    if args.action == "reload":
        errors = registry.load_all()
        print(f"reloaded; {len(registry.list_plugins())} plugins active")
        for e in errors:
            print(f"  error: {e}")
        return 0
    # default: list
    registry.load_all()
    plugins = registry.list_plugins()
    if not plugins:
        print(f"No plugins in {base/'plugins'}")
        return 0
    for p in plugins:
        print(f"- {p['name']}: {p['description']}")
        print(f"    path: {p['path']}")
        for t in p['tools']:
            print(f"    tool: {t}")
    print(f"\nall tool names: {', '.join(registry.tool_names())}")
    return 0


def cmd_memory(args) -> int:
    from core import MemoryStore
    base = _base_dir()
    mem = MemoryStore(base / "memory.db")
    if args.action == "list":
        facts = mem.list_facts(limit=200)
        if not facts:
            print("No facts in long-term memory.")
            return 0
        for f in facts:
            print(f"#{f['id']:>4}  {f['created']:.0f}  {f['fact']}")
        return 0
    if args.action == "search":
        if not args.query:
            print("Usage: agent memory search QUERY")
            return 2
        for f in mem.search_facts(" ".join(args.query)):
            print(f"#{f['id']:>4}  {f['fact']}")
        return 0
    if args.action == "add":
        fact = " ".join(args.fact or [])
        if not fact:
            print("Usage: agent memory add \"FACT TEXT\"")
            return 2
        fid = mem.add_fact(fact, source="user")
        print(f"saved fact #{fid}")
        return 0
    if args.action == "sessions":
        for s in mem.list_sessions():
            print(f"  {s['session']:>30}  msgs={s['n']:>3}  last={time.strftime('%Y-%m-%d %H:%M', time.localtime(s['last']))}")
        return 0
    print("memory actions: list, search, add, sessions")
    return 2


def cmd_stats(_args) -> int:
    agent = _build_agent(interactive=False)
    print(_format_stats(agent))
    return 0


def _format_stats(agent) -> str:
    s = agent.client.stats()
    return (
        f"[stats] model={s['model']} requests={s['requests']} "
        f"prompt={s['prompt_tokens']} completion={s['completion_tokens']} "
        f"total={s['total_tokens']} elapsed={s['elapsed_sec']}s "
        f"tps={s['tokens_per_sec']}"
    )


# ---------------------------------------------------------------------------
# Argument parser
# ---------------------------------------------------------------------------


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="agent",
        description="LocalAgent — small autonomous agent over Ollama.",
    )
    sub = p.add_subparsers(dest="cmd", required=True)

    pr = sub.add_parser("run", help="one-shot request")
    pr.add_argument("request", nargs=argparse.REMAINDER)
    pr.set_defaults(func=cmd_run)

    pc = sub.add_parser("chat", help="start REPL")
    pc.add_argument("--session", help="session name to use / resume")
    pc.set_defaults(func=cmd_chat)

    pp = sub.add_parser("plugins", help="manage plugins")
    pp.add_argument("action", nargs="?", default="list",
                    choices=["list", "reload"])
    pp.set_defaults(func=cmd_plugins)

    pm = sub.add_parser("memory", help="manage long-term memory")
    pm.add_argument("action", choices=["list", "search", "add", "sessions"])
    pm.add_argument("query", nargs=argparse.REMAINDER)
    pm.set_defaults(func=cmd_memory)

    ps = sub.add_parser("stats", help="show token usage")
    ps.set_defaults(func=cmd_stats)

    return p


def main() -> int:
    args = build_parser().parse_args()
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
