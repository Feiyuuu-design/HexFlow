import hashlib
import json
import zipfile
import pytest
from build_tools import install_offline_ai_windows as win
from build_tools.split_release_archive import package_windows, split


def metadata():
    name = f"llama-{win.RUNTIME_TAG}-bin-win-cpu-x64.zip"
    return {"tag_name": win.RUNTIME_TAG, "draft": False, "prerelease": True,
            "assets": [{"name": name, "digest": "sha256:" + "a"*64,
                        "size": 123, "browser_download_url":
                        f"https://github.com/ggml-org/llama.cpp/releases/download/{win.RUNTIME_TAG}/{name}"}]}


def test_release_metadata_pinned():
    asset, sha = win.select_runtime(metadata())
    assert asset["size"] == 123 and sha == "a" * 64


@pytest.mark.parametrize("key,value", [
    ("digest", None), ("browser_download_url", "https://example.org/engine.zip"),
    ("size", 0), ("name", "llama-bin-win-vulkan-x64.zip")])
def test_invalid_runtime_metadata(key, value):
    release = metadata()
    release["assets"][0][key] = value
    with pytest.raises(ValueError):
        win.select_runtime(release)


def test_extract_runtime(tmp_path):
    archive = tmp_path / "runtime.zip"
    with zipfile.ZipFile(archive, "w") as z:
        z.writestr("runtime/llama-server.exe", b"mock")
        z.writestr("runtime/ggml.dll", b"mock")
    runner = win.extract_runtime(archive, tmp_path / "extract")
    assert runner.name == "runtime" and (runner / "ggml.dll").is_file()


@pytest.mark.parametrize("member", ["../escape", "C:/evil", "/absolute", "folder/../../escape"])
def test_reject_archive_traversal(tmp_path, member):
    archive = tmp_path / "runtime.zip"
    with zipfile.ZipFile(archive, "w") as z:
        z.writestr(member, b"bad")
    with pytest.raises(ValueError, match="Unsafe"):
        win.extract_runtime(archive, tmp_path / "extract")


def test_hash_validation(tmp_path):
    file = tmp_path / "mock.gguf"
    file.write_bytes(b"GGUF")
    win.verify(file, hashlib.sha256(b"GGUF").hexdigest(), 4)
    with pytest.raises(ValueError, match="SHA-256"):
        win.verify(file, "a"*64)
    with pytest.raises(ValueError, match="size"):
        win.verify(file, "a"*64, 3)


def test_zip64_split_manifest_roundtrip(tmp_path):
    app = tmp_path / "HexFlow"
    app.mkdir()
    (app / "HexFlow.exe").write_bytes(b"test exe")
    (app / "ai_runtime").mkdir()
    (app / "ai_runtime" / "model.gguf").write_bytes(b"GGUF" * 100)
    archive = tmp_path / "full.zip"
    package_windows(app, archive)
    out = tmp_path / "parts"
    manifest = split(archive, out, part_size=128)
    assert len(manifest["parts"]) > 1
    assert manifest == json.loads((out / "full.zip.manifest.json").read_text())
    joined = b""
    for part in manifest["parts"]:
        data = (out / part["name"]).read_bytes()
        assert len(data) == part["size"] <= 128
        assert hashlib.sha256(data).hexdigest() == part["sha256"]
        joined += data
    assert joined == archive.read_bytes()
    assert hashlib.sha256(joined).hexdigest() == manifest["sha256"]
    with zipfile.ZipFile(archive) as z:
        assert z.read("HexFlow/ai_runtime/model.gguf") == b"GGUF" * 100
