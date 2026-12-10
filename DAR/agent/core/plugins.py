"""Plugin system.

A plugin is a .py file in ~/agent/plugins/ that exposes a top-level
function ``register()`` returning a dict shaped like:

    {
        "name": "my_plugin",
        "description": "one-line summary",
        "tools": {
            "my_tool": {
                "description": "what it does",
                "params": {"arg_name": "what it is"},
                "fn": callable(args: dict) -> str,
            },
            ...
        },
    }

We use importlib + a per-plugin module namespace so two plugins can
both define a helper called ``_validate`` without colliding.

The meta-plugin ``create_plugin`` lives in plugins/_create_plugin.py
and is itself a regular plugin — it lets the agent author new plugins
on demand (with sandboxed AST validation + the user prompted to
approve before disk write).
"""

from __future__ import annotations

import ast
import functools
import importlib.util
import os
import sys
import time
import traceback
from pathlib import Path
from typing import Any


PLUGINS_DIR_NAME = "plugins"


def _plugins_dir(base: Path) -> Path:
    d = base / PLUGINS_DIR_NAME
    d.mkdir(parents=True, exist_ok=True)
    return d


class PluginRegistry:
    def __init__(self, base_dir: Path) -> None:
        self.base_dir = base_dir
        self.plugins_dir = _plugins_dir(base_dir)
        # name -> {"manifest": {...}, "module": module, "path": Path}
        self._plugins: dict[str, dict] = {}
        # tool_name -> {"plugin": name, "fn": callable, "description": str, "params": dict}
        self._tools: dict[str, dict] = {}

    # --- discovery ----------------------------------------------------

    def discover(self) -> list[Path]:
        return sorted(self.plugins_dir.glob("*.py"))

    # --- lifecycle ----------------------------------------------------

    def load_all(self) -> list[str]:
        errors: list[str] = []
        # Unload previously loaded plugins first (idempotent reload).
        self._unload_all()
        for path in self.discover():
            name = path.stem
            if name.startswith("_") and name != "_create_plugin":
                # underscore-prefixed files are private helpers
                continue
            try:
                self._load_one(path)
            except Exception as e:
                errors.append(f"{name}: {e}\n{traceback.format_exc()}")
        return errors

    def reload_all(self) -> list[str]:
        return self.load_all()

    def _load_one(self, path: Path) -> None:
        spec = importlib.util.spec_from_file_location(
            f"agent_plugin_{path.stem}_{int(time.time()*1000)}", path
        )
        if spec is None or spec.loader is None:
            raise RuntimeError(f"cannot load spec for {path}")
        module = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = module
        spec.loader.exec_module(module)

        if not hasattr(module, "register"):
            raise RuntimeError(f"{path.name}: missing register() function")

        # Plugins may accept the registry as an argument so they can wire
        # tools that need back-references (e.g. _create_plugin).
        import inspect
        try:
            sig = inspect.signature(module.register)
            wants_registry = "registry" in sig.parameters
        except (ValueError, TypeError):
            wants_registry = False
        manifest = module.register(self) if wants_registry else module.register()
        if not isinstance(manifest, dict):
            raise RuntimeError(f"{path.name}: register() must return a dict")
        name = manifest.get("name") or path.stem
        manifest.setdefault("description", "")
        manifest.setdefault("tools", {})

        self._plugins[name] = {
            "manifest": manifest,
            "module": module,
            "path": path,
        }
        for tool_name, tool_def in manifest["tools"].items():
            if not isinstance(tool_def, dict) or "fn" not in tool_def:
                raise RuntimeError(
                    f"{name}.{tool_name}: tool def must be a dict with 'fn'"
                )
            self._tools[tool_name] = {
                "plugin": name,
                "fn": tool_def["fn"],
                "description": tool_def.get("description", ""),
                "params": tool_def.get("params", {}),
            }

    def _unload_all(self) -> None:
        for name in list(self._plugins):
            mod = self._plugins[name].get("module")
            if mod is not None:
                sys.modules.pop(getattr(mod, "__name__", ""), None)
        self._plugins.clear()
        self._tools.clear()

    # --- accessors ----------------------------------------------------

    def list_plugins(self) -> list[dict]:
        out = []
        for name, p in self._plugins.items():
            m = p["manifest"]
            out.append({
                "name": name,
                "description": m.get("description", ""),
                "tools": list(m.get("tools", {}).keys()),
                "path": str(p["path"]),
            })
        return out

    def get_tool(self, name: str) -> dict | None:
        return self._tools.get(name)

    def tool_names(self) -> list[str]:
        return sorted(self._tools.keys())

    def tool_specs_for_prompt(self) -> str:
        """Return a compact, prompt-ready description of every tool."""
        lines = []
        for name in self.tool_names():
            t = self._tools[name]
            params = ", ".join(f"{k}: {v}" for k, v in t["params"].items())
            params_str = f"({params})" if params else "()"
            lines.append(f"  - {name}{params_str} — {t['description']}")
        return "\n".join(lines) if lines else "  (none)"


# ---------------------------------------------------------------------------
# Plugin authoring helpers
# ---------------------------------------------------------------------------


PLUGIN_TEMPLATE = '''"""{description}"""

def register():
    return {{
        "name": "{name}",
        "description": "{description}",
        "tools": {{
            "{tool_name}": {{
                "description": "{tool_description}",
                "params": {params},
                "fn": {tool_name},
            }},
        }},
    }}


def {tool_name}(args: dict) -> str:
    """Implementation goes here."""
    {body}
'''


def validate_plugin_source(source: str) -> tuple[bool, str]:
    """Static checks: must parse, must define register(), must be safe-enough.

    Returns (ok, message). We do NOT enforce a sandbox here — the user
    is the final gate (the loop asks before writing to disk).
    """
    try:
        tree = ast.parse(source)
    except SyntaxError as e:
        return False, f"SyntaxError: {e}"

    has_register = any(
        isinstance(node, ast.FunctionDef) and node.name == "register"
        for node in ast.walk(tree)
    )
    if not has_register:
        return False, "Source must define a register() function"

    # Heuristic safety: warn on obvious dangerous calls.
    src_lower = source.lower()
    for bad in ("os.system", "subprocess.popen", "shutil.rmtree", "shutil.move"):
        if bad in src_lower:
            return False, f"Source contains disallowed call: {bad}"

    return True, "ok"


def write_plugin(name: str, source: str, plugins_dir: Path) -> Path:
    """Write a validated plugin to disk and return the path."""
    if not name.replace("_", "").isalnum():
        raise ValueError("plugin name must be alphanumeric (underscore ok)")
    ok, msg = validate_plugin_source(source)
    if not ok:
        raise ValueError(f"plugin source rejected: {msg}")
    target = plugins_dir / f"{name}.py"
    target.write_text(source, encoding="utf-8")
    return target
