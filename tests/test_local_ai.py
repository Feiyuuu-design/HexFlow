"""Offline AI routing, constrained HTTP API and subprocess cleanup tests."""
import json
from pathlib import Path
import pytest
from hexflow import local_ai as ai, protocol_import


def test_asset_detection(tmp_path, monkeypatch):
    folder = tmp_path / "ai_runtime"
    assert ai.bundled_assets(folder) is None
    folder.mkdir()
    with pytest.raises(ValueError, match="incomplete"):
        ai.bundled_assets(folder)
    name = "llama-server.exe" if ai.sys.platform == "win32" else "llama-server"
    runner = folder / name
    runner.write_bytes(b"runner")
    runner.chmod(0o755)
    model = folder / "model.gguf"
    model.write_bytes(b"GGUFtest")
    with pytest.raises(ValueError, match="size"):
        ai.bundled_assets(folder)
    monkeypatch.setattr(ai, "MODEL_BYTES", 8)
    assert ai.bundled_assets(folder) == ai.LocalAssets(runner, model, cpu_only=ai.sys.platform == "win32")
    model.write_bytes(b"bad!test")
    with pytest.raises(ValueError, match="invalid"):
        ai.bundled_assets(folder)


@pytest.mark.parametrize("cpu", [False, True])
def test_private_command(cpu):
    assets = ai.LocalAssets(Path("runtime") / "engine", Path("runtime") / "weights")
    cmd = ai._command(assets, 34567, "secret", cpu)
    assert Path(cmd[0]) == assets.executable
    assert Path(cmd[cmd.index("-m") + 1]) == assets.model
    assert cmd[cmd.index("--host") + 1] == "127.0.0.1"
    assert cmd[cmd.index("--port") + 1] == "34567"
    assert cmd[cmd.index("--api-key") + 1] == "secret"
    assert "--no-webui" in cmd
    assert ("--device" in cmd) == cpu


def test_cpu_fallback_and_cleanup(monkeypatch):
    # The native child and HTTP calls are mocked in this unit test.
    monkeypatch.setattr(ai, "_private_port", lambda: 12345)
    started = []
    closed = []
    def launch(cmd, **kwargs):
        started.append(cmd)
        return object()
    def ready(process, port, token):
        if len(started) == 1:
            raise ai.StartupError("GPU unavailable")
    monkeypatch.setattr(ai.subprocess, "Popen", launch)
    monkeypatch.setattr(ai, "_wait_ready", ready)
    monkeypatch.setattr(ai, "_chat", lambda *args: "RESULT")
    monkeypatch.setattr(ai, "_stop", closed.append)
    assert ai.request_embedded(ai.LocalAssets(Path("/engine"), Path("/weights")), [], {}) == "RESULT"
    assert len(started) == len(closed) == 2
    assert "--device" in started[1]


def test_inference_error_no_retry_cleanup(monkeypatch):
    # The native child and HTTP calls are mocked in this unit test.
    monkeypatch.setattr(ai, "_private_port", lambda: 12345)
    process = object()
    closed = []
    monkeypatch.setattr(ai.subprocess, "Popen", lambda *a, **kw: process)
    monkeypatch.setattr(ai, "_wait_ready", lambda *a: None)
    def fail(*args):
        raise ValueError("inference failure")
    monkeypatch.setattr(ai, "_chat", fail)
    monkeypatch.setattr(ai, "_stop", closed.append)
    with pytest.raises(ValueError, match="inference failure"):
        ai.request_embedded(ai.LocalAssets(Path("/engine"), Path("/weights")), [], {})
    assert closed == [process]


@pytest.mark.parametrize("reason,valid", [("stop", True), ("length", False)])
def test_api_contract(reason, valid, monkeypatch):
    schema = {"type": "object", "additionalProperties": False}
    class Response:
        status = 200
        def read(self, maximum):
            return json.dumps({"choices": [{"finish_reason": reason, "message": {"content": "{}"}}]}).encode()
    class Client:
        def __init__(self, host, port, timeout):
            assert host == "127.0.0.1" and port == 34567
        def request(self, method, path, body, headers):
            assert method == "POST" and path == "/v1/chat/completions"
            assert headers["Authorization"] == "Bearer secret"
            payload = json.loads(body)
            assert payload["response_format"]["json_schema"]["schema"] == schema
            assert payload["stream"] is False
        def getresponse(self):
            return Response()
        def close(self):
            pass
    monkeypatch.setattr(ai.http.client, "HTTPConnection", Client)
    if valid:
        assert ai._chat(34567, "secret", [], schema) == "{}"
    else:
        with pytest.raises(ValueError, match="did not finish"):
            ai._chat(34567, "secret", [], schema)


def test_embedded_routing_uses_existing_validation(monkeypatch):
    assets = object()
    calls = []
    monkeypatch.setattr(protocol_import, "bundled_assets", lambda: assets)
    def embedded(found, messages, schema):
        assert found is assets
        assert protocol_import.DEMO_MANUAL_ASCII.strip() in messages[-1]["content"]
        assert schema == protocol_import.SCHEMAS["ascii"]
        calls.append(1)
        # 模拟模型拒绝，仍使用原本的严格草稿验证。
        return json.dumps({"status": "insufficient", "notes": "Missing facts",
                           "template": None, "sample_text": "", "expected": []})
    monkeypatch.setattr(protocol_import, "request_embedded", embedded)
    draft = protocol_import.generate_draft(protocol_import.DEMO_MANUAL_ASCII)
    assert draft.blocked and calls == [1]
    with pytest.raises(ValueError, match="7B only"):
        protocol_import.generate_draft(protocol_import.DEMO_MANUAL_ASCII, "qwen2.5:3b")


def test_cpu_only_packaged_runtime(monkeypatch):
    # The native child and HTTP calls are mocked in this unit test.
    monkeypatch.setattr(ai, "_private_port", lambda: 12345)
    started = []
    process = object()
    monkeypatch.setattr(ai, "_launch", lambda command, *_: started.append(command) or process)
    monkeypatch.setattr(ai, "_wait_ready", lambda *a: None)
    monkeypatch.setattr(ai, "_chat", lambda *a: "JSON")
    monkeypatch.setattr(ai, "_stop", lambda *a: None)
    assets = ai.LocalAssets(Path("engine"), Path("model"), cpu_only=True)
    assert ai.request_embedded(assets, [], {}) == "JSON"
    assert len(started) == 1 and "--device" in started[0]
