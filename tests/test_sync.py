import pytest

# 导入帧同步模块和虚拟传感器
from hexflow.sync import HeaderFrameBuffer
from hexflow.simulator import generate_frames


# 测试一：有效数据帧前存在无效字节
def test_noise_before_frame():

    frame = next(generate_frames(1))
    buffer = HeaderFrameBuffer(8, bytes.fromhex("AA 02"))

    # 确认无效字节被丢弃，正确数据帧被保留
    assert buffer.feed(bytes.fromhex("FF 12") + frame) == [frame]
    assert buffer.discarded_bytes == 2


# 测试二：帧头本身被拆分
def test_split_header():

    frame = next(generate_frames(1))
    buffer = HeaderFrameBuffer(8, bytes.fromhex("AA 02"))

    # 第一次只接收到帧头的第一个字节
    assert buffer.feed(frame[:1]) == []
    assert buffer.pending_bytes == 1

    # 接收剩余数据后恢复完整数据帧
    assert buffer.feed(frame[1:]) == [frame]


# 测试三：两个有效数据帧之间出现无效数据
def test_noise_between_frames():

    frames = list(generate_frames(2))
    buffer = HeaderFrameBuffer(8, bytes.fromhex("AA 02"))

    # 模拟数据帧之间出现干扰
    stream = frames[0] + bytes.fromhex("99 88") + frames[1]

    # 确认两个有效数据帧均被恢复
    assert buffer.feed(stream) == frames
    assert buffer.discarded_bytes == 2


# 测试四：找到帧头后，数据仍未接收完整
def test_incomplete_frame():

    frame = next(generate_frames(1))
    buffer = HeaderFrameBuffer(8, bytes.fromhex("AA 02"))

    # 缓存不完整数据
    assert buffer.feed(frame[:4]) == []
    assert buffer.pending_bytes == 4

    # 等待剩余数据后恢复完整帧
    assert buffer.feed(frame[4:]) == [frame]


# 测试五和六：拒绝空帧头以及超出帧长度的帧头
@pytest.mark.parametrize("header", [b"", b"123456789"])
def test_invalid_header(header):

    with pytest.raises(ValueError):
        HeaderFrameBuffer(8, header)
