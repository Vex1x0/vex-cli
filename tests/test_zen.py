"""Tests for the OpenCode Zen provider upgrade."""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from providers import zen  # noqa: E402
from providers.openrouter import AIError  # noqa: E402

sample_credential = "zenunit-dummy-1234abcd"


class Resp:
    def __init__(self, status=200, payload=None, text=""):
        self.status_code = status
        self._payload = payload
        self.text = text or (json.dumps(payload) if payload is not None else "")

    def json(self):
        if self._payload is None:
            raise ValueError("no json")
        return self._payload

    def iter_lines(self):
        return iter([])


def test_catalog_constants():
    assert zen.NAME == "OPENCODE_ZEN"
    assert zen.DISPLAY == "OpenCode Zen"
    assert zen.BASE_URL == "https://opencode.ai/zen/v1"
    assert zen.ENV_KEY == "OPENCODE_API_KEY"
    assert len(zen.FALLBACK_FREE_MODELS) == 11
    assert zen.AUTO_FREE_ORDER == [
        "deepseek-v4.1-flash-free", "hy4-flash-free",
        "mimo-v2.6-flash-free", "big-pickle",
        "nemotron-3.5-lightning-free",
    ]


def test_free_and_paid_badges():
    assert zen.is_free("deepseek-v4.1-flash-free")
    assert zen.is_free({"id": "big-pickle", "cost": {"text": {
        "input": {"price": 0}, "output": {"price": 0}}}})
    assert not zen.is_free({"id": "claude-opus-5", "cost": {"text": {
        "input": {"price": 3}, "output": {"price": 15}}}})
    assert zen.badge("big-pickle") == "FREE"
    assert zen.badge("claude-opus-5") == "PAID"


def test_fallback_when_fetch_fails(monkeypatch):
    monkeypatch.setattr(zen, "_CACHE", None)
    monkeypatch.setattr(zen, "CACHE_FILE", os.devnull)
    monkeypatch.setattr(zen.requests, "get", lambda *a, **k: Resp(500, text="down"))
    assert zen.fetch_models(force=True) is None
    assert zen.model_ids() == zen.FALLBACK_FREE_MODELS
    assert zen.auto_free_models() == zen.AUTO_FREE_ORDER


def test_live_fetch_and_cache(monkeypatch, tmp_path):
    payload = {"object": "list", "data": [
        {"id": "deepseek-v4.1-flash-free", "cost": {"text": {
            "input": {"price": 0}, "output": {"price": 0}}}},
        {"id": "claude-opus-5", "cost": {"text": {
            "input": {"price": 3}, "output": {"price": 15}}}},
    ]}
    calls = []

    def fake_get(url, headers=None, timeout=12):
        calls.append((url, headers))
        return Resp(200, payload)

    monkeypatch.setattr(zen, "_CACHE", None)
    monkeypatch.setattr(zen, "CACHE_FILE", str(tmp_path / "zen_models.json"))
    monkeypatch.setenv(zen.ENV_KEY, sample_credential)
    monkeypatch.setattr(zen.requests, "get", fake_get)
    models = zen.fetch_models(force=True)
    assert len(models) == 2
    assert calls[0][0] == zen.BASE_URL + "/models"
    assert calls[0][1]["Authorization"] == "Bearer " + sample_credential
    assert zen.fetch_models() == models  # cached, no extra HTTP call
    assert len(calls) == 1
    ids = zen.model_ids()
    assert ids[0] == "deepseek-v4.1-flash-free"
    assert "claude-opus-5" in ids
    assert "claude-opus-5" not in zen.auto_free_models()  # paid never auto-route


def test_keys_test_masked(monkeypatch, tmp_path):
    monkeypatch.setenv(zen.ENV_KEY, sample_credential)
    monkeypatch.setattr(zen, "_CACHE", None)
    monkeypatch.setattr(zen, "CACHE_FILE", str(tmp_path / "zen_models.json"))
    seen = []

    def fake_get(url, headers=None, timeout=12):
        seen.append((url, headers))
        return Resp(200, {"data": [{"id": "big-pickle"}]})

    monkeypatch.setattr(zen.requests, "get", fake_get)
    result = zen.test_key()
    assert result["ok"] and result["status"] == 200
    assert result["masked"].endswith("abcd") and sample_credential not in result["masked"]
    assert seen[0][1]["Authorization"] == "Bearer " + sample_credential
    assert "Bearer " + sample_credential not in json.dumps(result)


def test_auto_free_quota_limits_provider(monkeypatch):
    monkeypatch.setenv(zen.ENV_KEY, sample_credential)
    monkeypatch.setattr(zen, "_CACHE", None)
    monkeypatch.setattr(zen, "CACHE_FILE", os.devnull)
    monkeypatch.setattr(zen.requests, "get", lambda *a, **k: Resp(500, text="offline"))
    posted = []

    def fake_post(url, headers, body, timeout, stream=False):
        posted.append(body["model"])
        return Resp(429, text="quota exceeded")

    monkeypatch.setattr(zen, "http_post", fake_post)
    try:
        zen.ask([{"role": "user", "content": "hi"}],
                {"provider": zen.NAME, "zen_auto_free": True})
    except AIError:
        pass
    else:
        raise AssertionError("expected AIError after 429/quota")
    # Only 1 OpenCode call: no other OpenCode free model is tried.
    assert posted == ["deepseek-v4.1-flash-free"]
    assert zen.is_limited()
    assert 0 < zen.limit_remaining() <= zen.COOLDOWN_SECONDS
    zen.clear_limit()
    assert not zen.is_limited()
    assert zen.limit_remaining() == 0


def test_quota_circuit_breaker_helpers():
    zen.clear_limit()
    assert not zen.is_limited()
    assert zen.limit_remaining() == 0
    zen.set_limit(seconds=60)
    assert zen.is_limited()
    assert 0 < zen.limit_remaining() <= 60
    zen.clear_limit()
    assert not zen.is_limited()
    assert zen.limit_remaining() == 0


def test_manual_lock_and_paid_manual(monkeypatch):
    monkeypatch.setenv(zen.ENV_KEY, sample_credential)
    monkeypatch.setattr(zen, "_CACHE", None)
    monkeypatch.setattr(zen, "CACHE_FILE", os.devnull)
    monkeypatch.setattr(zen.requests, "get", lambda *a, **k: Resp(500, text="offline"))
    posted = []

    def fake_post(url, headers, body, timeout, stream=False):
        posted.append(body["model"])
        return Resp(200, {"choices": [{"message": {"content": "reply"}}]})

    monkeypatch.setattr(zen, "http_post", fake_post)
    config = {"provider": zen.NAME, "model": "big-pickle", "manual_lock": True}
    zen.ask([{"role": "user", "content": "one"}], config)
    zen.ask([{"role": "user", "content": "two"}], config)
    assert posted == ["big-pickle", "big-pickle"]
    assert config["model"] == "big-pickle"


def test_commands_menu_and_keys(monkeypatch, capsys):
    from commands.keys import cmd_keys
    from commands.model import cmd_auto, cmd_model
    from core import router
    from providers import catalog
    from ui import menu, terminal

    monkeypatch.setattr(zen, "_CACHE", None)
    monkeypatch.setattr(zen, "CACHE_FILE", os.devnull)
    monkeypatch.setattr(zen.requests, "get", lambda *a, **k: Resp(
        200, {"data": [{"id": m} for m in zen.FALLBACK_FREE_MODELS]}))
    monkeypatch.setenv(zen.ENV_KEY, sample_credential)

    lines = []
    monkeypatch.setattr(terminal, "raw", lambda *a: lines.append(" ".join(str(x) for x in a)))
    monkeypatch.setattr(terminal, "ok", lambda *a: lines.append(" ".join(str(x) for x in a)))
    monkeypatch.setattr(terminal, "error", lambda *a: lines.append(" ".join(str(x) for x in a)))

    result = zen.test_key()
    assert result["ok"] and result["status"] == 200
    assert result["masked"].endswith("abcd")

    # /model list shows fetched count + free count, badges and search
    cfg = {"provider": "AUTO", "models": ["z-ai/glm-5.3:free"]}
    rows, filtered, stats = menu.format_model_rows(cfg)
    assert stats == (11, 11, 0), stats
    assert "11 models fetched" in rows[0]
    assert "[FREE]" in "\n".join(rows)
    _rows, filtered, _stats = menu.format_model_rows(cfg, "big-pickle")
    assert [e[1] for e in filtered] == ["big-pickle"]

    # /model <id> locks user choice; /auto enables Auto Free
    saved = []
    monkeypatch.setattr("commands.model.save_config", lambda c: saved.append(dict(c)))
    cmd_model("zen/big-pickle", {"config": cfg})
    assert cfg["provider"] == zen.NAME and cfg["model"] == "big-pickle"
    assert cfg["manual_lock"] is True and cfg["zen_auto_free"] is False
    cmd_auto("on", {"config": cfg})
    assert cfg["zen_auto_free"] is True and cfg["manual_lock"] is False
    assert cfg["model"] == zen.AUTO_FREE_ORDER[0]

    # router has /keys and /auto; existing catalog untouched
    assert "keys" in router.COMMANDS and "auto" in router.COMMANDS
    assert all(name in [n for n, _ in catalog(cfg)]
               for name in ("GROQ", "CLOUDFLARE", "OPENROUTER"))

    # /keys OpenCode test -> OK, masked, no raw key in output
    cmd_keys("OpenCode test", {"config": cfg})
    joined = "\n".join(lines)
    assert "OK" in joined and "HTTP 200" in joined
    assert sample_credential not in joined
    assert "GET https://opencode.ai/zen/v1/models" in joined
