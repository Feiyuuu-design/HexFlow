from hexflow.checksum import (
    checksum8,
    crc16_modbus,
    append_crc16,
    verify_crc16
)
from hexflow.simulator import make_frame
from hexflow.sync import HeaderFrameBuffer


# 测试一：验证8位校验和
def test_checksum8():

    assert checksum8(bytes.fromhex("FF 02")) == 1


# 测试二：使用标准测试数据检查CRC算法
def test_known_crc():

    assert crc16_modbus(b"123456789") == 0x4B37


# 测试三：检查正确添加CRC后的数据帧
def test_valid_crc():

    frame = append_crc16(make_frame(1000, -10, 3.0))

    # 检查添加两个CRC字节后的长度
    assert len(frame) == 10

    # 确保CRC验证通过
    assert verify_crc16(frame)


# 测试四：拒绝被修改的数据
def test_corrupted_crc():

    frame = bytearray(
        append_crc16(make_frame(1000, -10, 3.0))
    )

    # 故意修改一个二进制位
    frame[2] ^= 1

    # 确保损坏数据不能通过校验
    assert not verify_crc16(frame)


# 测试五：拒绝长度不足的数据
def test_short_crc():

    assert not verify_crc16(b"\xAA")


# 测试六：损坏一帧后恢复正常通信
def test_recover_after_corruption():

    bad = bytearray(
        append_crc16(make_frame(1000, -10, 3.0))
    )

    # 损坏第一帧
    bad[2] ^= 1

    # 创建正常的第二帧
    good = append_crc16(make_frame(1025, -9.5, 3.01))

    buffer = HeaderFrameBuffer(
        10,
        bytes.fromhex("AA 02"),
        verify_crc16
    )

    # 确保仅保留正常数据帧
    assert buffer.feed(bytes(bad) + good) == [good]
    assert buffer.rejected_frames == 1


# 测试七：某一帧丢失一个字节后恢复通信
def test_recover_after_missing_byte():

    first = append_crc16(make_frame(1000, -10, 3.0))
    good = append_crc16(make_frame(1025, -9.5, 3.01))

    # 删除第一帧中的一个字节
    broken = first[:4] + first[5:]

    buffer = HeaderFrameBuffer(
        10,
        bytes.fromhex("AA 02"),
        verify_crc16
    )

    # 确保数据错位后仍然能够找到下一帧
    assert buffer.feed(broken + good) == [good]
    assert buffer.discarded_bytes == 9
