# 导入二进制数据编码模块
import struct


def make_frame(
    distance_mm: int,
    temperature_c: float,
    voltage_v: float
) -> bytes:

    # 定义虚构传感器的帧头和消息类型
    header = bytes([0xAA, 0x02])

    # 将实际物理量转换为通信协议规定的原始数值
    raw_temperature = round(temperature_c * 10)
    raw_voltage = round(voltage_v * 1000)

    # <H：Little Endian 无符号 16 位整数
    distance_bytes = struct.pack("<H", distance_mm)

    # >h：Big Endian 有符号 16 位整数
    temperature_bytes = struct.pack(">h", raw_temperature)

    # >H：Big Endian 无符号 16 位整数
    voltage_bytes = struct.pack(">H", raw_voltage)

    # 将各部分组合成完整的二进制数据帧
    return header + distance_bytes + temperature_bytes + voltage_bytes


def generate_frames(count: int = 5):

    # 模拟传感器连续测量多个数据点
    for i in range(count):

        # 每次测量时，让距离、温度和电压发生变化
        distance = 1000 + i * 25
        temperature = -10 + i * 0.5
        voltage = 3.0 + i * 0.01

        # 每次产生一帧数据，而不是一次性返回所有数据
        yield make_frame(distance, temperature, voltage)
