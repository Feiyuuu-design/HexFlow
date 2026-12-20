# 导入命令行参数处理模块
import argparse

# 导入HexFlow的核心模块
from hexflow.transport import open_port
from hexflow.protocol import load_fields
from hexflow.parser import parse_hex, decode_frame
from hexflow.sync import HeaderFrameBuffer
from hexflow.checksum import verify_crc16


def main():
    # 创建命令行参数解析器
    parser = argparse.ArgumentParser(description="HexFlow Live Serial Analyzer")

    # 配置串口名称、波特率和通信参数
    parser.add_argument("--port", required=True)
    parser.add_argument("--baudrate", type=int, default=115200)
    parser.add_argument("--data-bits", type=int, default=8)
    parser.add_argument("--parity", default="N")
    parser.add_argument("--stop-bits", type=float, default=1)

    # 配置用户自定义协议和可选CRC
    parser.add_argument("--protocol", required=True)
    parser.add_argument("--header", required=True)
    parser.add_argument("--frame-length", type=int, required=True)
    parser.add_argument("--crc16", action="store_true")
    args = parser.parse_args()

    try:
        # 加载协议并转换帧头为二进制数据
        fields = load_fields(args.protocol)
        header = parse_hex(args.header)

        # 检查长度是否足以容纳帧头和可选CRC
        if args.frame_length < len(header) + (2 if args.crc16 else 0):
            raise ValueError("Frame length is too short")

        # 创建可跨多次接收保留数据的缓存
        buffer = HeaderFrameBuffer(
            args.frame_length,
            header,
            verify_crc16 if args.crc16 else None
        )

        # 根据用户设置打开串口
        with open_port(
            args.port,
            baudrate=args.baudrate,
            data_bits=args.data_bits,
            parity=args.parity,
            stop_bits=args.stop_bits
        ) as connection:
            print("Connected:", args.port, flush=True)
            print("Press Ctrl+C to stop.", flush=True)

            # 持续监听，不限制接收帧数
            while True:
                # 每次读取最多256个字节
                chunk = connection.read(256)

                # 没有数据时继续等待
                if not chunk:
                    continue

                # 提取经过帧同步和可选校验的完整帧
                for frame in buffer.feed(chunk):
                    # 启用CRC时移除最后两个字节并解码
                    payload = frame[:-2] if args.crc16 else frame
                    values = decode_frame(payload, fields)

                    # 输出原始数据和物理量
                    print("\nRaw:", frame.hex(" ").upper(), flush=True)
                    for field in fields:
                        print(
                            f"{field.name}: {values[field.name]} {field.unit}".rstrip(),
                            flush=True
                        )

    except KeyboardInterrupt:
        # 用户按下Ctrl+C时正常停止
        print("\nDisconnected.")

    except (OSError, ValueError, TypeError) as error:
        # 将配置或通信异常转换为命令行提示
        parser.error(str(error))


if __name__ == "__main__":
    main()
