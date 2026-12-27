# Command: /apiKey <provider> <key> - save/update a provider key in .env.
# The full key is never printed (last 4 characters only) and the provider
# is reloaded immediately (env updated + cooldown cleared, no restart).
import os

from core import env_file
from ui import terminal

PROVIDERS = {
    "kilo": "KILO_API_KEY",
    "groq": "GROQ_API_KEY",
    "openrouter": "OPENROUTER_API_KEY",
    "google": "GOOGLE_API_KEY",
    "nvidia": "NVIDIA_API_KEY",
    "zen": "OPENCODE_API_KEY",
    "opencode": "OPENCODE_API_KEY",
}


def _save_key(env_name, key):
    path = env_file()
    lines = []
    if os.path.isfile(path):
        with open(path, "r", encoding="utf-8-sig") as f:
            lines = f.read().splitlines()
    out = []
    done = False
    for line in lines:
        if line.strip().startswith(env_name + "="):
            if not done:
                out.append(f"{env_name}={key}")
                done = True
            continue
        out.append(line)
    if not done:
        out.append(f"{env_name}={key}")
    parent = os.path.dirname(path)
    if parent:
        os.makedirs(parent, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(out) + "\n")
    return path


def cmd_apikey(arg, state):
    parts = str(arg or "").strip().split()
    if len(parts) < 2:
        terminal.warn("Usage: /apiKey kilo <key> | groq <key> | openrouter <key>")
        return
    provider = parts[0].lower()
    key = parts[1].strip()
    env_name = PROVIDERS.get(provider)
    if not env_name:
        terminal.warn(f"Unknown provider: {provider} "
                      "(kilo, groq, openrouter, google, nvidia, zen)")
        return
    path = _save_key(env_name, key)
    os.environ[env_name] = key  # reload immediately, no restart needed
    try:
        from providers import kilo, zen
        kilo.clear_cooldown("KILO")
        if env_name == zen.ENV_KEY:
            zen.clear_limit()
    except Exception:
        pass
    terminal.raw(
        f"{provider} key saved to .env (...{key[-4:]}, len={len(key)}) "
        f"in {path} - active now, no restart needed")


__all__ = ["cmd_apikey", "PROVIDERS"]
