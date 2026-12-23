"""Reproducible, local macOS preview build; run from an isolated Python environment."""
import os
import platform
from pathlib import Path
import subprocess
import struct
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def build_icon():
    # 从同一只 Yuuu 绘制不同分辨率，生成系统原生 ICNS 图标。
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication
    from hexflow.brand import brand_pixmap
    app = QApplication.instance() or QApplication([])
    iconset = ROOT / "build" / "HexFlow.iconset"
    iconset.mkdir(parents=True, exist_ok=True)
    for size in (16, 32, 128, 256, 512):
        for scale, suffix in ((1, ""), (2, "@2x")):
            target = iconset / f"icon_{size}x{size}{suffix}.png"
            if not brand_pixmap(size * scale).save(str(target)):
                raise RuntimeError(f"Failed to render icon: {target}")
    # ICNS 使用 PNG 图像块。直接写标准容器，避免某些系统的 iconutil 转换失败。
    types = {
        "icp4": (16, ""), "icp5": (32, ""), "icp6": (32, "@2x"),
        "ic07": (128, ""), "ic08": (256, ""), "ic09": (512, ""),
        "ic10": (512, "@2x"), "ic11": (16, "@2x"), "ic12": (32, "@2x"),
        "ic13": (128, "@2x"), "ic14": (256, "@2x"),
    }
    chunks = []
    for kind, (size, suffix) in types.items():
        data = (iconset / f"icon_{size}x{size}{suffix}.png").read_bytes()
        chunks.append(kind.encode("ascii") + struct.pack(">I", len(data) + 8) + data)
    payload = b"".join(chunks)
    (ROOT / "build" / "HexFlow.icns").write_bytes(
        b"icns" + struct.pack(">I", len(payload) + 8) + payload
    )


def main():
    if sys.platform != "darwin":
        raise SystemExit("Build macOS applications on macOS.")
    if platform.machine() not in {"arm64", "x86_64"}:
        raise SystemExit("Unsupported Mac architecture")
    build_icon()
    # 构建工具只在独立环境安装；构建产物不进入 Git。
    # PyInstaller 默认进行临时 ad-hoc 签名，不是 Apple Developer ID 公证。
    # 缓存放进项目构建目录，不需要写入用户系统的 Library 目录。
    env = dict(os.environ, PYINSTALLER_CONFIG_DIR=str(ROOT / "build" / "pyinstaller-cache"))
    subprocess.run([
        sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean",
        "--distpath", str(ROOT / "dist"),
        "--workpath", str(ROOT / "build" / "pyinstaller"),
        str(ROOT / "build_tools" / "HexFlow.spec"),
    ], cwd=ROOT, env=env, check=True)
    output = ROOT / "dist" / "HexFlow.app"
    print(f"Built {output} ({platform.machine()})")


if __name__ == "__main__":
    main()
