import json
import struct

import pytest
from build_tools.windows_system_runtime import (
    assert_no_runtime, import_name_offsets, is_runtime, prepare, rewrite_imports,
)

ALIAS = "msvcp140-a4c2229bdc2a2a630acdc095b4d86008.dll"


def pe_fixture(signed=False, unrecognized=False):
    data = bytearray(0x800)
    data[:2] = b"MZ"
    struct.pack_into("<I", data, 0x3C, 0x80)
    data[0x80:0x84] = b"PE\0\0"
    struct.pack_into("<HH", data, 0x84, 0x8664, 1)
    struct.pack_into("<H", data, 0x94, 240)
    opt = 0x98
    struct.pack_into("<H", data, opt, 0x20B)
    struct.pack_into("<I", data, opt + 108, 16)
    struct.pack_into("<II", data, opt + 112 + 8, 0x1000, 40)
    if signed:
        struct.pack_into("<II", data, opt + 112 + 8*4, 0x700, 16)
    section = opt + 240
    struct.pack_into("<IIII", data, section + 8, 0x600, 0x1000, 0x600, 0x200)
    struct.pack_into("<IIIII", data, 0x200, 0x1050, 0, 0, 0x1100, 0x1060)
    data[0x300:0x300 + len(ALIAS)] = ALIAS.encode()
    if unrecognized:
        data[0x400:0x400 + len(ALIAS)] = ALIAS.encode()
    return bytes(data)


@pytest.mark.parametrize("name", ["ucrtbase.dll", "VCRUNTIME140_1.dll", ALIAS, "api-ms-win-crt-private-l1-1-0.dll", "MSVCP140_2.dll"])
def test_runtime_matching(name):
    assert is_runtime(name)


@pytest.mark.parametrize("name", ["numpy.dll", "Qt6Core.dll", "libcrypto-3.dll", "LICENSE.txt"])
def test_keep_other_libraries(name):
    assert not is_runtime(name)


def test_exact_pe_import_adaptation():
    original = pe_fixture()
    assert import_name_offsets(original) == [(0x300, ALIAS.encode())]
    result, changes = rewrite_imports(original, {ALIAS: "msvcp140.dll"})
    assert len(result) == len(original)
    assert result[:0x300] == original[:0x300]
    assert result[0x300+len(ALIAS):] == original[0x300+len(ALIAS):]
    assert import_name_offsets(result) == [(0x300, b"msvcp140.dll")]
    assert len(changes) == 1


def test_refuse_signed_and_unknown_references():
    for data in (pe_fixture(signed=True), pe_fixture(unrecognized=True)):
        with pytest.raises(ValueError):
            rewrite_imports(data, {ALIAS: "msvcp140.dll"})


def test_prepare_and_idempotency(tmp_path):
    app = tmp_path / "HexFlow"
    folder = app / "_internal/numpy/_core"
    folder.mkdir(parents=True)
    (app / "HexFlow.exe").write_bytes(b"exe")
    (folder / "test.pyd").write_bytes(pe_fixture())
    alias = app / "_internal" / ALIAS
    alias.write_bytes(b"original microsoft dll")
    (app / "_internal" / "ucrtbase.dll").write_bytes(b"runtime")
    report = prepare(app)
    assert len(report["removed"]) == 2
    assert len(report["modified"]) == 1
    assert import_name_offsets((folder / "test.pyd").read_bytes()) == [(0x300, b"msvcp140.dll")]
    assert_no_runtime(app)
    assert prepare(app) == report
    assert (app / "Start HexFlow.cmd").exists()
    assert json.loads((app / "WINDOWS-SYSTEM-RUNTIME.json").read_text()) == report
    alias.write_bytes(b"runtime")
    with pytest.raises(ValueError):
        assert_no_runtime(app)


def test_refuse_unreviewed_patch(tmp_path):
    (tmp_path / "HexFlow.exe").write_bytes(b"exe")
    (tmp_path / ALIAS).write_bytes(b"ms runtime")
    (tmp_path / "unexpected.dll").write_bytes(pe_fixture())
    with pytest.raises(ValueError, match="Unreviewed"):
        prepare(tmp_path)
    assert (tmp_path / ALIAS).is_file()
