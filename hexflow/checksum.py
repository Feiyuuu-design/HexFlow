def checksum8(data: bytes) -> int:

    # 将所有字节相加，并保留最低的八位
    return sum(data) & 0xFF


def crc16_modbus(data: bytes) -> int:

    # 初始化一个16位CRC寄存器，所有位均为1
    crc = 0xFFFF

    # 依次处理数据中的每一个字节
    for byte in data:

        # 将当前字节与CRC寄存器进行异或运算
        crc ^= byte

        # 每个字节包含8个二进制位
        for _ in range(8):

            # 如果最低位为1，右移后进行多项式异或运算
            if crc & 1:
                crc = (crc >> 1) ^ 0xA001

            # 如果最低位为0，只进行右移
            else:
                crc >>= 1

    return crc


def append_crc16(data: bytes) -> bytes:

    # 计算原始数据的CRC
    crc = crc16_modbus(data)

    # 将16位CRC转换为两个小端字节，并附加到数据末尾
    return data + crc.to_bytes(2, "little")


def verify_crc16(frame: bytes) -> bool:

    # 至少需要两个字节来存储CRC
    if len(frame) < 2:
        return False

    # 提取除CRC外的原始数据
    data = frame[:-2]

    # 读取数据帧末尾的CRC
    received_crc = int.from_bytes(frame[-2:], "little")

    # 重新计算CRC并比较两个结果
    return crc16_modbus(data) == received_crc
