"""Test the live CLI against a hardware-free operating system serial endpoint."""
import os
from pathlib import Path
import select
import signal
import subprocess
import sys
import time

import pytest

from hexflow.checksum import append_crc16
from hexflow.simulator import generate_frames

# 确保子进程能够找到项目代码和协议模板
ROOT = Path(__file__).resolve().parents[1]
CONFIG = [
    "--protocol", "protocols/example_sensor.json",
    "--header", "AA 02", "--crc16",
]


def run_live(*args):
    # 用真正的命令行子进程检查参数和退出码
    return subprocess.run(
        [sys.executable, "-m", "hexflow.live", *args],
        cwd=ROOT, capture_output=True, text=True, timeout=10,
    )


def test_help():
    # 用户能够查看实时监听模式的参数
    result = run_live("--help")
    assert result.returncode == 0
    assert "--port" in result.stdout
    assert "--protocol" in result.stdout


def test_invalid_frame_length():
    # 帧长度不足时应在打开串口之前报错
    result = run_live("--port", "loop://", *CONFIG, "--frame-length", "3")
    assert result.returncode == 2
    assert "Frame length is too short" in result.stderr


def wait_for_output(process, expected, output=b""):
    # 等待子进程输出指定内容，并设置超时，避免测试无限挂起
    deadline = time.monotonic() + 5
    while expected not in output:
        remaining = deadline - time.monotonic()
        if remaining <= 0 or not select.select([process.stdout], [], [], remaining)[0]:
            pytest.fail(f"Timed out waiting for {expected!r}; output={output!r}")
        chunk = os.read(process.stdout.fileno(), 4096)
        if not chunk:
            pytest.fail(f"Listener exited before {expected!r}; output={output!r}")
        output += chunk
    return output


@pytest.mark.skipif(os.name != "posix", reason="PTY requires Unix")
def test_live_pty():
    # 在macOS/Linux上创建系统级虚拟串口
    pty = pytest.importorskip("pty")
    tty = pytest.importorskip("tty")
    try:
        master, slave = pty.openpty()
    except OSError as error:
        pytest.skip(f"PTY unavailable: {error}")

    try:
        # 原始模式保留二进制字节，避免终端做文本转换
        tty.setraw(slave)
        port = os.ttyname(slave)

        # 启动独立的HexFlow进程并连接虚拟串口
        process = subprocess.Popen(
            [sys.executable, "-u", "-m", "hexflow.live",
             "--port", port, *CONFIG, "--frame-length", "10"],
            cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        )

        try:
            # 等待连接成功后再发送数据
            output = wait_for_output(process, b"Connected:")

            # 生成两帧正常数据，并损坏另一帧的距离字段
            first, second = [append_crc16(frame) for frame in generate_frames(2)]
            bad = bytearray(first)
            bad[2] ^= 1

            # 发送噪声、损坏帧和两帧有效数据
            os.write(master, b"\xff\x12" + bytes(bad) + first + second)

            # 等到第二帧真正被解析，再正常停止子进程
            output = wait_for_output(process, b"Distance: 1025 mm", output)
            process.send_signal(signal.SIGINT)
            tail, errors = process.communicate(timeout=5)
            output += tail

            # 验证只有两帧通过校验并输出，且停止行为正常
            assert process.returncode == 0, errors
            assert output.count(b"Distance:") == 2
            assert b"Distance: 1000 mm" in output
            assert b"Disconnected." in output

        finally:
            # 即使测试失败也清理子进程
            if process.poll() is None:
                process.kill()
                process.communicate(timeout=5)
    finally:
        # 释放虚拟串口资源
        os.close(master)
        os.close(slave)
