# -*- mode: python ; coding: utf-8 -*-
# PyInstaller 配置：将解释器、Qt、NumPy、SciPy、串口库与内置模板一起打包。
from pathlib import Path
import platform
import sys

macos = sys.platform == "darwin"
windows = sys.platform == "win32"

root = Path(SPECPATH).resolve().parent
a = Analysis(
    [str(root / "build_tools" / "launcher.py")],
    pathex=[str(root)],
    binaries=[],
    datas=[(str(root / "protocols"), "protocols")],
    hiddenimports=["serial.urlhandler.protocol_loop"] + (
        ["serial.tools.list_ports_osx"] if macos else ["serial.tools.list_ports_windows"] if windows else []
    ),
    hookspath=[],
    # 不打包 pyqtgraph 可选的其他 Qt 绑定。
    excludes=["PyQt5", "PyQt6", "PySide2", "tkinter", "IPython", "matplotlib", "pytest", "readline", "PySide6.QtPdf", "PySide6.QtPdfWidgets"],
    noarchive=False,
)
# Qt's desktop hook may collect an optional Virtual Keyboard plugin, even
# though HexFlow never uses it. Do not bundle this GPL-only Qt module.
# PDF text is now extracted by pypdf: also remove the unused Qt PDF plugin.
# Match the destination AND source path so framework resources/symlinks and
# platform-specific library/plug-in names are filtered together.
def _keep_entry(entry):
    return not any(token in str(value).casefold() for value in entry[:2]
                   for token in ("virtualkeyboard", "qtpdf", "libqpdf", "qpdf.dll", "pdfium"))

a.binaries = [entry for entry in a.binaries if _keep_entry(entry)]
a.datas = [entry for entry in a.datas if _keep_entry(entry)]
# Avoid silently redistributing GNU readline pulled through optional CLI tooling.
# The graph exclusion lets PyInstaller drop its native dependencies at collection time.
if any("readline" in str(value).casefold() for e in a.binaries for value in e[:2]):
    raise RuntimeError("Unexpected readline binary in desktop bundle")
# Attach the build-specific inventory before the platform bundle is signed.
sys.path.insert(0, str(root / "build_tools"))
from release_inventory import build_inventory
inventory = build_inventory(root, a.pure, a.binaries)
for file in sorted(inventory.rglob("*")):
    if file.is_file():
        a.datas.append(("third-party/" + file.relative_to(inventory).as_posix(), str(file), "DATA"))
pyz = PYZ(a.pure)
exe = EXE(
    pyz, a.scripts, [],
    exclude_binaries=True,
    name="HexFlow",
    debug=False,
    strip=False,
    upx=False,
    console=False,
    target_arch=platform.machine() if macos else None,
    icon=str(root / "build" / "HexFlow.ico") if windows else None,
    codesign_identity=None,
)
coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name="HexFlow")
if macos:
    app = BUNDLE(
        coll,
        name="HexFlow.app",
        icon=str(root / "build" / "HexFlow.icns"),
        bundle_identifier="studio.feiyuuu.hexflow",
        version="0.2.0",
        info_plist={
            "CFBundleDisplayName": "HexFlow",
            "CFBundleShortVersionString": "0.2.0",
            "CFBundleVersion": "0.2.0",
            "NSHumanReadableCopyright": "© Feiyuuu Studio",
            "NSHighResolutionCapable": True,
            "LSApplicationCategoryType": "public.app-category.developer-tools",
        },
    )
