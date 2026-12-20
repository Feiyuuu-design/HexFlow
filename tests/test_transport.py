# 导入串口通信及其他核心模块
from hexflow.transport import open_port
from hexflow.simulator import generate_frames
from hexflow.checksum import append_crc16, verify_crc16
from hexflow.sync import HeaderFrameBuffer


def test_loopback():
    """测试串口发送与接收。"""

    # 创建测试数据
    data = bytes.fromhex("AA 01 00 FA 19")

    # 打开模拟回环串口
    with open_port("loop://") as port:

        # 发送5个字节
        port.write(data)

        # 检查收到的数据是否与发送的数据完全一致
        assert port.read(5) == data


def test_timeout():
    """测试串口没有数据时的情况。"""

    # 设置超时时间为0.1秒
    with open_port("loop://", timeout=0.1) as port:

        # 没有数据时，超时后应返回空字节
        assert port.read(1) == b""


def test_serial_stream():
    """测试串口与帧同步及CRC校验的联调。"""

    # 生成两个带CRC的数据帧
    frames = [
        append_crc16(frame)
        for frame in generate_frames(2)
    ]

    # 初始化帧同步模块
    buffer = HeaderFrameBuffer(
        10,
        bytes.fromhex("AA 02"),
        verify_crc16
    )

    # 打开模拟串口
    with open_port("loop://") as port:

        # 发送干扰字节和两帧正常数据
        port.write(
            bytes.fromhex("FF 12") + b"".join(frames)
        )

        # 第一次接收不完整数据，不应该输出有效帧
        assert buffer.feed(port.read(3)) == []

        # 接收剩余数据，应该恢复两帧完整数据
        assert buffer.feed(port.read(19)) == frames

        # 检查无效字节是否被正确丢弃
        assert buffer.discarded_bytes == 2

        # 检查缓存是否已清空
        assert buffer.pending_bytes == 0
