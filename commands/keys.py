"""Command: /keys - masked key status and OpenCode Zen key test."""
import os

from providers import zen
from ui import terminal
from ui.colors import GREEN, GREY, RED, YELLOW, paint

ENV_KEYS = [
    zen.ENV_KEY,
    "OPENROUTER_API_KEY",
    "GROQ_API_KEY",
    "CLOUDFLARE_API_TOKEN",
]


def _masked(name):
    value = os.environ.get(name, "").strip()
    if not value:
        return "UNSET"
    return ("*" * max(0, len(value) - 4)) + value[-4:]


def cmd_keys(arg, state):
    parts = str(arg or "").strip().lower().split()
    config = state.get("config") or {}
    want_test = "test" in parts
    only = next((p for p in parts if p in ("opencode", "zen", "opencode zen",
                                           "openrouter", "groq", "cloudflare")), "")

    if want_test and only in ("", "opencode", "zen"):
        result = zen.test_key(config)
        label = paint("OK", GREEN) if result["ok"] else paint("ERROR", RED)
        detail = (f"{result['count']} models" if result["ok"]
                  else result["error"])
        if result["ok"] and not result.get("key_set", True):
            detail += f" ({zen.ENV_KEY} UNSET - add to .env for chat)"
        line = (f"{zen.DISPLAY} | GET {zen.base_url(config)}/models | "
                f"{zen.ENV_KEY}={result['masked']} | "
                f"HTTP {result['status']} | {label} | {detail}")
        terminal.raw(line)
        return

    terminal.raw(paint("API KEYS (masked, loaded from .env/config only)",
                       YELLOW))
    for name in ENV_KEYS:
        if only and only not in name.lower() and not (
                only == "opencode" and name == zen.ENV_KEY):
            continue
        terminal.raw(f"  {name:<24} {paint(_masked(name), GREY)}")
    if want_test:
        terminal.dim("Usage: /keys OpenCode test (GET /zen/v1/models with key)")


__all__ = ["cmd_keys"]
