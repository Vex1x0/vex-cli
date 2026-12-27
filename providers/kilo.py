# Kilo provider (first/default) + shared OpenAI-compatible helper used by
# the Google and NVIDIA providers. Keys come only from the environment;
# they are never printed (last 4 characters only).
import time

import requests

from core import log_error
from providers.common import (
    ProviderError,
    ProviderSkip,
    env,
    extract_openai_text,
    extract_usage,
    http_post,
    http_reason,
    log_failure,
    models_for,
)
from ui import terminal

NAME = "KILO"
BASE_URL = "https://api.kilo.ai/api/gateway"
ENV_KEY = "KILO_API_KEY"  # read via os.environ / .env only
MODELS = ["kilo-auto/free"]
DEFAULT_COOLDOWN_SECONDS = 60

_STATE = {}


def _state(name):
    return _STATE.setdefault(name, {
        "requests": 0, "tokens": 0, "status": None, "body": "",
        "retry_after": None, "limit_until": 0.0, "time": "", "model": "",
    })


def _retry_after_seconds(resp):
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
        return None


def _record(name, model, key, resp, usage=None):
    import datetime as _dt
    st = _state(name)
    code = getattr(resp, "status_code", 0)
    body = ""
    if code != 200:
        try:
            body = (resp.text or "").replace(key, "[redacted]")[:300] if key else (resp.text or "")[:300]
        except Exception:
            body = ""
    st["requests"] += 1
    if usage:
        st["tokens"] += sum(int(v) for v in usage.values() if isinstance(v, int))
    st.update({
        "status": code, "body": body,
        "retry_after": _retry_after_seconds(resp),
        "time": _dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "model": str(model or ""),
    })
    if code != 200:
        log_error("kilo http",
                  f"provider={name} model={model} key=...{key[-4:] if key else ''} "
                  f"status={code} retry_after={st['retry_after']} body={body[:200]}")
    return st


def is_limited(name=NAME):
    return time.time() < _state(name)["limit_until"]


def remaining(name=NAME):
    if not is_limited(name):
        return 0
    return max(0, int(_state(name)["limit_until"] - time.time()))


def clear_cooldown(name=None):
    names = [name] if name else list(_STATE)
    for n in names:
        _state(n)["limit_until"] = 0.0


def debug_info_for(name, base_url, env_key, config=None):
    config = config or {}
    key = env(env_key)
    st = _state(name)
    return {
        "provider": name,
        "model": st["model"] or str(config.get("model") or ""),
        "key_last4": key[-4:] if len(key) >= 4 else ("****" if key else ""),
        "key_loaded": bool(key),
        "base_url": base_url,
        "requests_this_session": st["requests"],
        "tokens_used": st["tokens"],
        "last_status_code": st["status"],
        "last_retry_after": st["retry_after"],
        "last_error_body": st["body"] or "",
        "last_request_time": st["time"] or "",
        "cooldown_active": is_limited(name),
        "remaining_cooldown_sec": remaining(name),
    }


def badge(model):
    """FREE for :free / kilo-auto/free models, otherwise a credit warning."""
    if "free" in str(model).lower():
        return "FREE"
    return "PAID - uses credit"


def ask_with(name, base_url, env_names, models, messages, config, on_delta=None):
    """One OpenAI-compatible provider. 401/403/402 stop (no retry loop);
    only a real 429 sets a per-provider cooldown, then raises so the caller
    falls back to the next provider."""
    config = config or {}
    key = env(*env_names)
    if not key:
        raise ProviderSkip(name, f"missing {env_names[0]}")
    if is_limited(name):
        raise ProviderError(
            f"HTTP 429 cooldown active remaining={remaining(name)}s "
            f"key=...{key[-4:] if key else ''}")
    timeout = config.get("timeout", 60)
    headers = {"Authorization": "Bearer " + key,
               "Content-Type": "application/json"}
    candidates = models_for(name, models, config)
    chosen = str(config.get("provider", "")).upper()
    preferred = str(config.get("model") or "").strip()
    if chosen == name and preferred and preferred not in candidates:
        candidates = [preferred] + candidates
    last = "no model"
    for model in candidates:
        body = {"model": model, "messages": messages}
        try:
            resp = http_post(base_url + "/chat/completions", headers, body, timeout)
        except requests.exceptions.Timeout:
            last = "timeout"
            terminal.warn(f"{name} {model} skip: timeout")
            continue
        except requests.exceptions.ConnectionError as error:
            log_error(f"{name.lower()} connection", error)
            raise ProviderError(f"cannot reach {name}")
        except requests.exceptions.RequestException as error:
            log_error(f"{name.lower()} request", error)
            last = "request error"
            terminal.warn(f"{name} {model} skip: request error")
            continue

        st = _record(name, model, key, resp)
        code = resp.status_code
        if code in (401, 403):
            raise ProviderSkip(
                name,
                f"HTTP {code} invalid key ...{key[-4:]}: {st['body'][:120]}")
        if code == 402:
            raise ProviderSkip(
                name,
                f"HTTP 402 no credit ...{key[-4:]}: {st['body'][:120]}")
        if code == 429:
            retry_after = st["retry_after"]
            seconds = retry_after if retry_after is not None else DEFAULT_COOLDOWN_SECONDS
            st["limit_until"] = time.time() + seconds
            terminal.warn(
                f"{name} limited for {remaining(name)} sec (HTTP 429"
                + (f", Retry-After={retry_after}s" if retry_after is not None else "")
                + f", key=...{key[-4:]}); trying another provider")
            raise ProviderError(
                f"HTTP 429 rate limit cooldown={seconds}s "
                + (f"Retry-After={retry_after}s " if retry_after is not None else "")
                + f"key=...{key[-4:]}: {st['body'][:120]}")
        if code != 200:
            log_failure(name, model, resp)
            last = http_reason(resp)
            continue

        try:
            data = resp.json()
        except ValueError:
            last = "bad JSON"
            terminal.warn(f"{name} {model} skip: bad JSON")
            continue
        if isinstance(data, dict) and data.get("error"):
            last = str(data["error"])[:80]
            log_error(f"{name} {model}", last)
            terminal.warn(f"{name} {model} skip: API error")
            continue
        text = extract_openai_text(data)
        if not text:
            last = "empty answer"
            terminal.warn(f"{name} {model} skip: empty answer")
            continue
        usage = extract_usage(data)
        if usage:
            _state(name)["tokens"] += sum(
                int(v) for v in usage.values() if isinstance(v, int))
        terminal.set_model(model)
        return text, model, usage
    raise ProviderError(last)


def ask(messages, config, on_delta=None):
    return ask_with(NAME, BASE_URL, (ENV_KEY,), MODELS, messages, config, on_delta)


def debug_info(config=None):
    return debug_info_for(NAME, BASE_URL, ENV_KEY, config)


__all__ = ["NAME", "BASE_URL", "ENV_KEY", "MODELS", "ask", "badge",
           "debug_info", "debug_info_for", "ask_with", "is_limited",
           "remaining", "clear_cooldown", "DEFAULT_COOLDOWN_SECONDS"]
