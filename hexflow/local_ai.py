"""Run the bundled Qwen model through an application-owned llama.cpp child."""
from dataclasses import dataclass
import http.client
import json
import os
from pathlib import Path
import secrets
import socket
import subprocess
import sys
import time


MODEL_NAME = "qwen2.5:7b"
MODEL_BYTES = 4683073952
MODEL_SHA256 = "2bada8a7450677000f678be90653b85d364de7db25eb5ea54136ada5f3933730"
MAX_RESPONSE = 256 * 1024
STARTUP_TIMEOUT = 90
GENERATION_TIMEOUT = 360


@dataclass(frozen=True)
class LocalAssets:
    executable: Path
    model: Path
    cpu_only: bool = False


class StartupError(ValueError):
    """The private server did not load its model."""


def runtime_directory():
    """固定从应用资源目录查找，不运行 PATH 上的任意程序。"""
    if getattr(sys, "frozen", False):
        executable_dir = Path(sys.executable).resolve().parent
        if sys.platform == "darwin":
            return executable_dir.parent / "Resources" / "ai_runtime"
        return executable_dir / "ai_runtime"
    return Path(__file__).resolve().parents[1] / "ai_runtime"


def bundled_assets(directory=None):
    """没有离线资源的轻量版返回 None；不完整的离线包明确报错。"""
    root = runtime_directory() if directory is None else Path(directory)
    if not root.exists():
        return None
    executable = root / ("llama-server.exe" if sys.platform == "win32" else "llama-server")
    model = root / "model.gguf"
    if not executable.is_file() or not model.is_file():
        raise ValueError("Bundled AI files are incomplete. Re-extract the full offline package.")
    if model.stat().st_size != MODEL_BYTES:
        raise ValueError("Bundled AI model has an unexpected size. Re-extract the full offline package.")
    with model.open("rb") as stream:
        if stream.read(4) != b"GGUF":
            raise ValueError("Bundled AI model is invalid.")
    if not os.access(executable, os.X_OK):
        raise ValueError("Bundled AI executable is not executable. Re-extract the full offline package.")
    return LocalAssets(executable, model, cpu_only=sys.platform == "win32")


def _private_port():
    # OS 分配临时本机端口，不使用用户 Ollama 的 11434。
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def _command(assets, port, token, cpu):
    # GPU 优先；当启动失败时使用 CPU，避免依赖特定显卡。
    cmd = [str(assets.executable), "-m", str(assets.model),
           "--host", "127.0.0.1", "--port", str(port), "--api-key", token,
           "--ctx-size", "16384", "--parallel", "1", "--no-webui"]
    if cpu:
        cmd += ["--device", "none", "--n-gpu-layers", "0", "--fit", "off", "--no-kv-offload"]
    else:
        cmd += ["--n-gpu-layers", "auto"]
    return cmd


def _stop(process):
    # 只结束本次启动的子进程，不触碰用户自己的 Ollama。
    if process.poll() is None:
        process.terminate()
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()


def _wait_ready(process, port, token):
    deadline = time.monotonic() + STARTUP_TIMEOUT
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise StartupError("Bundled AI engine exited during model startup.")
        connection = http.client.HTTPConnection("127.0.0.1", port, timeout=1)
        try:
            connection.request("GET", "/health", headers={"Authorization": "Bearer " + token})
            response = connection.getresponse()
            response.read(2048)
            if response.status == 200 and process.poll() is None:
                return
        except (OSError, http.client.HTTPException):
            pass
        finally:
            connection.close()
        time.sleep(0.25)
    raise StartupError("Bundled AI engine did not become ready in time.")


def _chat(port, token, messages, schema):
    # 与现有 Ollama 后端共享提示词和严格 JSON schema，而不是直接信任模型。
    payload = {"model": MODEL_NAME, "messages": messages, "temperature": 0,
               "stream": False, "max_tokens": 4096,
               "response_format": {"type": "json_schema", "json_schema":
                                   {"name": "protocol", "schema": schema, "strict": True}}}
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=GENERATION_TIMEOUT)
    try:
        connection.request("POST", "/v1/chat/completions",
                           body=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
                           headers={"Content-Type": "application/json",
                                    "Authorization": "Bearer " + token})
        response = connection.getresponse()
        if response.status != 200:
            raise ValueError(f"Bundled AI returned HTTP {response.status}.")
        data = response.read(MAX_RESPONSE + 1)
        if len(data) > MAX_RESPONSE:
            raise ValueError("Bundled AI response exceeds the size limit.")
        body = json.loads(data)
        choices = body.get("choices") if isinstance(body, dict) else None
        if not isinstance(choices, list) or len(choices) != 1:
            raise ValueError("Bundled AI returned an invalid response.")
        choice = choices[0]
        if not isinstance(choice, dict) or choice.get("finish_reason") != "stop":
            raise ValueError("Bundled AI did not finish its response. Try a shorter manual excerpt.")
        message = choice.get("message")
        if not isinstance(message, dict) or not isinstance(message.get("content"), str):
            raise ValueError("Bundled AI returned no structured model output.")
        return message["content"]
    except (OSError, http.client.HTTPException) as error:
        raise ValueError("Bundled AI generation timed out or the engine stopped.") from error
    finally:
        connection.close()


def _launch(cmd, assets, env):
    options = dict(cwd=str(assets.executable.parent), env=env,
                   stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                   stderr=subprocess.DEVNULL,
                   creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if sys.platform != "win32" or not getattr(sys, "frozen", False):
        return subprocess.Popen(cmd, **options)
    # PyInstaller sets a process-wide DLL directory, inherited by its children.
    # Reset it while starting the separately bundled native Windows runtime.
    import ctypes
    from ctypes import wintypes
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    setter = kernel.SetDllDirectoryW
    setter.argtypes = [wintypes.LPCWSTR]
    setter.restype = wintypes.BOOL
    root = Path(sys._MEIPASS).resolve()
    clean_paths = []
    for entry in env.get("PATH", "").split(os.pathsep):
        if entry and not Path(entry).resolve().is_relative_to(root):
            clean_paths.append(entry)
    options["env"] = dict(env, PATH=os.pathsep.join(clean_paths))
    if not setter(None):
        raise OSError("Cannot reset native Windows DLL search path.")
    try:
        return subprocess.Popen(cmd, **options)
    finally:
        setter(str(root))


def request_embedded(assets, messages, schema):
    """启动专用本地引擎，完成一次请求并关闭；不依赖外部 Ollama。"""
    # 清除可能覆盖本机绑定、模型位置等参数的 llama.cpp 环境变量。
    env = {key: value for key, value in os.environ.items()
           if not key.startswith(("LLAMA_", "GGML_", "DYLD_"))}
    for cpu in ((True,) if assets.cpu_only else (False, True)):
        port, token = _private_port(), secrets.token_hex(32)
        try:
            process = _launch(_command(assets, port, token, cpu), assets, env)
        except OSError as error:
            raise StartupError("Cannot start the bundled AI executable.") from error
        try:
            try:
                _wait_ready(process, port, token)
            except StartupError:
                if cpu:
                    raise StartupError("Bundled AI could not start on GPU or CPU. Check available memory and package integrity.")
                continue
            # 仅在启动失败时退回 CPU；不在推理错误或样本验证失败后盲目重试。
            return _chat(port, token, messages, schema)
        finally:
            _stop(process)
    raise StartupError("Bundled AI engine could not start.")
