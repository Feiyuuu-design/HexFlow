"""Reproduce the source notice collection from the hash-verified upstream archives.

Explicitly over-inclusive; the selected source modules contain components not
necessarily bundled in HexFlow. This is not a corresponding-source certification.
Usage: python build_tools/collect_upstream_notices.py SOURCE_ARCHIVE_DIRECTORY
"""
import hashlib
import json
import pathlib
import posixpath
import re
import sys
import tarfile
import zipfile

ARCHIVES = {
    "qt-everywhere-src-6.12.1.tar.xz": ("Qt", "cedb7a6dd4aec5d1c9d03df46028a523c9a274869528a6f3041667f47d14966f"),
    "pyside-setup-everywhere-src-6.12.1.tar.xz": ("PySide6", "0aa1cc6fccad1a3d326c01a793597d2c7cc9c81a9da2c2dd37e5d0bab04f2300"),
    "pyserial-3.5.tar.gz": ("pyserial", "3c77e014170dfffbd816e6ffc205e9842efb10be9f58ec16d3e8675b4925cddb"),
}
MODULES = {"qtbase", "qtdeclarative", "qtsvg", "qtimageformats", "qtshadertools"}


def safe_path(name):
    parts = pathlib.PurePosixPath(name).parts
    return len(parts) > 1 and not name.startswith("/") and ".." not in parts and "\\" not in name and ":" not in name


def relative(name):
    return "/".join(name.split("/")[1:])


def is_notice(name):
    parts = pathlib.PurePosixPath(name).parts
    leaf = parts[-1].lower()
    if any(x in parts for x in ("examples", "tests", "test", "doc")):
        return False
    return (leaf == "qt_attribution.json" or ("LICENSES" in parts and leaf.endswith(".txt")) or
            (bool(re.match(r"^(license|licence|copying|notice|copyright)([-_.].*|$)", leaf)) and
             not leaf.endswith((".py", ".cpp", ".h", ".png", ".svg", ".qml", ".jpg", ".pro", ".rst", ".cmake"))))


def sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for block in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def collect(path, key):
    items, refs = {}, set()
    with tarfile.open(path, "r|*") as archive:
        for member in archive:
            name = member.name
            if not member.isfile() or not safe_path(name) or member.size > 2_000_000:
                continue
            if key == "Qt" and relative(name).split("/")[0] not in MODULES | {"LICENSES"}:
                continue
            if not is_notice(name):
                continue
            data = archive.extractfile(member).read()
            items[name] = data
            if not name.endswith("qt_attribution.json"):
                continue
            try:
                obj = json.loads(data)
            except (ValueError, UnicodeError):
                continue
            for row in obj if isinstance(obj, list) else [obj]:
                if not isinstance(row, dict):
                    continue
                for field in ("LicenseFile", "LicenseFiles"):
                    values = row.get(field) or []
                    if isinstance(values, str):
                        values = [values]
                    for value in values:
                        if isinstance(value, str) and value:
                            ref = posixpath.normpath(posixpath.join(posixpath.dirname(name), value))
                            if safe_path(ref) and ref.split("/")[0] == name.split("/")[0]:
                                refs.add(ref)
    missing = refs - set(items)
    if missing:
        with tarfile.open(path, "r|*") as archive:
            for member in archive:
                if member.name in missing and member.isfile() and member.size <= 2_000_000:
                    items[member.name] = archive.extractfile(member).read()
    return items, sorted(refs - set(items))


def main(source):
    selected, report = {}, {}
    for filename, (key, expected) in ARCHIVES.items():
        path = source / filename
        if sha256(path) != expected:
            raise ValueError(f"Upstream hash mismatch: {filename}")
        items, missing = collect(path, key)
        for name, data in items.items():
            selected[f"{key}/{relative(name)}"] = data
        report[key] = {"archive": filename, "sha256": expected, "notice_and_attribution_files": len(items),
                       "referenced_notice_paths_not_found": missing}
        print(key, len(items), "unresolved reference paths", len(missing), flush=True)
    out = pathlib.Path(__file__).resolve().parent / "upstream-notices-6.12.1.zip"
    selected["SOURCE-NOTICE-INVENTORY.json"] = (json.dumps(report, indent=2) + "\n").encode()
    selected["README.txt"] = ("Source notices from hash-verified official Qt 6.12.1, PySide6 6.12.1 and pySerial 3.5 archives. "
                              "Intentionally over-inclusive; notices for some source components may not be used in the compiled app. "
                              "See actual build inventory and remaining review. This is not itself complete corresponding source or a compliance certification.\n").encode()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        for name, data in sorted(selected.items()):
            info = zipfile.ZipInfo(name, (2026, 12, 24, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            archive.writestr(info, data)
    print(out, out.stat().st_size, flush=True)


if __name__ == "__main__":
    main(pathlib.Path(sys.argv[1]))
