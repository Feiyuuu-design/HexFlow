"""Add the pinned, licensed offline AI assets to a staged Apple Silicon app.

Development/packaging only. The resulting application does not need Ollama.
Run on a build machine with the official Ollama distribution and Qwen 2.5 7B
already downloaded. Never includes the user's conversations or configuration.
"""
import argparse
import hashlib
import json
from pathlib import Path
import platform
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from hexflow.local_ai import MODEL_BYTES, MODEL_SHA256

LICENSE_SHA256 = "832dd9e00a68dd83b3c3fb9f5588dad7dcf337a0db50f7d9483f310cd292e92e"
RUNTIME_VERSION = "22089e2be"


def sha256(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def install(app, resources, models):
    """Copy only the pinned model, ARM64 runner and redistributable notices."""
    if sys.platform != "darwin" or platform.machine() != "arm64":
        raise RuntimeError("This offline packaging recipe requires Apple Silicon macOS.")
    app = app.resolve()
    target = app / "Contents" / "Resources" / "ai_runtime"
    if not (app / "Contents" / "MacOS" / "HexFlow").is_file() or target.exists():
        raise RuntimeError("Choose a freshly staged HexFlow.app without AI assets.")
    source_model = models / "blobs" / ("sha256-" + MODEL_SHA256)
    source_license = models / "blobs" / ("sha256-" + LICENSE_SHA256)
    if source_model.stat().st_size != MODEL_BYTES or sha256(source_license) != LICENSE_SHA256:
        raise RuntimeError("The expected pinned Qwen model or license is missing.")
    if not (resources / "LLAMA_CPP_LICENSE").is_file():
        raise RuntimeError("Runtime license notices are missing.")
    version = subprocess.check_output([str(resources / "llama-server"), "--version"],
                                      stderr=subprocess.STDOUT, text=True)
    if RUNTIME_VERSION not in version:
        raise RuntimeError("Runtime build changed; validate the new build before packaging.")
    target.mkdir()
    notices = target / "licenses"
    notices.mkdir()
    # ARM64 runner is self-contained; strip unused Intel slice.
    executable = target / "llama-server"
    subprocess.run(["lipo", "-thin", "arm64", str(resources / "llama-server"),
                    "-output", str(executable)], check=True)
    executable.chmod(0o755)
    subprocess.run(["codesign", "--force", "--sign", "-", str(executable)], check=True)
    # APFS clone avoids duplicating disk blocks when supported; copy otherwise.
    model = target / "model.gguf"
    try:
        subprocess.run(["cp", "-c", str(source_model), str(model)], check=True,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except subprocess.CalledProcessError:
        shutil.copyfile(source_model, model)
    if sha256(model) != MODEL_SHA256:
        raise RuntimeError("Model SHA-256 verification failed.")
    shutil.copyfile(source_license, notices / "QWEN_APACHE_2.0.txt")
    for path in resources.iterdir():
        if path.is_file() and ("LICENSE" in path.name or "NOTICE" in path.name):
            shutil.copyfile(path, notices / path.name)
    shutil.copyfile(ROOT / "build_tools" / "OLLAMA_LICENSE.txt", notices / "OLLAMA_LICENSE.txt")
    (notices / "THIRD_PARTY.txt").write_text(
        "HexFlow Offline AI Edition\n"
        "Model: Qwen/Qwen2.5-7B-Instruct, Q4_K_M GGUF, as distributed by Ollama.\n"
        "Model upstream: https://huggingface.co/Qwen/Qwen2.5-7B-Instruct\n"
        "Model distribution: https://ollama.com/library/qwen2.5:7b\n"
        "License: Apache-2.0 (included). Model not modified by Feiyuuu Studio.\n"
        "Runtime: llama.cpp build 22089e2be from the official Ollama macOS distribution.\n"
        "Runtime upstream: https://github.com/ggml-org/llama.cpp\n"
        "Distribution source: https://github.com/ollama/ollama\n"
        "The ARM64 slice was retained; no runtime source changes were made.\n"
        "Third-party license and notice files from the runtime distribution are included.\n",
        encoding="utf-8",
    )
    (target / "manifest.json").write_text(json.dumps({
        "model": "qwen2.5:7b", "model_sha256": MODEL_SHA256,
        "model_bytes": MODEL_BYTES, "runtime": version.strip(),
        "platform": "macOS-arm64", "runtime_sha256_before_final_sign": sha256(executable),
    }, indent=2) + "\n", encoding="utf-8")
    print(f"Prepared verified offline AI assets at {target}", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("app", type=Path)
    parser.add_argument("--ollama-resources", type=Path,
                        default=Path("/Applications/Ollama.app/Contents/Resources"))
    parser.add_argument("--ollama-models", type=Path, default=Path.home() / ".ollama" / "models")
    args = parser.parse_args()
    install(args.app, args.ollama_resources, args.ollama_models)
