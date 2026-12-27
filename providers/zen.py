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

# Circuit breaker: ONLY a real HTTP 429 sets a cooldown (status-code based,
# never body-text matching). Duration: Retry-After header if present,
# otherwise DEFAULT_COOLDOWN_SECONDS (60s first offense, not 30 min).
COOLDOWN_SECONDS = 60
DEFAULT_COOLDOWN_SECONDS = 60
_limit_until = 0.0

# Last HTTP response seen (for /debug and error messages). Key is masked.
_last = {
    "status_code": None,
    "error_body": "",
    "retry_after": None,
    "model": "",
    "request_time": "",
}
_requests = 0
_tokens_used = 0

_CACHE = None  # (timestamp, [model dict, ...])


def is_limited():
    """True while the OpenCode Zen 429 circuit breaker is cooling down."""
    return time.time() < _limit_until


def set_limit(seconds=COOLDOWN_SECONDS):
    """Start (or restart) the cooldown after a 429/quota."""
    global _limit_until
    _limit_until = time.time() + seconds


def clear_limit():
    """Manual retry (/zenreset): clear cooldown AND last error immediately."""
    global _limit_until
    _limit_until = 0.0
    _last.update({
        "status_code": None,
        "error_body": "",
        "retry_after": None,
        "model": "",
        "request_time": "",
    })


def _retry_after_seconds(resp):
    """Seconds from a Retry-After header (delta-seconds or HTTP-date), or None."""
    headers = getattr(resp, "headers", None) or {}
    try:
        raw = headers.get("Retry-After") or headers.get("retry-after")
    except Exception:
        return None
    if raw is None:
        return None
    raw = str(raw).strip()
    if not raw:
        return None
    try:
        return max(0, int(raw))
    except ValueError:
        pass
    try:
        from email.utils import parsedate_to_datetime
        when = parsedate_to_datetime(raw)
        if when is not None:
            import datetime as _dt
            now = _dt.datetime.now(when.tzinfo)
            return max(0, int((when - now).total_seconds()))
    except Exception:
        pass
    return None


def _record_response(model, key, resp):
    """Save the last response (masked) for /debug; log failures before cooldown."""
    import datetime as _dt
    code = getattr(resp, "status_code", 0)
    body = ""
    if code != 200:
        try:
            body = scrub(resp.text, key)[:300]
        except Exception:
            body = ""
    retry_after = _retry_after_seconds(resp)
    global _requests
    _requests += 1
    _last.update({
        "status_code": code,
        "error_body": body,
        "retry_after": retry_after,
        "model": str(model or ""),
        "request_time": _dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    })
    if code != 200:
        log_error(
            "zen http",
            f"provider={NAME} model={model} key=...{key[-4:] if key else ''} "
            f"status={code} retry_after={retry_after} body={body[:200]}")


def last_info():
    """Copy of the last recorded response (safe, masked)."""
    return dict(_last)


def debug_info(config=None):
    """Safe /debug output: provider, model, masked key, cooldown, last response."""
    config = config or {}
    key = get_key(config)
    return {
        "provider": NAME,
        "model": _last.get("model") or str(config.get("model") or ""),
        "key_last4": key[-4:] if len(key) >= 4 else ("****" if key else ""),
        "key_loaded": bool(key),
        "base_url": base_url(config),
        "requests_this_session": _requests,
        "tokens_used": _tokens_used,
        "cooldown_active": is_limited(),
        "remaining_sec": limit_remaining(),
        "remaining_cooldown_sec": limit_remaining(),
        "last_status_code": _last.get("status_code"),
        "last_error_body": _last.get("error_body") or "",
        "last_retry_after": _last.get("retry_after"),
        "last_request_time": _last.get("request_time") or "",
    }


def limit_remaining():
    """Seconds left in the cooldown (0 when not limited)."""
    if not is_limited():
        return 0
    return max(0, int(_limit_until - time.time()))


def _status_of(reason):
    """HTTP status code at the start of a try_model reason ('HTTP 429 ...'), or None."""
    m = re.match(r"HTTP\s+(\d{3})\b", str(reason or ""))
    return int(m.group(1)) if m else None


def _is_auth_failure(reason):
    """True only for HTTP 401/403 (never cooldown these)."""
    return _status_of(reason) in (401, 403)


def _is_quota_failure(reason):
    """True ONLY for a real HTTP 429 status. Body text never counts."""
    return _status_of(reason) == 429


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


def key_info(config=None):
    """Diagnostic info (safe): where .env was loaded, and masked key details."""
    from core import env_file as _env_file
    key = get_key(config)
    return {
        "env_path": _env_file(),
        "key_loaded": bool(key),
        "key_length": len(key),
        "key_last4": key[-4:] if len(key) >= 4 else ("****" if key else ""),
    }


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
    """Cooldown classification is status-code only: 429 yes, everything else no."""
    return getattr(resp, "status_code", None) == 429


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
        if resp.status_code == 400 and messages and messages[0].get("role") == "system":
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

    _record_response(model, key, resp)
    if resp.status_code != 200:
        body = scrub(resp.text, key)[:200]
        retry_after = _last.get("retry_after")
        reason = f"HTTP {resp.status_code} model={model} key=...{key[-4:] if key else ''}"
        if retry_after is not None:
            reason += f" Retry-After={retry_after}s"
        if resp.status_code in (401, 403):
            reason += " auth"
        return None, reason + (f": {body}" if body else ""), None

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
    usage = extract_usage(data)
    globals()["_tokens_used"] = globals().get("_tokens_used", 0) + sum(
        int(v) for v in usage.values() if isinstance(v, int))
    return text, model, usage


def ask(messages, config, on_delta=None):
    """Ask OpenCode Zen. Manual choice stays locked; Auto Free routes free only.

    Only a real HTTP 429 sets a cooldown (Retry-After header if present,
    else 60 sec); no other OpenCode model is then tried for this request
    and the caller falls back to a different provider. Paid models are
    never auto-routed. 401/403/404/400 NEVER set cooldown (real error shown).
    """
    config = config or {}
    key = get_key(config)
    if not key:
        raise AIError("No API key. Add OPENCODE_API_KEY=your_key to the .env file.")

    # If a previous real-429 cooldown is active, fail fast with remaining time.
    # (401/403/404/400 never set this; /zenreset clears it + last error.)
    if is_limited():
        left = limit_remaining()
        raise AIError(
            f"{DISPLAY} limited (local cooldown, {left} sec left, "
            f"last_status={_last.get('status_code')}). "
            "Use /zenreset to clear if this was stale.")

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
        # Auth errors (401/403): never cooldown, never retry-spam other
        # models. Last error is kept for /debug (only /zenreset clears it).
        if _is_auth_failure(_tried):
            raise AIError(f"OpenCode Zen ({model}): {_tried}")
        if _is_quota_failure(_tried):
            # ONLY a real HTTP 429 reaches here. Cooldown = Retry-After
            # header if present, else DEFAULT_COOLDOWN_SECONDS (60s).
            retry_after = _last.get("retry_after")
            seconds = retry_after if retry_after is not None else DEFAULT_COOLDOWN_SECONDS
            set_limit(seconds)
            left = limit_remaining()
            terminal.warn(
                f"{DISPLAY} limited for {left} sec (HTTP 429"
                + (f", Retry-After={retry_after}s" if retry_after is not None else "")
                + f", key=...{key[-4:] if key else ''}); trying another provider")
            raise AIError(
                f"{DISPLAY} limited (HTTP 429, cooldown {left} sec"
                + (f", Retry-After={retry_after}s" if retry_after is not None else "")
                + f", key=...{key[-4:] if key else ''}): "
                + (_last.get("error_body") or _tried)[:160])
        errors.append(f"{model}: {_tried}")
        if manual_model and index == 0:
            raise AIError(f"OpenCode Zen ({model}): {_tried}")
    raise AIError("OpenCode Zen failed. Last error: " + (errors[-1] if errors else "no free model"))


__all__ = [
    "NAME", "DISPLAY", "BASE_URL", "ENV_KEY", "FALLBACK_FREE_MODELS",
    "AUTO_FREE_ORDER", "get_key", "mask_key", "is_free", "badge",
    "fetch_models", "cached_models", "model_ids", "auto_free_models",
    "test_key", "ask", "is_limited", "set_limit", "clear_limit",
    "limit_remaining", "key_info", "debug_info", "last_info",
    "DEFAULT_COOLDOWN_SECONDS",
]
