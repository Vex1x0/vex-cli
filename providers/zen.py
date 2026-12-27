"""OpenCode Zen provider (OpenAI-compatible gateway).

Keys come only from the environment (.env) or config; they are never hardcoded
or printed. Model catalog is fetched live from GET /zen/v1/models and cached.
"""
import json
import os
import re
import time

import requests

from core import BASE_DIR, log_error
from providers.common import extract_openai_text, extract_usage, http_post
from providers.openrouter import AIError, merge_system, parse_sse_line
from ui import terminal

NAME = "OPENCODE_ZEN"
DISPLAY = "OpenCode Zen"
BASE_URL = "https://opencode.ai/zen/v1"
ENV_KEY = "OPENCODE_API_KEY"  # read via os.environ / .env only
CACHE_FILE = os.path.join(BASE_DIR, "memory", "zen_models.json")
CACHE_TTL = 3600  # seconds

FALLBACK_FREE_MODELS = [
    "big-pickle",
    "deepseek-v4.1-flash-free",
    "flint-v1.1-free",
    "hy4-flash-free",
    "iceman-free",
    "jev-1.13-free",
    "mimo-v2.6-flash-free",
    "muse-ember-1.1-free",
    "nemotron-3.5-lightning-free",
    "nemotron-3.5-super-vl-free",
    "subq-savant-1.4-free",
]

AUTO_FREE_ORDER = [
    "deepseek-v4.1-flash-free",
    "hy4-flash-free",
    "mimo-v2.6-flash-free",
    "big-pickle",
    "nemotron-3.5-lightning-free",
]

QUOTA_RE = re.compile(r"quota|rate.?limit|too many requests|limit exceeded|429", re.I)
KEY_RE = re.compile(r"(Bearer\s+)\S+|\b(sk-[A-Za-z0-9_-]{6,})\b", re.I)

# Circuit breaker: the first 429/quota limits the whole provider for a
# cooldown; other OpenCode models are not tried for the same request.
COOLDOWN_SECONDS = 30 * 60
_limit_until = 0.0

_CACHE = None  # (timestamp, [model dict, ...])


def is_limited():
    """True while the OpenCode Zen 429 circuit breaker is cooling down."""
    return time.time() < _limit_until


def set_limit(seconds=COOLDOWN_SECONDS):
    """Start (or restart) the cooldown after a 429/quota."""
    global _limit_until
    _limit_until = time.time() + seconds


def clear_limit():
    """Manual retry: clear the cooldown immediately."""
    global _limit_until
    _limit_until = 0.0


def limit_remaining():
    """Seconds left in the cooldown (0 when not limited)."""
    if not is_limited():
        return 0
    return max(0, int(_limit_until - time.time()))


def _is_quota_failure(reason):
    """True when a model attempt failed with HTTP 429 / quota."""
    text = str(reason or "")
    return text.startswith("HTTP 429") or "quota" in text.lower()


def base_url(config=None):
    """Official gateway URL, with an env/config override for local tests only."""
    override = os.environ.get("OPENCODE_ZEN_BASE_URL", "").strip()
    if not override and isinstance(config, dict):
        override = str(config.get("zen_base_url") or "").strip()
    return (override or BASE_URL).rstrip("/")


def get_key(config=None):
    """Read OPENCODE_API_KEY from .env/config only. Never returns a hardcoded key."""
    value = os.environ.get(ENV_KEY, "").strip()
    if not value and isinstance(config, dict):
        keys = config.get("api_keys")
        if isinstance(keys, dict):
            value = str(keys.get(ENV_KEY) or "").strip()
        if not value:
            value = str(config.get(ENV_KEY) or "").strip()
    return value


def mask_key(key=None):
    """Show only whether a key is set and its last 4 characters."""
    value = get_key() if key is None else key
    if not value:
        return "UNSET"
    if len(value) <= 4:
        return "****"
    return "*" * (len(value) - 4) + value[-4:]


def scrub(text, key=""):
    """Remove any key material from errors before showing them."""
    out = str(text or "")
    if key:
        out = out.replace(key, "[redacted]")
    out = KEY_RE.sub(lambda m: (m.group(1) or "") + "[redacted]", out)
    return out[:160]


def is_free(model):
    """FREE when price is 0 (cost.text input & output) or id contains 'free'."""
    if isinstance(model, str):
        return "free" in model.lower() or model in FALLBACK_FREE_MODELS
    if not isinstance(model, dict):
        return False
    model_id = str(model.get("id") or "").lower()
    if "free" in model_id:
        return True
    cost = model.get("cost")
    if not isinstance(cost, dict):
        cost = model.get("pricing")
    text = cost.get("text") if isinstance(cost, dict) else None
    if not isinstance(text, dict):
        return False
    prices = []
    for side in ("input", "output"):
        part = text.get(side)
        if isinstance(part, dict) and part.get("price") is not None:
            try:
                prices.append(float(part["price"]))
            except (TypeError, ValueError):
                return False
    return bool(prices) and all(price == 0 for price in prices)


def _norm(models):
    """Normalize the live /models payload to a list of model dicts."""
    if isinstance(models, dict) and isinstance(models.get("data"), list):
        models = models["data"]
    if not isinstance(models, list):
        return None
    out = []
    for item in models:
        if isinstance(item, str) and item.strip():
            out.append({"id": item.strip()})
        elif isinstance(item, dict) and item.get("id"):
            out.append(item)
    return out or None


def _save_cache(models):
    global _CACHE
    _CACHE = (time.time(), models)
    try:
        os.makedirs(os.path.dirname(CACHE_FILE), exist_ok=True)
        with open(CACHE_FILE, "w", encoding="utf-8") as f:
            json.dump({"fetched_at": _CACHE[0], "models": models}, f)
    except Exception as error:
        log_error("zen cache", error)


def _load_cache(max_age=None):
    global _CACHE
    if _CACHE is not None:
        when, models = _CACHE
        if max_age is None or time.time() - when <= max_age:
            return models
    try:
        with open(CACHE_FILE, "r", encoding="utf-8") as f:
            payload = json.load(f)
        models = _norm(payload.get("models"))
        if models:
            _CACHE = (float(payload.get("fetched_at") or 0), models)
            if max_age is None or time.time() - _CACHE[0] <= max_age:
                return models
    except Exception:
        pass
    return None


def fetch_models(config=None, force=False, timeout=12):
    """GET /zen/v1/models and cache ALL models. Falls back to cache on error."""
    if not force:
        fresh = _load_cache(CACHE_TTL)
        if fresh:
            return fresh
    key = get_key(config)
    headers = {"Authorization": "Bearer " + key} if key else {}
    url = base_url(config) + "/models"
    try:
        resp = requests.get(url, headers=headers, timeout=timeout)
        if resp.status_code == 200:
            models = _norm(resp.json())
            if models:
                _save_cache(models)
                return models
        log_error("zen models", f"HTTP {resp.status_code}: {scrub(resp.text, key)}")
    except Exception as error:
        log_error("zen models", error)
    return _load_cache()


def cached_models(config=None):
    """Live cached list, or the hardcoded free fallback if nothing was fetched."""
    models = _load_cache()
    if models is None:
        models = [{"id": name} for name in FALLBACK_FREE_MODELS]
    return models


def model_ids(config=None, free_only=False):
    """Model IDs from the live cache (fallback list if unavailable)."""
    models = cached_models(config)
    ids = [str(m["id"]) for m in models]
    free = [m for m in ids if is_free(m)]
    if free_only:
        return free
    return free + [m for m in ids if m not in free]


def badge(model_id, config=None):
    """FREE badge when price is 0 / id contains free, otherwise PAID."""
    entry = next((m for m in cached_models(config)
                  if str(m.get("id")) == model_id), model_id)
    return "FREE" if (is_free(entry) or is_free(model_id)) else "PAID"


def auto_free_models(config=None):
    """Ordered free candidates only. Paid models are never auto-routed."""
    available = model_ids(config, free_only=True)
    return [m for m in AUTO_FREE_ORDER if m in available]


def test_key(config=None, timeout=12):
    """GET /zen/v1/models with OPENCODE_API_KEY; show OK/ERROR with masked key."""
    key = get_key(config)
    masked = mask_key(key)
    headers = {"Authorization": "Bearer " + key} if key else {}
    url = base_url(config) + "/models"
    try:
        resp = requests.get(url, headers=headers, timeout=timeout)
        if resp.status_code == 200:
            models = _norm(resp.json())
            if models:
                _save_cache(models)
            return {"ok": True, "status": 200, "masked": masked,
                    "count": len(models or []), "error": "",
                    "key_set": bool(key)}
        return {"ok": False, "status": resp.status_code, "masked": masked,
                "count": 0, "error": scrub(resp.text, key),
                "key_set": bool(key)}
    except Exception as error:
        return {"ok": False, "status": 0, "masked": masked, "count": 0,
                "error": scrub(error, key), "key_set": bool(key)}


def _quota(resp):
    if resp.status_code == 429:
        return True
    body = ""
    try:
        body = resp.text
    except Exception:
        pass
    return resp.status_code >= 400 and bool(QUOTA_RE.search(body))


def post(model, messages, key, timeout, stream=False):
    """One OpenAI-compatible /chat/completions request."""
    headers = {"Authorization": "Bearer " + key,
               "Content-Type": "application/json"}
    body = {"model": model, "messages": messages}
    if stream:
        body["stream"] = True
    return http_post(base_url() + "/chat/completions", headers, body, timeout,
                     stream=stream)


def try_model(model, messages, key, timeout, on_delta=None, stop=None):
    """Try one Zen model. Returns (text, model, usage) or (None, reason, None)."""
    try:
        resp = post(model, messages, key, timeout, stream=on_delta is not None)
        if resp.status_code == 400 and messages[0]["role"] == "system":
            resp = post(model, merge_system(messages), key, timeout,
                        stream=on_delta is not None)
    except requests.exceptions.Timeout:
        return None, "timeout", None
    except requests.exceptions.ConnectionError as error:
        log_error("zen connection", error)
        raise AIError("Cannot reach OpenCode Zen. Check your internet connection.")
    except requests.exceptions.RequestException as error:
        log_error("zen request", error)
        return None, scrub(error, key), None

    if resp.status_code == 401:
        raise AIError("OpenCode Zen says the API key is not valid (401). "
                      "Check OPENCODE_API_KEY in the .env file.")
    if resp.status_code != 200:
        reason = f"HTTP {resp.status_code}"
        if _quota(resp):
            reason += " quota"
        return None, reason + ": " + scrub(resp.text, key)[:80], None

    if on_delta is not None:
        parts = []
        for raw in resp.iter_lines():
            line = raw.decode("utf-8", "replace") if isinstance(raw, bytes) else raw
            if not str(line or "").strip().startswith("data:"):
                continue
            piece = parse_sse_line(line)
            if piece:
                if stop is not None and not parts:
                    stop()
                parts.append(piece)
                on_delta(piece)
        text = re.sub(r"<think>.*?</think>", "", "".join(parts), flags=re.S).strip()
        return (text, model, {}) if text else (None, "empty answer", None)

    try:
        data = resp.json()
    except ValueError:
        return None, "bad JSON", None
    if not isinstance(data, dict):
        return None, "bad JSON", None
    if data.get("error"):
        return None, scrub(data["error"], key)[:100], None
    text = re.sub(r"<think>.*?</think>", "",
                  extract_openai_text(data), flags=re.S).strip()
    if not text:
        return None, "empty answer", None
    return text, model, extract_usage(data)


def ask(messages, config, on_delta=None):
    """Ask OpenCode Zen. Manual choice stays locked; Auto Free routes free only.

    On 429/quota the whole provider is limited for the cooldown (30 min)
    and no other OpenCode model is tried for the same request; the caller
    falls back to a different provider. Paid models are never auto-routed.
    """
    config = config or {}
    key = get_key(config)
    if not key:
        raise AIError("No API key. Add OPENCODE_API_KEY=your_key to the .env file.")

    # Refresh the live catalog on demand; cache/fallback keeps it usable offline.
    fetch_models(config)
    free = auto_free_models(config)
    if not free:
        free = list(AUTO_FREE_ORDER)

    manual_model = ""
    if str(config.get("provider", "")).upper() == NAME and config.get("manual_lock"):
        manual_model = str(config.get("model") or "").strip()

    candidates = [manual_model] if manual_model else []
    candidates += [m for m in free if m != manual_model]

    timeout = config.get("timeout", 60)
    errors = []
    for index, model in enumerate(candidates):
        with terminal.thinking("thinking...") as stop:
            text, _tried, usage = try_model(
                model, messages, key, timeout, on_delta,
                stop if on_delta else None)
        if text:
            terminal.set_model(model)
            if index > 0:
                terminal.info(f"routed: {model}")
            return text, model, usage
        if _is_quota_failure(_tried):
            # First 429/quota: limit the whole provider for the cooldown
            # and do NOT try other OpenCode models for this request.
            set_limit()
            terminal.warn(
                f"{DISPLAY} limited for {COOLDOWN_SECONDS // 60} min "
                "(cooldown); trying another provider")
            raise AIError(
                f"{DISPLAY} limited (30 min cooldown); "
                "try again after cooldown")
        errors.append(f"{model}: {_tried}")
        if manual_model and index == 0 and not (_tried or "").startswith("HTTP 429") \
                and "quota" not in str(_tried).lower():
            raise AIError(f"OpenCode Zen ({model}): {_tried}")
    raise AIError("OpenCode Zen failed. Last error: " + (errors[-1] if errors else "no free model"))


__all__ = [
    "NAME", "DISPLAY", "BASE_URL", "ENV_KEY", "FALLBACK_FREE_MODELS",
    "AUTO_FREE_ORDER", "get_key", "mask_key", "is_free", "badge",
    "fetch_models", "cached_models", "model_ids", "auto_free_models",
    "test_key", "ask", "is_limited", "set_limit", "clear_limit",
    "limit_remaining",
]
