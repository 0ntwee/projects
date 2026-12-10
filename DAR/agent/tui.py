#!/usr/bin/env python3
"""Terminal User Interface for the LocalAgent (ANSI-based, no curses)."""

import sys
import os
import time
import threading
import shlex
import select
from pathlib import Path

# Добавляем для управления терминалом
if sys.platform != 'win32':
    import termios
    import tty

# ANSI color codes
class Color:
    RESET = '\033[0m'
    BOLD = '\033[1m'
    DIM = '\033[2m'
    UNDERLINE = '\033[4m'
    BLINK = '\033[5m'
    REVERSE = '\033[7m'
    HIDDEN = '\033[8m'
    
    # Foreground colors
    BLACK = '\033[30m'
    RED = '\033[31m'
    GREEN = '\033[32m'
    YELLOW = '\033[33m'
    BLUE = '\033[34m'
    MAGENTA = '\033[35m'
    CYAN = '\033[36m'
    WHITE = '\033[37m'
    
    # Background colors
    BG_BLACK = '\033[40m'
    BG_RED = '\033[41m'
    BG_GREEN = '\033[42m'
    BG_YELLOW = '\033[43m'
    BG_BLUE = '\033[44m'
    BG_MAGENTA = '\033[45m'
    BG_CYAN = '\033[46m'
    BG_WHITE = '\033[47m'

def supports_color():
    plat = sys.platform
    supported_platform = plat != 'Pocket PC' and (plat != 'win32' or 'ANSICON' in os.environ)
    is_a_tty = hasattr(sys.stdout, 'isatty') and sys.stdout.isatty()
    return supported_platform and is_a_tty

def colorize(text, color):
    if supports_color():
        return color + text + Color.RESET
    return text

class AgentTUI:
    def __init__(self):
        self.model_name = os.environ.get("AGENT_MODEL", "qwen2.5:1.5b-instruct-q4_K_M")
        self.base = Path(os.environ.get("AGENT_BASE_DIR", Path.home() / "agent")).resolve()
        self.messages = []
        self.input_buffer = ""
        self.running = True
        self.status_msg = "Initializing..."
        self.processing = False
        self.agent_response = None
        self.agent_thread = None
        self.agent = None
        
        # ИСПРАВЛЕНО: Переводим терминал в non-canonical mode
        self.old_termios = None
        if sys.platform != 'win32':
            try:
                self.old_termios = termios.tcgetattr(sys.stdin)
                tty.setcbreak(sys.stdin.fileno())
            except (termios.error, OSError, ValueError):
                pass
        
        self.init_agent()

    def init_agent(self):
        try:
            from core import Agent, MemoryStore, OllamaClient, PluginRegistry
            
            memory = MemoryStore(self.base / "memory.db")
            client = OllamaClient(model=self.model_name)
            
            if not client.is_alive():
                raise ConnectionError(f"Ollama not responding at {client.host}. Run 'ollama serve'.")
            
            registry = PluginRegistry(self.base)
            registry.load_all()
            
            self.agent = Agent(
                client=client,
                memory=memory,
                registry=registry,
                workspace=self.base,
                interactive=False
            )
            self.status_msg = f"Ready. Model: {self.model_name}"
        except Exception as e:
            self.status_msg = f"Error: {e}"
            self.agent = None

    def draw_ui(self):
        try:
            width, height = os.get_terminal_size()
        except OSError:
            width, height = 80, 24

        output_lines = []
        output_lines.append('\033[2J\033[H')

        header = f" LocalAgent TUI | {self.model_name} "
        output_lines.append(colorize(header.ljust(width), Color.BG_BLUE + Color.WHITE + Color.BOLD))
        output_lines.append(colorize("-" * width, Color.BG_BLUE + Color.WHITE))

        chat_height = height - 4
        if chat_height > 0 and self.messages:
            start = max(0, len(self.messages) - chat_height)
            for i, (role, content) in enumerate(self.messages[start:start+chat_height]):
                prefix = "You: " if role == "user" else "Agent: "
                color = Color.CYAN if role == "user" else Color.GREEN
                line_num = str(i + 1 + start)
                line = f"{line_num:>{len(str(chat_height))}}: {colorize(prefix, color)}{content}"
                output_lines.append(line)
        else:
            if self.agent is None:
                output_lines.append(colorize("Failed to initialize agent. Check Ollama is running.", Color.RED))
            else:
                output_lines.append(colorize("Welcome to LocalAgent! Type /help for commands.", Color.YELLOW))

        output_lines.append(colorize("> " + self.input_buffer, Color.WHITE))

        status = " [Processing...] " if self.processing else f" {self.status_msg} "
        output_lines.append(colorize(status.ljust(width), Color.BG_YELLOW + Color.BLACK))

        sys.stdout.write('\n'.join(output_lines))
        sys.stdout.flush()

    def process_agent_request(self, request):
        if self.agent is None:
            self.agent_response = (False, "Agent not initialized. Check Ollama.")
            self.processing = False
            return
        try:
            history = [{"role": m[0], "content": m[1]} for m in self.messages[-10:]]
            result = self.agent.run(request, history=history)
            self.agent_response = (True, result['answer'])
        except Exception as e:
            self.agent_response = (False, str(e))
        finally:
            self.processing = False

    def handle_repl_command(self, line: str) -> bool:
        """Handle a slash command. Returns True to continue, False to exit."""
        parts = shlex.split(line)
        if not parts:
            return True
        cmd = parts[0].lower()
        if cmd in ("/quit", "/exit", "/q"):
            return False
        if cmd in ("/help", "/h", "/?"):
            help_text = """\
/help                 show this help
/stats                token usage
/memory               show long-term memory
/plugins              list loaded plugins
/reload               reload plugins
/forget               clear in-memory history
/quit                 exit"""
            self.messages.append(("system", colorize(help_text, Color.MAGENTA)))
            return True
        if cmd == "/stats":
            if self.agent:
                s = self.agent.client.stats()
                stats_text = (f"[stats] model={s['model']} requests={s['requests']} "
                              f"prompt={s['prompt_tokens']} completion={s['completion_tokens']} "
                              f"total={s['total_tokens']} elapsed={s['elapsed_sec']}s "
                              f"tps={s['tokens_per_sec']}")
                self.messages.append(("system", colorize(stats_text, Color.MAGENTA)))
            return True
        if cmd == "/memory":
            if self.agent:
                facts = self.agent.memory.list_facts(limit=20)
                if not facts:
                    self.messages.append(("system", colorize("No facts in long-term memory.", Color.MAGENTA)))
                else:
                    for f in facts:
                        self.messages.append(("system", f"  #{f['id']}: {f['fact']}"))
            return True
        if cmd == "/plugins":
            if self.agent:
                plugins = self.agent.registry.list_plugins()
                if not plugins:
                    self.messages.append(("system", colorize("No plugins loaded.", Color.MAGENTA)))
                else:
                    for p in plugins:
                        self.messages.append(("system", f"  - {p['name']}: {p.get('description', '')}"))
                        for t in p.get('tools', []):
                            self.messages.append(("system", f"      tool: {t}"))
            return True
        if cmd == "/reload":
            if self.agent:
                errors = self.agent.registry.reload_all()
                self.messages.append(("system", f"reloaded; {len(self.agent.registry.list_plugins())} plugins active"))
                for e in errors:
                    self.messages.append(("system", f"  error: {e}"))
            return True
        if cmd == "/forget":
            self.messages.clear()
            self.messages.append(("system", "history cleared"))
            return True
        self.messages.append(("system", f"unknown command: {cmd}. Try /help."))
        return True

    def run(self):
        try:
            while self.running:
                if self.agent_response is not None:
                    success, text = self.agent_response
                    if success:
                        self.messages.append(("assistant", text))
                    else:
                        self.messages.append(("system", colorize(f"Error: {text}", Color.RED)))
                    self.agent_response = None
                    self.status_msg = f"Ready. Model: {self.model_name}"

                self.draw_ui()
                
                if sys.stdin in select.select([sys.stdin], [], [], 0.1)[0]:
                    c = sys.stdin.read(1)
                    if c == '\x1b':  # ESC
                        self.running = False
                    elif c == '\r' or c == '\n':  # Enter
                        if self.input_buffer.strip():
                            text = self.input_buffer.strip()
                            self.messages.append(("user", text))
                            self.input_buffer = ""
                            
                            if text.startswith('/'):
                                if not self.handle_repl_command(text):
                                    self.running = False
                            else:
                                if self.agent is None:
                                    self.messages.append(("system", colorize(
                                        "Agent not initialized. Cannot process requests.", Color.RED)))
                                elif self.processing:
                                    self.messages.append(("system", colorize(
                                        "Already processing a request, please wait...", Color.YELLOW)))
                                else:
                                    self.processing = True
                                    self.status_msg = "Thinking..."
                                    t = threading.Thread(target=self.process_agent_request, args=(text,))
                                    t.daemon = True
                                    t.start()
                                    self.agent_thread = t
                    elif c == '\x7f' or c == '\b':  # Backspace
                        if self.input_buffer:
                            self.input_buffer = self.input_buffer[:-1]
                    elif c.isprintable():
                        self.input_buffer += c

                time.sleep(0.01)
        finally:
            # ИСПРАВЛЕНО: Восстанавливаем настройки терминала при выходе
            if self.old_termios is not None:
                try:
                    termios.tcsetattr(sys.stdin, termios.TCSADRAIN, self.old_termios)
                except (termios.error, OSError, ValueError):
                    pass
            
            if self.agent_thread and self.agent_thread.is_alive():
                self.agent_thread.join(timeout=2)

if __name__ == "__main__":
    try:
        ui = AgentTUI()
        ui.run()
    except KeyboardInterrupt:
        print("\nGoodbye!")
