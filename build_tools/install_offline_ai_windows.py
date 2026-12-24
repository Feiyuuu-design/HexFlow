"""Build-time only: add the pinned Windows x64 CPU runtime and Qwen weights.

Run on a native Windows build machine. The resulting portable application is
bundles the model and requires the system-installed Microsoft VC++ runtime.
Basic functions work even without starting the model.
"""
import argparse
import hashlib
import json
from pathlib import Path, PurePosixPath
import platform
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.request
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from hexflow.local_ai import MODEL_BYTES, MODEL_SHA256
from build_tools.install_offline_ai_macos import LICENSE_SHA256

RUNTIME_TAG = "b13665"
RELEASE_API = f"https://api.github.com/repos/ggml-org/llama.cpp/releases/tags/{RUNTIME_TAG}"
REGISTRY = "https://registry.ollama.ai/v2/library/qwen2.5/blobs/sha256:"
MAX_RUNTIME_BYTES = 500 * 1024 * 1024


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def verify(path, expected_sha, size=None):
    if size is not None and path.stat().st_size != size:
        raise ValueError(f"Unexpected file size: {path.name}")
    if digest(path) != expected_sha:
        raise ValueError(f"SHA-256 mismatch: {path.name}")


def download(url, path):
    # The model is several GB. Stream to disk rather than allocating RAM.
    if not url.startswith("https://"):
        raise ValueError("Only HTTPS downloads are accepted")
    subprocess.run(["curl.exe", "--fail", "--location", "--retry", "3",
                    "--connect-timeout", "30", "--max-time", "1800",
                    "--output", str(path), url], check=True)


def select_runtime(release):
    if release.get("tag_name") != RUNTIME_TAG or release.get("draft"):
        raise ValueError("Unexpected llama.cpp release")
    matches = [a for a in release["assets"]
               if a["name"] == f"llama-{RUNTIME_TAG}-bin-win-cpu-x64.zip"]
    if len(matches) != 1:
        raise ValueError("Expected exactly one official Windows CPU x64 ZIP")
    asset = matches[0]
    sha = asset.get("digest") or ""
    expected_url = f"https://github.com/ggml-org/llama.cpp/releases/download/{RUNTIME_TAG}/{asset['name']}"
    if (not re.fullmatch(r"sha256:[0-9a-f]{64}", sha)
            or asset["browser_download_url"] != expected_url
            or not 0 < asset["size"] <= MAX_RUNTIME_BYTES):
        raise ValueError("Official release asset has unexpected metadata")
    return asset, sha.split(":")[1]


def runtime_release():
    request = urllib.request.Request(RELEASE_API, headers={
        "Accept": "application/vnd.github+json", "User-Agent": "HexFlow-build"})
    with urllib.request.urlopen(request, timeout=30) as response:
        return select_runtime(json.load(response))


def extract_runtime(archive, target):
    """Reject traversal, links, duplicate names, and excessive archive size."""
    with zipfile.ZipFile(archive) as bundle:
        seen = set()
        size = 0
        for member in bundle.infolist():
            name = member.filename.replace("\\", "/")
            parts = PurePosixPath(name).parts
            if (not parts or name.startswith("/") or ":" in name or ".." in parts
                    or (member.external_attr >> 16) & 0o170000 == 0o120000):
                raise ValueError("Unsafe runtime ZIP member")
            key = "/".join(parts).casefold()
            if key in seen:
                raise ValueError("Duplicate runtime ZIP member")
            seen.add(key)
            size += member.file_size
            if size > MAX_RUNTIME_BYTES:
                raise ValueError("Runtime ZIP is too large")
            destination = target.joinpath(*parts)
            if member.is_dir():
                destination.mkdir(parents=True, exist_ok=True)
            else:
                destination.parent.mkdir(parents=True, exist_ok=True)
                with bundle.open(member) as source, destination.open("xb") as output:
                    shutil.copyfileobj(source, output)
    servers = list(target.rglob("llama-server.exe"))
    if len(servers) != 1:
        raise ValueError("Expected one llama-server.exe in the official CPU archive")
    return servers[0].parent


def install(app):
    if sys.platform != "win32" or platform.machine().lower() not in ("amd64", "x86_64"):
        raise RuntimeError("Build the offline Windows candidate on native Windows x64.")
    app = app.resolve()
    target = app / "ai_runtime"
    if not (app / "HexFlow.exe").is_file() or target.exists():
        raise RuntimeError("Choose a fresh portable Windows build without AI assets.")
    with tempfile.TemporaryDirectory(prefix="hexflow-offline-", dir=app.parent) as temporary:
        temp = Path(temporary)
        archive = temp / "runtime.zip"
        asset, runtime_sha = runtime_release()
        download(asset["browser_download_url"], archive)
        verify(archive, runtime_sha, asset["size"])
        extracted = temp / "extracted"
        extracted.mkdir()
        runner = extract_runtime(archive, extracted)
        staged = temp / "ai_runtime"
        shutil.copytree(runner, staged)
        # Preserve notices outside the runtime directory, if any.
        notices = staged / "licenses"
        notices.mkdir(exist_ok=True)
        for original in extracted.rglob("*"):
            if original.is_file() and any(word in original.name.lower()
                                          for word in ("license", "notice", "copying", "copyright")):
                relative = original.relative_to(extracted)
                copy = notices / "upstream" / relative
                copy.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(original, copy)
        # Upstream tagged license, in addition to notices in the ZIP.
        download(f"https://raw.githubusercontent.com/ggml-org/llama.cpp/{RUNTIME_TAG}/LICENSE",
                 notices / "LLAMA_CPP_LICENSE.txt")
        download(REGISTRY + LICENSE_SHA256, notices / "QWEN_APACHE_2.0.txt")
        verify(notices / "QWEN_APACHE_2.0.txt", LICENSE_SHA256)
        model = staged / "model.gguf"
        download(REGISTRY + MODEL_SHA256, model)
        verify(model, MODEL_SHA256, MODEL_BYTES)
        with model.open("rb") as stream:
            if stream.read(4) != b"GGUF":
                raise ValueError("Unexpected model format")
        version = subprocess.check_output([str(staged / "llama-server.exe"), "--version"],
                                          stderr=subprocess.STDOUT, text=True, timeout=30)
        (notices / "THIRD_PARTY.txt").write_text(
            "Model: Qwen/Qwen2.5-7B-Instruct Q4_K_M GGUF (Ollama distribution).\n"
            "License: Apache-2.0, included. Model not modified.\n"
            "Runtime: official upstream llama.cpp Windows CPU x64 release " + RUNTIME_TAG + ".\n"
            "Source: https://github.com/ggml-org/llama.cpp\n"
            "Distribution: https://ollama.com/library/qwen2.5:7b\n",
            encoding="utf-8")
        (staged / "manifest.json").write_text(json.dumps({
            "platform": "Windows-x64-CPU", "runtime_tag": RUNTIME_TAG,
            "runtime_asset": asset["name"], "runtime_zip_sha256": runtime_sha,
            "runtime_version": version.strip(), "model": "qwen2.5:7b",
            "model_sha256": MODEL_SHA256, "model_bytes": MODEL_BYTES,
        }, indent=2) + "\n", encoding="utf-8")
        staged.rename(target)
    from build_tools.windows_system_runtime import prepare
    prepare(app)
    print(f"Prepared verified offline Windows assets: {target}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("app", type=Path)
    install(parser.parse_args().app)
