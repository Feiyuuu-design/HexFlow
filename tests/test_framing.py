import pytest

# 导入数据成帧模块和虚拟传感器
from hexflow.framing import FixedLengthBuffer
from hexflow.simulator import generate_frames


# 测试一：一帧数据分两次接收
def test_fragmentation():

    frame = next(generate_frames(1))
    buffer = FixedLengthBuffer(8)

    # 第一次只收到四个字节，不应该产生完整帧
    assert buffer.feed(frame[:4]) == []
    assert buffer.pending_bytes == 4

    # 收到剩余字节后，应该恢复完整数据帧
    assert buffer.feed(frame[4:]) == [frame]
    assert buffer.pending_bytes == 0


# 测试二：一次收到三个完整数据帧
def test_coalescing():

    frames = list(generate_frames(3))
    buffer = FixedLengthBuffer(8)

    # 将三帧数据合并后一次性发送
    assert buffer.feed(b"".join(frames)) == frames


# 测试三：分包和粘包同时发生
def test_mixed_chunks():

    frames = list(generate_frames(3))
    stream = b"".join(frames)
    buffer = FixedLengthBuffer(8)

    # 第一次接收不足一帧的数据
    assert buffer.feed(stream[:4]) == []

    # 第二次恢复前两帧，并保留剩余两个字节
    assert buffer.feed(stream[4:18]) == frames[:2]
    assert buffer.pending_bytes == 2

    # 第三次恢复最后一帧
    assert buffer.feed(stream[18:]) == frames[2:]
    assert buffer.pending_bytes == 0


# 测试四：没有接收到新数据时，缓存不应该发生变化
def test_empty_input():

    buffer = FixedLengthBuffer(8)

    assert buffer.feed(b"") == []
    assert buffer.pending_bytes == 0


# 测试五和六：拒绝零长度与负长度的数据帧
@pytest.mark.parametrize("length", [0, -1])
def test_invalid_frame_length(length):

    with pytest.raises(ValueError):
        FixedLengthBuffer(length)
