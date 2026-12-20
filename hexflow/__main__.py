"""Decode a single HEX frame or a stream of HEX chunks."""
import argparse
import sys

from hexflow.checksum import verify_crc16
from hexflow.parser import FieldSpec, decode_frame, parse_hex
from hexflow.protocol import load_fields
from hexflow.sync import HeaderFrameBuffer


# 保留第一个五字节演示协议
DEMO_FIELDS = [
    FieldSpec("Distance", 2, "uint16", unit="mm"),
    FieldSpec("Temperature", 4, "int8", unit="°C"),
]


def show_frame(frame: bytes, fields: list[FieldSpec], crc16: bool) -> None:
    # 两种模式都在校验成功后调用这里，字段偏移仍从帧头算起
    payload = frame[:-2] if crc16 else frame
    values = decode_frame(payload, fields)
    print("Raw:", frame.hex(" ").upper())
    for field in fields:
        print(f"{field.name}: {values[field.name]} {field.unit}".rstrip())


def read_stream(args, fields: list[FieldSpec]) -> int:
    # 帧长使用线上总字节数，包含帧头及可选的两字节 CRC
    header = parse_hex(args.header)
    if args.frame_length < len(header) + (2 if args.crc16 else 0):
        raise ValueError("Frame length cannot hold the header and checksum")

    # 只初始化一次，下一行可以接着上一行的半帧继续解析
    buffer = HeaderFrameBuffer(
        args.frame_length, header, verify_crc16 if args.crc16 else None
    )
    accepted = 0
    for line_number, line in enumerate(sys.stdin, start=1):
        # 每行是一个数据块，必须在完整字节处换行
        try:
            chunk = parse_hex(line)
        except ValueError as error:
            raise ValueError(f"Invalid HEX on line {line_number}: {error}") from error

        # 一次读取可能得到零帧、一帧或多帧
        for frame in buffer.feed(chunk):
            show_frame(frame, fields, args.crc16)
            accepted += 1

    # 统计信息走 stderr，让 stdout 只包含成功解码的数据
    print(
        f"Accepted: {accepted} | Rejected: {buffer.rejected_frames} | "
        f"Discarded bytes: {buffer.discarded_bytes} | Pending bytes: {buffer.pending_bytes}",
        file=sys.stderr,
    )
    # 没有有效帧或输入结束仍有半帧时，通知调用者检查数据
    return 1 if not accepted or buffer.pending_bytes else 0


def main() -> int:
    # 默认解析单帧，--stream 从标准输入逐行读取 HEX
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("hex_data", nargs="?", help="One hexadecimal frame")
    parser.add_argument("--protocol", help="Path to a JSON protocol template")
    parser.add_argument("--crc16", action="store_true", help="Check CRC-16/MODBUS")
    parser.add_argument("--stream", action="store_true", help="Read HEX lines from stdin")
    parser.add_argument("--header", help="Stream header in HEX, e.g. 'AA 02'")
    parser.add_argument("--frame-length", type=int, help="Total bytes including header and CRC")
    args = parser.parse_args()

    try:
        # 避免用户同时输入单帧和数据流，或漏掉成帧参数
        if args.stream:
            if args.hex_data is not None:
                parser.error("--stream reads stdin; omit the positional frame")
            if not args.protocol or not args.header or args.frame_length is None:
                parser.error("--stream requires --protocol, --header and --frame-length")
            return read_stream(args, load_fields(args.protocol))

        # 单帧模式保留已有的用法和默认示例
        if args.header is not None or args.frame_length is not None:
            parser.error("--header and --frame-length require --stream")
        if args.hex_data is None and (args.protocol or args.crc16):
            parser.error("Please provide hexadecimal data")
        frame = parse_hex("AA 01 00 FA 19" if args.hex_data is None else args.hex_data)
        if args.crc16 and not verify_crc16(frame):
            raise ValueError("CRC validation failed")

        # 演示协议固定五字节，启用 CRC 时还要加两字节
        if args.protocol:
            fields = load_fields(args.protocol)
        else:
            fields = DEMO_FIELDS
            if len(frame) != (7 if args.crc16 else 5) or not frame.startswith(b"\xAA"):
                raise ValueError("Demo expects five bytes starting with AA")
        show_frame(frame, fields, args.crc16)
        return 0
    except (OSError, ValueError, TypeError) as error:
        # 文件不存在、HEX 格式错误等情况显示命令行提示
        parser.error(str(error))


if __name__ == "__main__":
    # 把返回值交给终端，0 表示成功
    raise SystemExit(main())
