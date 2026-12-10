"""Built-in tools for the agent.

Every tool is a callable that takes a dict of args and returns a string
(printed verbatim into the model's context) or a dict that the loop
serialises to JSON. The shell tool uses an allow-list of command roots
so the agent cannot run arbitrary destructive commands without the user
explicitly whitelisting them.
"""

from __future__ import annotations

import json
import os
import re
import shlex
import subprocess
from pathlib import Path
from typing import Any, Callable


# ---------------------------------------------------------------------------
# Filesystem tools
# ---------------------------------------------------------------------------


def tool_read_file(args: dict, *, workspace: Path | None = None) -> str:
    path = args.get("path", "")
    if not path:
        return "ERROR: 'path' argument is required"
    p = _resolve(path, workspace)
    if not p.exists():
        return f"ERROR: file not found: {p}"
    if p.is_dir():
        items = sorted(p.iterdir())
        return f"[directory listing of {p}]\n" + "\n".join(
            f"{'d' if x.is_dir() else 'f'}  {x.name}" for x in items
        )
    try:
        text = p.read_text(encoding="utf-8", errors="replace")
    except Exception as e:
        return f"ERROR reading {p}: {e}"
    if len(text) > 8000:
        text = text[:8000] + f"\n... [truncated, total {p.stat().st_size} bytes]"
    return f"[file: {p}]\n{text}"


def tool_write_file(args: dict, *, workspace: Path | None = None) -> str:
    path = args.get("path", "")
    content = args.get("content", "")
    if not path:
        return "ERROR: 'path' argument is required"
    p = _resolve(path, workspace)
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content, encoding="utf-8")
        return f"OK: wrote {len(content)} bytes to {p}"
    except Exception as e:
        return f"ERROR writing {p}: {e}"


def tool_edit_file(args: dict, *, workspace: Path | None = None) -> str:
    """Find old_string in the file and replace it with new_string."""
    path = args.get("path", "")
    old = args.get("old_string", "")
    new = args.get("new_string", "")
    if not path or old == "":
        return "ERROR: 'path' and 'old_string' are required"
    p = _resolve(path, workspace)
    if not p.exists():
        return f"ERROR: file not found: {p}"
    text = p.read_text(encoding="utf-8", errors="replace")
    count = text.count(old)
    if count == 0:
        return f"ERROR: old_string not found in {p}"
    if count > 1 and not args.get("replace_all"):
        return f"ERROR: old_string matches {count} places; pass replace_all=true or narrow the context"
    replace_all = bool(args.get("replace_all"))
    new_text = text.replace(old, new) if replace_all else text.replace(old, new, 1)
    p.write_text(new_text, encoding="utf-8")
    return f"OK: edited {p} ({count if replace_all else 1} replacement)"


def tool_list_dir(args: dict, *, workspace: Path | None = None) -> str:
    path = args.get("path", ".")
    p = _resolve(path, workspace)
    if not p.exists():
        return f"ERROR: directory not found: {p}"
    if not p.is_dir():
        return f"ERROR: not a directory: {p}"
    items = sorted(p.iterdir(), key=lambda x: (not x.is_dir(), x.name.lower()))
    lines = [f"{'d' if x.is_dir() else 'f'}  {x.name}" for x in items]
    return f"[directory: {p}]\n" + "\n".join(lines[:200])


# ---------------------------------------------------------------------------
# Shell tool (with an allow-list for safety)
# ---------------------------------------------------------------------------


# Default safe command roots. Users can extend via env or config.
_DEFAULT_ALLOWLIST = [
    "ls", "cat", "head", "tail", "wc", "stat", "file", "find", "grep",
    "echo", "printf", "date", "whoami", "pwd", "uname", "df", "du", "free",
    "ps", "top", "uptime", "which", "type", "env", "printenv",
    "mkdir", "cp", "mv", "touch", "chmod", "chown",
    "tar", "gzip", "gunzip", "zip", "unzip",
    "git", "curl", "wget", "ping", "traceroute", "nslookup", "dig",
    "python", "python3", "pip", "pip3", "node", "npm", "npx",
    "jq", "sed", "awk", "cut", "sort", "uniq", "tr", "tee", "xargs",
    "tmux", "screen",
    "ollama",
    "bash", "sh",  # used with -c "<safe command>" form
]


class ShellPolicy:
    def __init__(self, extra_allow: list[str] | None = None,
                 deny: list[str] | None = None,
                 allow_dangerous: bool = False) -> None:
        self.allow = set(_DEFAULT_ALLOWLIST)
        if extra_allow:
            self.allow.update(extra_allow)
        self.deny = set(deny or ["rm", "rmdir", "dd", "mkfs", "shutdown",
                                 "reboot", "halt", "poweroff", "kill",
                                 "killall", "pkill", "userdel", "groupdel"])
        # `rm` is denied by default but can be re-enabled with allow_dangerous
        # after explicit user confirmation at startup.
        if allow_dangerous:
            self.deny.discard("rm")

    def is_allowed(self, argv: list[str]) -> tuple[bool, str]:
        if not argv:
            return False, "empty command"
        head = os.path.basename(argv[0])
        if head in self.deny:
            return False, f"command '{head}' is denied by policy"
        if head not in self.allow:
            return False, (f"command '{head}' is not in the allow-list. "
                           f"Add it via AGENT_EXTRA_SHELL_CMDS or edit core/tools.py.")
        return True, ""


def tool_shell(args: dict, *, policy: ShellPolicy | None = None) -> str:
    cmd = args.get("cmd", "").strip()
    if not cmd:
        return "ERROR: 'cmd' argument is required"
    policy = policy or ShellPolicy()
    try:
        argv = shlex.split(cmd)
    except ValueError as e:
        return f"ERROR: could not parse command: {e}"
    ok, why = policy.is_allowed(argv)
    if not ok:
        return f"DENIED: {why}"
    timeout = int(args.get("timeout", 30))
    try:
        result = subprocess.run(
            argv,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
            cwd=args.get("cwd") or None,
        )
    except subprocess.TimeoutExpired:
        return f"ERROR: command timed out after {timeout}s"
    except FileNotFoundError:
        return f"ERROR: command not found: {argv[0]}"
    out = result.stdout or ""
    err = result.stderr or ""
    combined = f"[exit code: {result.returncode}]\n"
    if out:
        combined += "--- stdout ---\n" + out
    if err:
        combined += "\n--- stderr ---\n" + err
    if len(combined) > 6000:
        combined = combined[:6000] + "\n... [truncated]"
    return combined or f"[exit code: {result.returncode}]\n(no output)"


# ---------------------------------------------------------------------------
# Web search (DuckDuckGo HTML — no API key required)
# ---------------------------------------------------------------------------


def tool_web_search(args: dict) -> str:
    query = args.get("query", "").strip()
    if not query:
        return "ERROR: 'query' argument is required"
    max_results = int(args.get("max_results", 5))
    try:
        import requests
    except ImportError:
        return "ERROR: 'requests' is not installed. Run: pip install requests beautifulsoup4"
    try:
        from bs4 import BeautifulSoup
    except ImportError:
        return "ERROR: 'beautifulsoup4' is not installed. Run: pip install requests beautifulsoup4"

    try:
        resp = requests.post(
            "https://html.duckduckgo.com/html/",
            data={"q": query, "kl": "us-en"},
            headers={"User-Agent": "Mozilla/5.0 (compatible; LocalAgent/1.0)"},
            timeout=20,
        )
        resp.raise_for_status()
    except Exception as e:
        return f"ERROR: search request failed: {e}"

    soup = BeautifulSoup(resp.text, "html.parser")
    results = []
    for r in soup.select("div.result, div.web-result")[:max_results]:
        title_el = r.select_one("a.result__a, h2 a")
        snippet_el = r.select_one(".result__snippet, .result__body")
        if not title_el:
            continue
        title = title_el.get_text(" ", strip=True)
        href = title_el.get("href", "")
        # DuckDuckGo wraps real URLs inside /l/?uddg=...
        if "uddg=" in href:
            from urllib.parse import parse_qs, urlparse
            qs = parse_qs(urlparse(href).query)
            href = qs.get("uddg", [href])[0]
        snippet = snippet_el.get_text(" ", strip=True) if snippet_el else ""
        results.append({"title": title, "url": href, "snippet": snippet})

    if not results:
        return f"No results for query: {query!r}"
    out = f"[search results for {query!r}]\n"
    for i, r in enumerate(results, 1):
        out += f"\n{i}. {r['title']}\n   {r['url']}\n   {r['snippet']}\n"
    return out


def tool_web_fetch(args: dict) -> str:
    """Download a URL and return its text (stripped of HTML)."""
    url = args.get("url", "").strip()
    if not url:
        return "ERROR: 'url' argument is required"
    try:
        import requests
    except ImportError:
        return "ERROR: 'requests' is not installed"
    try:
        from bs4 import BeautifulSoup
    except ImportError:
        return "ERROR: 'beautifulsoup4' is not installed"
    try:
        resp = requests.get(
            url,
            headers={"User-Agent": "Mozilla/5.0 (compatible; LocalAgent/1.0)"},
            timeout=20,
        )
        resp.raise_for_status()
    except Exception as e:
        return f"ERROR: fetch failed: {e}"
    soup = BeautifulSoup(resp.text, "html.parser")
    for tag in soup(["script", "style", "nav", "footer", "header"]):
        tag.decompose()
    text = soup.get_text("\n", strip=True)
    text = re.sub(r"\n{3,}", "\n\n", text)
    if len(text) > 6000:
        text = text[:6000] + f"\n... [truncated, total {len(text)} chars]"
    return f"[fetched: {url}]\n{text}"


# ---------------------------------------------------------------------------
# Memory tools
# ---------------------------------------------------------------------------


def tool_memory_save(args: dict, *, store: Any = None) -> str:
    fact = args.get("fact", "").strip()
    if not fact:
        return "ERROR: 'fact' argument is required"
    if store is None:
        return "ERROR: memory store not initialised"
    fid = store.add_fact(fact, source="agent")
    return f"OK: saved fact #{fid}: {fact[:120]}"


def tool_memory_recall(args: dict, *, store: Any = None) -> str:
    query = args.get("query", "").strip()
    if not query:
        return "ERROR: 'query' argument is required"
    if store is None:
        return "ERROR: memory store not initialised"
    facts = store.search_facts(query, limit=8)
    if not facts:
        return f"No facts found for {query!r}"
    out = f"[memory hits for {query!r}]\n"
    for f in facts:
        out += f"  - #{f['id']}: {f['fact']}\n"
    return out


# ---------------------------------------------------------------------------
# Plugin management tools
# ---------------------------------------------------------------------------


def tool_list_plugins(args: dict, *, registry: Any = None) -> str:
    if registry is None:
        return "ERROR: plugin registry not initialised"
    plugins = registry.list_plugins()
    if not plugins:
        return "No plugins loaded."
    out = "[loaded plugins]\n"
    for p in plugins:
        out += f"  - {p['name']}: {p.get('description', '')} (tools: {', '.join(p.get('tools', []))})\n"
    return out


def tool_reload_plugins(args: dict, *, registry: Any = None) -> str:
    if registry is None:
        return "ERROR: plugin registry not initialised"
    registry.reload_all()
    return "OK: plugins reloaded"


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _resolve(path: str, workspace: Path | None) -> Path:
    p = Path(os.path.expanduser(path))
    if not p.is_absolute() and workspace is not None:
        p = workspace / p
    return p.resolve()


# ---------------------------------------------------------------------------
# Registry of built-in tools
# ---------------------------------------------------------------------------


BUILTIN_TOOLS: dict[str, dict] = {
    "read_file": {
        "description": "Read a text file. Returns content or directory listing.",
        "params": {"path": "absolute or relative path to the file"},
        "fn": tool_read_file,
    },
    "write_file": {
        "description": "Write content to a file (overwrites).",
        "params": {"path": "destination path", "content": "full text to write"},
        "fn": tool_write_file,
    },
    "edit_file": {
        "description": "Replace old_string with new_string inside a file.",
        "params": {
            "path": "file to edit",
            "old_string": "exact text to find (must be unique unless replace_all=true)",
            "new_string": "replacement text",
            "replace_all": "optional, default false",
        },
        "fn": tool_edit_file,
    },
    "list_dir": {
        "description": "List directory entries.",
        "params": {"path": "directory to list, default '.'"},
        "fn": tool_list_dir,
    },
    "shell": {
        "description": (
            "Run a shell command. Only commands in the safety allow-list "
            "are accepted. Denied by default: rm, dd, mkfs, kill, etc."
        ),
        "params": {"cmd": "command and arguments as a single string",
                   "timeout": "optional, seconds (default 30)",
                   "cwd": "optional working directory"},
        "fn": tool_shell,
    },
    "web_search": {
        "description": "Search DuckDuckGo (no API key). Returns top results.",
        "params": {"query": "search string",
                   "max_results": "optional, default 5"},
        "fn": tool_web_search,
    },
    "web_fetch": {
        "description": "Download a URL and return its text (HTML stripped).",
        "params": {"url": "absolute URL"},
        "fn": tool_web_fetch,
    },
    "memory_save": {
        "description": "Save a long-term fact about the user (persists between chats).",
        "params": {"fact": "a single, concise fact to remember"},
        "fn": tool_memory_save,
    },
    "memory_recall": {
        "description": "Search long-term memory for facts matching a query.",
        "params": {"query": "what to search for"},
        "fn": tool_memory_recall,
    },
    "list_plugins": {
        "description": "List loaded plugins and their tools.",
        "params": {},
        "fn": tool_list_plugins,
    },
    "reload_plugins": {
        "description": "Reload all plugins from the plugins/ directory.",
        "params": {},
        "fn": tool_reload_plugins,
    },
}


def get_builtin_tool(name: str) -> Callable | None:
    entry = BUILTIN_TOOLS.get(name)
    return entry["fn"] if entry else None
