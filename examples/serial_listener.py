# 导入HexFlow的各个核心模块
from hexflow.transport import open_port
from hexflow.sync import HeaderFrameBuffer
from hexflow.checksum import verify_crc16
from hexflow.protocol import load_fields
from hexflow.parser import decode_frame


def main():

    # 让用户指定需要连接的串口设备
    port_name = input("Enter serial port: ").strip()

    # 加载传感器通信协议
    fields = load_fields("protocols/example_sensor.json")

    # 创建带CRC校验功能的帧同步缓存
    buffer = HeaderFrameBuffer(
        10,
        bytes.fromhex("AA 02"),
        verify_crc16
    )

    # 记录成功解析的数据帧数量
    count = 0

    # 打开串口连接
    with open_port(port_name) as port:

        print("Connected. Waiting for sensor data...")

        # 持续监听，直到成功收到5帧
        while count < 5:

            # 尝试从串口读取最多64个字节
            chunk = port.read(64)

            # 没有收到数据则继续等待
            if not chunk:
                continue

            # 从数据块中提取有效的完整帧
            for frame in buffer.feed(chunk):

                # 移除CRC字节并解析物理量
                values = decode_frame(frame[:-2], fields)

                count += 1

                # 显示解析结果
                print("\nRaw:", frame.hex(" ").upper())

                for field in fields:
                    print(
                        f"{field.name}: "
                        f"{values[field.name]:g} {field.unit}"
                    )

    # 显示最终通信统计
    print("\nAccepted:", count)
    print("Discarded:", buffer.discarded_bytes)


if __name__ == "__main__":
    main()
