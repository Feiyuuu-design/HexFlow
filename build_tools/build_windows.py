"""Build a portable Windows x64 desktop distribution on Windows itself."""
import os
import platform
from pathlib import Path
import struct
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

def build_icon():
    # 使用同一 Yuuu 图标，生成 Windows ICO 多分辨率容器。
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QBuffer, QByteArray, QIODevice
    from PySide6.QtWidgets import QApplication
    from hexflow.brand import brand_pixmap
    app = QApplication.instance() or QApplication([])
    images = []
    for size in (16, 32, 48, 64, 128, 256):
        data = QByteArray()
        buffer = QBuffer(data)
        buffer.open(QIODevice.OpenModeFlag.WriteOnly)
        if not brand_pixmap(size).save(buffer, "PNG"):
            raise RuntimeError(f"Failed to render icon at {size}px")
        images.append((size, bytes(data)))
    head = struct.pack("<HHH", 0, 1, len(images))
    offset = 6 + 16 * len(images)
    entries = []
    for size, data in images:
        entries.append(struct.pack("<BBBBHHII", size % 256, size % 256, 0, 0,
                                   1, 32, len(data), offset))
        offset += len(data)
    output = ROOT / "build" / "HexFlow.ico"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_bytes(head + b"".join(entries) + b"".join(data for _, data in images))

def main():
    if sys.platform != "win32":
        raise SystemExit("Run the Windows build on Windows, not macOS.")
    if platform.machine().lower() not in ("amd64", "x86_64"):
        raise SystemExit("This build currently targets Windows x64.")
    build_icon()
    # PyInstaller 采用原生系统依赖；不能在 Mac 上交叉生成 Windows EXE。
    env = dict(os.environ, PYINSTALLER_CONFIG_DIR=str(ROOT / "build" / "pyinstaller-cache"))
    subprocess.run([
        sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean",
        "--distpath", str(ROOT / "dist"),
        "--workpath", str(ROOT / "build" / "pyinstaller"),
        str(ROOT / "build_tools" / "HexFlow.spec"),
    ], cwd=ROOT, env=env, check=True)
    exe = ROOT / "dist" / "HexFlow" / "HexFlow.exe"
    if not exe.is_file():
        raise RuntimeError("Windows executable not produced")
    from build_tools.release_inventory import assert_no_excluded_native_components
    assert_no_excluded_native_components(exe.parent)
    from build_tools.windows_system_runtime import prepare
    prepare(exe.parent)
    print(f"Built {exe}")

if __name__ == "__main__":
    main()
