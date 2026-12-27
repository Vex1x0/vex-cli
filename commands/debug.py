# Command: /debug [provider] - provider diagnostics (masked key only).
import os

from providers import cloudflare, google, groq, kilo, nvidia, openrouter, zen
from ui import terminal

_MODULES = {
    "KILO": kilo,
    "GROQ": groq,
    "OPENROUTER": openrouter,
    "GOOGLE": google,
    "NVIDIA": nvidia,
    "CLOUDFLARE": cloudflare,
    zen.NAME: zen,
}

_ENV_KEYS = {
    "KILO": kilo.ENV_KEY,
    "GROQ": "GROQ_API_KEY",
    "OPENROUTER": "OPENROUTER_API_KEY",
    "GOOGLE": google.ENV_KEY,
    "NVIDIA": nvidia.ENV_KEY,
    "CLOUDFLARE": "CLOUDFLARE_API_TOKEN",
    zen.NAME: zen.ENV_KEY,
}


def _info_for(name, config):
    module = _MODULES.get(name)
    if module is not None and hasattr(module, "debug_info"):
        return module.debug_info(config)
    env_key = _ENV_KEYS.get(name, "")
    key = os.environ.get(env_key, "").strip() if env_key else ""
    base = getattr(module, "BASE_URL", "") or getattr(module, "URL", "") or ""
    return {
        "provider": name,
        "model": str(config.get("model") or ""),
        "key_last4": key[-4:] if len(key) >= 4 else ("****" if key else ""),
        "key_loaded": bool(key),
        "base_url": base,
        "requests_this_session": 0,
        "tokens_used": 0,
        "last_status_code": None,
        "last_retry_after": None,
        "last_error_body": "",
        "last_request_time": "",
        "cooldown_active": False,
        "remaining_sec": 0,
        "remaining_cooldown_sec": 0,
    }


def cmd_debug(arg, state):
    config = (state or {}).get("config") or {}
    want = str(arg or "").strip().upper()
    if want and want in _MODULES:
        name = want
    elif want and want in _ENV_KEYS:
        name = want
    else:
        name = str(config.get("provider") or "").upper()
        if name in ("", "AUTO"):
            # Show the first provider with a key (fallback order), else Kilo.
            name = "KILO"
            for cand in ("KILO", "GROQ", "OPENROUTER", "GOOGLE", "NVIDIA",
                         "CLOUDFLARE", zen.NAME):
                if os.environ.get(_ENV_KEYS.get(cand, ""), "").strip():
                    name = cand
                    break
    info = _info_for(name, config)
    terminal.raw(f"provider: {info.get('provider', name)}")
    terminal.raw(f"model: {info.get('model') or '(none)'}")
    terminal.raw(f"key_last4: ...{info.get('key_last4') or 'UNSET'}")
    terminal.raw(f"base_url: {info.get('base_url') or '(unknown)'}")
    terminal.raw(f"requests_this_session: {info.get('requests_this_session', 0)}")
    terminal.raw(f"tokens_used: {info.get('tokens_used', 0)}")
    terminal.raw(f"last_status_code: {info.get('last_status_code')}")
    terminal.raw(f"cooldown_active: {str(info.get('cooldown_active', False)).lower()}")
    terminal.raw(f"remaining_cooldown_sec: {info.get('remaining_cooldown_sec', info.get('remaining_sec', 0))}")
    terminal.raw(f"last_error_body: {info.get('last_error_body') or '(none)'}")
    terminal.raw(f"last_request_time: {info.get('last_request_time') or '(none)'}")
