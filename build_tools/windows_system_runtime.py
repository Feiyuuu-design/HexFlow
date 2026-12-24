"""Prepare a Windows package using Microsoft's system-installed VC++ runtime.

No Microsoft runtime DLL is delivered in the resulting app. NumPy wheels may
use a private hashed name for MSVCP140.DLL; rewrite only the validated import
name in the affected unsigned, third-party PE images to the system DLL name.
Never modify a Microsoft DLL. Record the changed binary hashes for provenance.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
import struct

RUNTIME_NAME = re.compile(
    r"^(?:(?:api|ext)-ms-win-.*|ucrtbase(?:d)?|msvcp\d+.*|"
    r"vcruntime\d+.*|concrt\d+.*|vcomp\d+.*|msvcr\d+.*|"
    r"vcamp\d+.*|vccorlib\d+.*|vcruntime\d+_threads.*|"
    r"mfc\d+.*|mfcm\d+.*|atl\d+.*)\.dll$", re.I)
ALIAS_NAME = re.compile(r"^(msvcp\d+)-[0-9a-f]{32}\.dll$", re.I)
NATIVE_EXTENSIONS = {".exe", ".dll", ".pyd"}
REPORT = "WINDOWS-SYSTEM-RUNTIME.json"
DOWNLOAD = "https://learn.microsoft.com/cpp/windows/latest-supported-vc-redist"


def digest(data):
    return hashlib.sha256(data).hexdigest()


def is_runtime(path):
    return bool(RUNTIME_NAME.fullmatch(Path(path).name))


def assert_no_runtime(app):
    for path in Path(app).rglob("*"):
        if path.is_file() and is_runtime(path):
            raise ValueError(f"Unexpected bundled Microsoft runtime: {path.relative_to(app)}")


def import_name_offsets(data):
    """Return Windows PE import name locations, and refuse bound/signed images.

    This operates on a narrow, unsigned x64 PE32+ format. If an unforeseen
    library uses a different format or has bound imports, fail the build
    rather than trying to modify it.
    """
    def u16(n): return struct.unpack_from("<H", data, n)[0]
    def u32(n): return struct.unpack_from("<I", data, n)[0]
    if data[:2] != b"MZ":
        raise ValueError("Missing DOS signature")
    pe = u32(0x3C)
    if data[pe:pe + 4] != b"PE\0\0" or u16(pe + 4) != 0x8664:
        raise ValueError("Expected x64 PE image")
    count, opt_size = u16(pe + 6), u16(pe + 20)
    opt = pe + 24
    if u16(opt) != 0x20B or opt_size < 240 or u32(opt + 108) < 16:
        raise ValueError("Expected PE32+ data directories")
    dirs = opt + 112
    dir_pair = lambda idx: (u32(dirs + 8*idx), u32(dirs + 8*idx + 4))
    if any(dir_pair(4)) or any(dir_pair(11)):
        raise ValueError("Cannot modify signed or bound-import image")
    sections = []
    for i in range(count):
        s = opt + opt_size + 40*i
        va, raw_size, raw_offset = u32(s + 12), u32(s + 16), u32(s + 20)
        sections.append((va, raw_size, raw_offset))

    def rva_offset(rva, size=1):
        for va, length, offset in sections:
            if va <= rva and rva + size <= va + length:
                result = offset + rva - va
                if result + size <= len(data):
                    return result
        raise ValueError(f"Unmapped PE RVA 0x{rva:x}")

    def c_string(rva):
        start = rva_offset(rva)
        end = data.find(b"\0", start, min(start + 512, len(data)))
        if end < 0:
            raise ValueError("Unterminated PE import name")
        rva_offset(rva, end - start + 1)
        return start, data[start:end]

    names = []
    for index, size, name_index in ((1, 20, 3), (13, 32, 1)):
        base, length = dir_pair(index)
        if not base and not length:
            continue
        if not base or length < size:
            raise ValueError("Invalid import-directory size")
        ended = False
        for i in range(length // size):
            at = rva_offset(base + i*size, size)
            entry = struct.unpack_from("<" + "I"*(size//4), data, at)
            if not any(entry):
                ended = True
                break
            if index == 1 and entry[1]:
                raise ValueError("Unexpected bound-import timestamp")
            if index == 13 and (entry[0] != 1 or entry[7]):
                raise ValueError("Unsupported delay-load descriptor")
            names.append(c_string(entry[name_index]))
        if not ended:
            raise ValueError("Unterminated PE import directory")
    return names


def rewrite_imports(data, aliases):
    """Change only exact import-table strings; reject any unexplained aliases."""
    aliases = {old.lower().encode("ascii"): new.lower().encode("ascii")
               for old, new in aliases.items()}
    present = {old: new for old, new in aliases.items() if old in data.lower()}
    if not present:
        return data, []
    names = import_name_offsets(data)
    result = bytearray(data)
    changes = []
    for start, old in names:
        new = present.get(old.lower())
        if new is None:
            continue
        if len(new) >= len(old):
            raise ValueError("New import name must be shorter")
        result[start:start+len(old)+1] = new + b"\0"*(len(old)+1-len(new))
        changes.append({"offset": start, "from": old.decode(), "to": new.decode()})
    if not changes or any(old in result.lower() for old in present):
        raise ValueError("Unexpected reference to private MSVC runtime name")
    verified = import_name_offsets(bytes(result))
    if {at: name for at,name in verified} != {
        at: present.get(name.lower(), name) for at,name in names
    }:
        raise ValueError("Import-table verification failed")
    return bytes(result), changes


def prepare(app):
    app = Path(app)
    if not (app / "HexFlow.exe").is_file():
        raise ValueError("Choose a freshly built Windows application folder")
    report_path = app / REPORT
    report = json.loads(report_path.read_text(encoding="utf-8")) if report_path.exists() else {
        "runtime_download": DOWNLOAD,
        "scope": "Windows 10/11 x64 with current Microsoft VC++ v14 runtime",
        "removed": [], "modified": [],
    }
    runtime_files = [p for p in app.rglob("*") if p.is_file() and is_runtime(p)]
    aliases = {}
    for path in runtime_files:
        match = ALIAS_NAME.fullmatch(path.name)
        if match:
            aliases[path.name] = match.group(1) + ".dll"
    # Preflight all modifications in memory before touching any files.
    changed = []
    if aliases:
        for path in app.rglob("*"):
            if not path.is_file() or path.suffix.lower() not in NATIVE_EXTENSIONS or is_runtime(path):
                continue
            data = path.read_bytes()
            result, changes = rewrite_imports(data, aliases)
            if changes:
                if "_internal/numpy/" not in path.relative_to(app).as_posix().lower():
                    raise ValueError(f"Unreviewed library requires aliased MSVC import: {path}")
                changed.append((path, result, {
                    "path": path.relative_to(app).as_posix(),
                    "original_sha256": digest(data), "modified_sha256": digest(result),
                    "changes": changes, "component": "NumPy (BSD-licensed)",
                }))
        for name in aliases:
            if not any(any(c["from"].lower() == name.lower() for c in entry["changes"])
                       for _,_,entry in changed):
                raise ValueError(f"Unused or unrecognized private runtime alias: {name}")
    for path, result, entry in changed:
        path.write_bytes(result)
        report["modified"].append(entry)
    for path in runtime_files:
        report["removed"].append({
            "path": path.relative_to(app).as_posix(),
            "sha256": digest(path.read_bytes()),
        })
        path.unlink()
    assert_no_runtime(app)
    report_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    # Correct the pre-collection inventory to reflect actual package contents.
    inventory_path = app / "_internal/third-party/BUILD-INVENTORY.json"
    if inventory_path.is_file():
        inventory = json.loads(inventory_path.read_text(encoding="utf-8"))
        inventory["bundled_binary_destinations"] = [
            name for name in inventory["bundled_binary_destinations"]
            if not is_runtime(name)
        ]
        inventory["windows_system_runtime"] = report
        inventory_path.write_text(json.dumps(inventory, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    (app / "WINDOWS-FIRST-START.txt").write_text(
        "HexFlow - Windows 10/11 x64\n"
        "Install the latest Microsoft Visual C++ x64 runtime directly from Microsoft "
        "if not already installed:\n" + DOWNLOAD + "\n"
        "Then double-click HexFlow.exe. No Python, Visual Studio or Ollama installation "
        "is needed for the complete AI edition.\n"
        "If the app does not launch, install or repair the runtime and try again.\n"
        "Microsoft runtime is not included in this package. The linked-code and third-party "
        "license notices still apply. See WINDOWS-SYSTEM-RUNTIME.json for the NumPy import "
        "adaptation and original/modified binary hashes.\n\n"
        "首次启动：如尚未安装微软 VC++ x64 运行库，请通过上述微软官网下载安装。\n"
        "完整 AI 版不需要另外安装 Python、Visual Studio 或 Ollama。\n",
        encoding="utf-8-sig")
    # A first-run shortcut offers the official Microsoft download only if a
    # required system DLL is missing. Never installs software without consent.
    (app / "Start HexFlow.cmd").write_bytes((
        "@echo off\r\n"
        "setlocal\r\n"
        'for %%D in (msvcp140.dll msvcp140_1.dll msvcp140_2.dll vcruntime140.dll vcruntime140_1.dll ucrtbase.dll) do (\r\n'
        '  if not exist "%SystemRoot%\\System32\\%%D" goto missing\r\n'
        ")\r\n"
        'start "" "%~dp0HexFlow.exe"\r\n'
        "exit /b 0\r\n"
        ":missing\r\n"
        "echo Microsoft VC++ x64 runtime is required.\r\n"
        "echo Install it from the official Microsoft website, then try again.\r\n"
        f"echo {DOWNLOAD}\r\n"
        'choice /C YN /M "Open the Microsoft download page now"\r\n'
        'if errorlevel 2 exit /b 1\r\n'
        f'start "" "{DOWNLOAD}"\r\n'
        "exit /b 1\r\n"
        ).encode("ascii"))
    print(f"System-runtime package: {len(report['removed'])} DLLs excluded; "
          f"{len(report['modified'])} NumPy binaries adapted")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("app", type=Path)
    args = parser.parse_args()
    prepare(args.app)
