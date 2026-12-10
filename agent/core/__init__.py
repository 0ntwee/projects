"""LocalAgent — a tiny autonomous agent for qwen2.5:1.5b-instruct.

Public surface:
    Agent           - the ReAct loop (see agent.py)
    OllamaClient    - HTTP client for Ollama (see ollama_client.py)
    MemoryStore     - SQLite memory (see memory.py)
    PluginRegistry  - plugin loader (see plugins.py)
    ShellPolicy     - shell safety policy (see tools.py)
"""

from .agent import Agent
from .memory import MemoryStore
from .ollama_client import OllamaClient, OllamaError
from .plugins import PluginRegistry, validate_plugin_source, write_plugin
from .tools import ShellPolicy


__all__ = [
    "Agent",
    "MemoryStore",
    "OllamaClient",
    "OllamaError",
    "PluginRegistry",
    "ShellPolicy",
    "validate_plugin_source",
    "write_plugin",
]
