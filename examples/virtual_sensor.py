# 导入操作系统和虚拟终端模块
import os
import pty
import tty
import time

# 导入模拟传感器和CRC模块
from hexflow.simulator import generate_frames
from hexflow.checksum import append_crc16


def main():

    # 创建一对相互连接的虚拟终端
    master, slave = pty.openpty()

    try:

        # 使用原始数据模式，避免系统修改二进制字节
        tty.setraw(slave)

        # 获取HexFlow需要连接的串口名称
        port_name = os.ttyname(slave)

        print("Virtual serial port:", port_name)

        # 等待用户启动另一个终端中的HexFlow
        input("Press Enter when HexFlow is connected...")

        # 模拟两个无效字节
        os.write(master, bytes.fromhex("FF 12"))

        # 连续发送5组传感器数据
        for frame in generate_frames(5):

            # 添加CRC校验
            frame = append_crc16(frame)

            # 将数据发送到虚拟串口
            os.write(master, frame)

            # 显示发送的原始数据
            print("Sent:", frame.hex(" ").upper())

            # 模拟传感器每秒更新一次
            time.sleep(1)

        # 保持设备连接，等待接收程序完成
        input("Transmission complete. Press Enter to close...")

    finally:

        # 无论正常退出还是发生异常，都关闭虚拟终端
        os.close(master)
        os.close(slave)


if __name__ == "__main__":
    main()
