"""Regression checks for the frozen application and local-build workflow."""
import os
from pathlib import Path
import sys

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")
pytest.importorskip("pyqtgraph")
from PySide6.QtWidgets import QApplication
from hexflow.desktop_smoke import verify_desktop
from hexflow.gui import DEFAULT_PROTOCOL, HexFlowWindow
from hexflow.protocol_editor import ProtocolEditor


def test_release_smoke():
    # 运行与独立应用 --self-test 完全相同的验证流程。
    app = QApplication.instance() or QApplication([])
    window = HexFlowWindow()
    try:
        verify_desktop(window, DEFAULT_PROTOCOL)
    finally:
        window.close()


def test_frozen_bundle_template_save_protection(tmp_path, monkeypatch):
    # 模拟已打包应用：不可覆盖应用包里的示例 JSON，但允许保存用户副本。
    app = QApplication.instance() or QApplication([])
    editor = ProtocolEditor(DEFAULT_PROTOCOL)
    contents = tmp_path / "HexFlow.app" / "Contents"
    internal = contents / "Resources" / "protocols" / "example.json"
    internal.parent.mkdir(parents=True)
    internal.write_text("original", encoding="utf-8")
    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(contents / "MacOS" / "HexFlow"))
    try:
        with pytest.raises(ValueError, match="outside the HexFlow"):
            editor.save_to(internal)
        assert internal.read_text(encoding="utf-8") == "original"
        external = tmp_path / "user-protocol.json"
        editor.save_to(external)
        assert external.is_file()
    finally:
        editor.close()

def test_frozen_windows_template_save_protection(tmp_path, monkeypatch):
    app = QApplication.instance() or QApplication([])
    editor = ProtocolEditor(DEFAULT_PROTOCOL)
    distribution = tmp_path / "HexFlow"
    internal = distribution / "_internal" / "protocols" / "example.json"
    internal.parent.mkdir(parents=True)
    internal.write_text("original", encoding="utf-8")
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(distribution / "HexFlow.exe"))
    try:
        with pytest.raises(ValueError, match="outside the HexFlow"):
            editor.save_to(internal)
        assert internal.read_text(encoding="utf-8") == "original"
        # 相邻用户文件夹在 Windows 上仍可写入。
        outside = tmp_path / "my-protocol.json"
        editor.save_to(outside)
        assert outside.is_file()
    finally:
        editor.close()
