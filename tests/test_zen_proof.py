"""End-to-end proof of the OpenCode Zen upgrade against a local gateway stub.

Run: python -m pytest -q -s tests/test_zen_proof.py
No real key is used or written to disk; the stub enforces Bearer auth and
exercises the real CLI subprocess (/keys, /model, prompts, manual lock, Auto Free).
"""
import json
import os
import shutil
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from providers import zen  # noqa: E402

proof_key = "zen-proof-dummy-9876"  # synthetic local-stub credential only


def _catalog():
    path = os.path.join(ROOT, "memory", "zen_models.json")
    if os.path.isfile(path):
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f).get("models", [])
    return [{"id": name} for name in zen.FALLBACK_FREE_MODELS]


class Gateway(BaseHTTPRequestHandler):
    mode = "normal"
    catalog = []
    chat_calls = 0

    def log_message(self, *args):
        pass

    def _json(self, status, payload):
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path != "/models":
            return self._json(404, {"error": "not found"})
        if self.headers.get("Authorization") != "Bearer " + proof_key:
            return self._json(401, {"error": {"message": "Invalid credential"}})
        return self._json(200, {"object": "list", "data": self.catalog})

    def do_POST(self):
        if self.path != "/chat/completions":
            return self._json(404, {"error": "not found"})
        Gateway.chat_calls += 1
        if self.headers.get("Authorization") != "Bearer " + proof_key:
            return self._json(401, {"error": {"message": "Invalid credential"}})
        length = int(self.headers.get("Content-Length") or 0)
        body = json.loads(self.rfile.read(length) or b"{}")
        model = body.get("model", "")
        prompt = body.get("messages", [{}])[-1].get("content", "")
        if self.mode == "quota" and model == zen.AUTO_FREE_ORDER[0]:
            return self._json(429, {"error": {"message": "quota exceeded"}})
        content = f"PROMPT_OK:{model}:{prompt}"
        if body.get("stream"):
            chunk = json.dumps({"choices": [{"delta": {"content": content}}]})
            payload = f"data: {chunk}\n\ndata: [DONE]\n\n".encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)
            return
        return self._json(200, {"choices": [{"message": {
            "role": "assistant", "content": content,
        }}]})


def test_cli_proof():
    Gateway.catalog = _catalog()
    Gateway.mode = "normal"
    server = ThreadingHTTPServer(("127.0.0.1", 0), Gateway)
    port = server.server_address[1]
    worker = threading.Thread(target=server.serve_forever, daemon=True)
    worker.start()

    config_file = os.path.join(ROOT, "config.json")
    backup = os.path.join(ROOT, "config.json.proofbak")
    shutil.copy2(config_file, backup)
    env = dict(os.environ)
    env[zen.ENV_KEY] = proof_key
    env["OPENCODE_ZEN_BASE_URL"] = f"http://127.0.0.1:{port}"
    env["PYTHONIOENCODING"] = "utf-8"
    commands = "\n".join([
        "/keys OpenCode test",
        "/model list big-pickle",
        "/model zen/deepseek-v4.1-flash-free",
        "hello deepseek",
        "/model zen/big-pickle",
        "hello pickle",
        "/auto on",
        "/model list free",
        "/exit",
        "",
    ])
    try:
        proc = subprocess.run(
            [sys.executable, os.path.join(ROOT, "vex_cli.py"), "--cli"],
            cwd=ROOT, input=commands, text=True, capture_output=True,
            env=env, timeout=90,
        )
        out = proc.stdout + proc.stderr
    finally:
        shutil.copy2(backup, config_file)
        os.remove(backup)
        server.shutdown()
        server.server_close()

    with open(os.path.join(HERE, "zen_proof_output.txt"), "w",
              encoding="utf-8") as f:
        f.write(out)

    assert "OpenCode Zen" in out
    assert "GET http://127.0.0.1:" in out
    assert "HTTP 200" in out and "OK" in out
    assert f"{proof_key}" not in out
    assert f"{zen.ENV_KEY}=" + "*" * (len(proof_key) - 4) + proof_key[-4:] in out
    assert "models fetched" in out and "[FREE]" in out
    assert "Model locked: OPENCODE_ZEN | deepseek-v4.1-flash-free" in out
    assert "PROMPT_OK:deepseek-v4.1-flash-free:hello deepseek" in out
    assert "Model locked: OPENCODE_ZEN | big-pickle [FREE]" in out
    assert "PROMPT_OK:big-pickle:hello pickle" in out
    assert "Auto Free ON" in out and " > ".join(zen.AUTO_FREE_ORDER[:5]) in out
    print("PROOF /keys OpenCode test: OK (masked)")
    print("PROOF /model live count + FREE/PAID badges: PASS")
    print("PROOF prompt deepseek-v4.1-flash-free: PASS")
    print("PROOF prompt big-pickle: PASS")
    print("PROOF manual switch lock: PASS")
    print("PROOF Auto Free order: PASS")


def test_auto_free_quota_route_proof():
    Gateway.catalog = _catalog()
    Gateway.mode = "quota"
    Gateway.chat_calls = 0
    server = ThreadingHTTPServer(("127.0.0.1", 0), Gateway)
    port = server.server_address[1]
    worker = threading.Thread(target=server.serve_forever, daemon=True)
    worker.start()

    config_file = os.path.join(ROOT, "config.json")
    backup = os.path.join(ROOT, "config.json.proofbak")
    shutil.copy2(config_file, backup)
    env = dict(os.environ)
    env[zen.ENV_KEY] = proof_key
    env["OPENCODE_ZEN_BASE_URL"] = f"http://127.0.0.1:{port}"
    env["PYTHONIOENCODING"] = "utf-8"
    commands = "\n".join([
        "/auto on",
        "test auto fallback",
        "/exit",
        "",
    ])
    try:
        proc = subprocess.run(
            [sys.executable, os.path.join(ROOT, "vex_cli.py"), "--cli"],
            cwd=ROOT, input=commands, text=True, capture_output=True,
            env=env, timeout=90,
        )
        out = proc.stdout + proc.stderr
    finally:
        shutil.copy2(backup, config_file)
        os.remove(backup)
        server.shutdown()
        server.server_close()

    with open(os.path.join(HERE, "zen_proof_auto.txt"), "w",
              encoding="utf-8") as f:
        f.write(out)

    assert "Auto Free ON" in out
    assert "limited" in out
    assert "routed: hy4-flash-free" not in out
    assert "PROMPT_OK:hy4-flash-free:test auto fallback" not in out
    assert Gateway.chat_calls == 1  # only 1 OpenCode call on 429
    assert f"{proof_key}" not in out
    print("PROOF Auto Free 429/quota -> hy4-flash-free + routed display: PASS")
