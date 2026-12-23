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
    excludes=["PyQt5", "PyQt6", "PySide2", "tkinter", "IPython", "matplotlib", "pytest"],
    noarchive=False,
)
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
