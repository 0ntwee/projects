"""Robust JSON parser for small-model outputs.

The 1.5B model follows our schema well but occasionally:
  * adds commentary after the JSON
  * uses unescaped quotes inside string values (e.g. shell commands)
  * truncates the response
  * wraps the JSON in ```json fences

This module extracts the first complete-looking JSON object and applies
progressive repairs so the ReAct loop can keep going.

Repair order (cheapest first):
  1. strip markdown fences
  2. find the outermost {...} block
  3. try json.loads
  4. if it fails, attempt to close truncated strings/braces
  5. if it still fails, fall back to a regex extraction of key fields
"""

from __future__ import annotations

import json
import re
from typing import Any


_FENCE_RE = re.compile(r"^```(?:json)?\s*|\s*```$", re.MULTILINE)


def _strip_fences(text: str) -> str:
    text = text.strip()
    if text.startswith("```"):
        text = _FENCE_RE.sub("", text, count=2)
    return text.strip()


def _extract_object(text: str) -> str | None:
    """Find the outermost balanced { ... } block."""
    start = text.find("{")
    if start == -1:
        return None
    depth = 0
    in_str = False
    esc = False
    for i in range(start, len(text)):
        c = text[i]
        if esc:
            esc = False
            continue
        if c == "\\":
            esc = True
            continue
        if c == '"':
            in_str = not in_str
            continue
        if in_str:
            continue
        if c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
            if depth == 0:
                return text[start : i + 1]
    # Truncated — return what we have; the closer will try to fix it.
    return text[start:]


def _attempt_close(text: str) -> str:
    """Append missing closing braces / quotes if a value was truncated."""
    in_str = False
    esc = False
    open_braces = 0
    for c in text:
        if esc:
            esc = False
            continue
        if c == "\\":
            esc = True
            continue
        if c == '"':
            in_str = not in_str
            continue
        if in_str:
            continue
        if c == "{":
            open_braces += 1
        elif c == "}":
            open_braces -= 1
    suffix = ""
    if in_str:
        if text.endswith("\\"):
            suffix += '"'
        else:
            suffix += '"'
    while open_braces > 0:
        suffix += "}"
        open_braces -= 1
    return text + suffix


_FALLBACK_FIELDS = ("thought", "action", "tool", "args", "final")


def _regex_fallback(text: str) -> dict:
    """Last-resort extraction of key fields using regex."""
    out: dict[str, Any] = {}
    for field in _FALLBACK_FIELDS:
        m = re.search(
            rf'"{re.escape(field)}"\s*:\s*("((?:\\.|[^"\\])*)"|([^",}}\s]+))',
            text,
        )
        if not m:
            continue
        val = m.group(2) if m.group(2) is not None else m.group(3)
        if isinstance(val, str):
            try:
                val = val.encode("utf-8").decode("unicode_escape")
            except Exception:
                pass
        out[field] = val
    if "args" not in out:
        out["args"] = {}
    if "action" not in out:
        out["action"] = "finish"
    return out


def _normalize(plan: dict, known_tools: set[str] | None = None) -> dict:
    """Fill in defaults and coerce types.

    The 1.5B model sometimes uses action="<tool_name>" instead of
    action="tool" with a separate tool field. We normalise both.
    """
    action = str(plan.get("action", "")).strip().lower() or "finish"
    tool = str(plan.get("tool", "")).strip()

    # The 1.5B model often emits {"tool": "X", "args": {...}} without an
    # "action" field. If a tool is named, default to a tool call.
    if not action or action == "finish":
        if tool:
            action = "tool"
    if action in ("finish", "final", "answer", "respond", "done"):
        action = "finish"
    elif action == "tool" or (known_tools and action in known_tools) or (
        "tool" in action or "call" in action
    ):
        # If the model put the tool name into action, move it over.
        if known_tools and action in known_tools and not tool:
            tool = action
        action = "tool"
    else:
        action = "finish"

    final = str(plan.get("final", "")).strip()
    # If the model used a synonym for the answer field, accept it.
    if not final:
        for k in ("answer", "result", "response", "output", "text",
                 "message", "content", "reply", "count", "value", "data"):
            v = plan.get(k)
            if isinstance(v, str) and v.strip():
                final = v.strip()
                break
            if isinstance(v, (int, float)):
                final = str(v)
                break
    # Last resort: if the plan is just {"<key>": <scalar>} with no
    # action/thought/tool, surface the first scalar as the answer.
    if not final and not plan.get("thought") and not plan.get("tool"):
        for k, v in plan.items():
            if k in ("action", "args", "tool", "thought", "final"):
                continue
            if isinstance(v, (str, int, float)):
                final = str(v)
                break

    args = plan.get("args", {}) or {}
    out = {
        "thought": str(plan.get("thought", "")).strip(),
        "action": action,
        "tool": tool,
        "args": args,
        "final": final,
    }
    if not isinstance(out["args"], dict):
        out["args"] = {"value": out["args"]}
    return out


def parse_plan(raw: str, known_tools: set[str] | None = None) -> dict:
    """Parse a model reply into a plan dict.

    Raises:
        ValueError if no JSON-like structure could be found.
    """
    text = _strip_fences(raw)
    if not text:
        raise ValueError("empty model output")

    obj = _extract_object(text)
    if obj is None:
        raise ValueError(f"no JSON object in output: {raw[:200]!r}")

    for candidate in (obj, _attempt_close(obj)):
        try:
            parsed = json.loads(candidate)
            if isinstance(parsed, dict):
                return _normalize(parsed, known_tools)
        except json.JSONDecodeError:
            continue

    return _normalize(_regex_fallback(text), known_tools)
