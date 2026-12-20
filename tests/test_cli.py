"""Exercise the actual command-line interface."""
from pathlib import Path
import subprocess
import sys

# 让测试从项目根目录运行，确保能找到模板与示例文件
ROOT = Path(__file__).resolve().parents[1]
PROTOCOL = ["--protocol", "protocols/example_sensor.json"]
STREAM = [*PROTOCOL, "--stream", "--header", "AA 02", "--frame-length", "10", "--crc16"]
GOOD = "AA 02 E8 03 FF 9C 0B B8 4D 9C"
BAD = "AA 02 E9 03 FF 9C 0B B8 4D 9C"


def run_cli(*args, data=""):
    # 像用户一样启动 CLI，并分别读取输出、诊断和退出码
    return subprocess.run(
        [sys.executable, "-m", "hexflow", *args],
        cwd=ROOT, input=data, capture_output=True, text=True,
    )


def test_demo():
    # 原始五字节演示仍可使用
    result = run_cli()
    assert result.returncode == 0
    assert "Distance: 250 mm" in result.stdout


def test_single_crc():
    # 正常帧按 JSON 配置解码
    result = run_cli(*PROTOCOL, "--crc16", GOOD)
    assert result.returncode == 0
    assert "Temperature: -10.0 °C" in result.stdout


def test_single_bad_crc():
    # 损坏的单帧不能产生读数
    result = run_cli(*PROTOCOL, "--crc16", BAD)
    assert result.returncode == 2
    assert "CRC validation failed" in result.stderr
    assert not result.stdout


def test_noisy_stream():
    # 帧头跨行，第一帧与第三帧有效，第二帧损坏
    data = (ROOT / "examples/noisy_stream.hex").read_text(encoding="ascii")
    result = run_cli(*STREAM, data=data)
    assert result.returncode == 0
    assert result.stdout.count("Distance:") == 2
    assert "Distance: 1000 mm" in result.stdout
    assert "Distance: 1025 mm" in result.stdout
    assert "Accepted: 2 | Rejected: 1 | Discarded bytes: 12 | Pending bytes: 0" in result.stderr


def test_unfinished_stream():
    # 文件结尾的半帧必须有明确提示
    result = run_cli(*STREAM, data=GOOD + " AA 02 E8")
    assert result.returncode == 1
    assert "Pending bytes: 3" in result.stderr


def test_no_valid_frames():
    # 全部损坏时不输出读数
    result = run_cli(*STREAM, data=BAD)
    assert result.returncode == 1
    assert not result.stdout
    assert "Rejected: 1" in result.stderr


def test_invalid_hex_line():
    # 提示输入中哪一行有格式错误
    result = run_cli(*STREAM, data="AA\nZZ")
    assert result.returncode == 2
    assert "Invalid HEX on line 2" in result.stderr


def test_without_crc():
    # 对没有 CRC 的设备也支持分段读取
    result = run_cli(*PROTOCOL, "--stream", "--header", "AA 02",
                     "--frame-length", "8", data="AA\n02 E8 03 FF 9C 0B B8")
    assert result.returncode == 0
    assert "Distance: 1000 mm" in result.stdout
