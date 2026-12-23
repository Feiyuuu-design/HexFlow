"""Split a verified release ZIP into sub-2-GiB GitHub Release assets.

The manifest records the complete file and individual part hashes. No network
access or publishing is performed here.
"""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import zipfile

PART_SIZE = 1_700_000_000
BUFFER = 4 * 1024 * 1024


def split(archive, out, part_size=PART_SIZE):
    archive, out = Path(archive), Path(out)
    if not 0 < part_size < 2 * 1024**3:
        raise ValueError("Parts must be smaller than 2 GiB")
    if not archive.is_file() or archive.stat().st_size == 0:
        raise ValueError("Archive is missing or empty")
    out.mkdir(parents=True, exist_ok=False)
    whole = hashlib.sha256()
    parts = []
    try:
        with archive.open("rb") as src:
            remaining = archive.stat().st_size
            while remaining:
                name = f"{archive.name}.part{len(parts)+1:02d}"
                part_sha = hashlib.sha256()
                length = min(part_size, remaining)
                with (out / name).open("xb") as dst:
                    left = length
                    while left:
                        block = src.read(min(BUFFER, left))
                        if not block:
                            raise ValueError("Archive ended unexpectedly")
                        whole.update(block)
                        part_sha.update(block)
                        dst.write(block)
                        left -= len(block)
                parts.append({"name": name, "size": length,
                              "sha256": part_sha.hexdigest()})
                remaining -= length
            if src.read(1):
                raise ValueError("Archive grew during splitting")
        manifest = {"name": archive.name, "size": archive.stat().st_size,
                    "sha256": whole.hexdigest(), "parts": parts}
        (out / (archive.name + ".manifest.json")).write_text(
            json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
        return manifest
    except Exception:
        shutil.rmtree(out)
        raise


def package_windows(app, archive):
    app, archive = Path(app), Path(archive)
    if not (app / "HexFlow.exe").is_file():
        raise ValueError("Missing Windows application")
    # PowerShell Compress-Archive has limitations for files over 2 GB.
    # ZIP64 supports the full GGUF as a single file within the archive.
    with zipfile.ZipFile(archive, "x", compression=zipfile.ZIP_STORED,
                         allowZip64=True) as bundle:
        for item in sorted(app.rglob("*")):
            if item.is_file():
                bundle.write(item, arcname="HexFlow/" + item.relative_to(app).as_posix())
    with zipfile.ZipFile(archive) as bundle:
        bad = bundle.testzip()
        if bad:
            raise ValueError(f"ZIP integrity check failed: {bad}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--windows-app", type=Path)
    args = parser.parse_args()
    if args.windows_app:
        package_windows(args.windows_app, args.archive)
    manifest = split(args.archive, args.output)
    print(f"Ready: {len(manifest['parts'])} verified-size parts; SHA-256 {manifest['sha256']}")
