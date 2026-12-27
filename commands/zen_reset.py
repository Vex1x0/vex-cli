"""Command: /zenreset - clear the OpenCode Zen 429 cooldown + last error."""
from providers import zen
from ui import terminal


def cmd_zenreset(arg, state):
    was_limited = zen.is_limited()
    zen.clear_limit()
    if was_limited:
        terminal.raw("OpenCode Zen limit cleared (cooldown was active); last error cleared")
    else:
        terminal.raw("OpenCode Zen not limited (cooldown inactive); last error cleared")
