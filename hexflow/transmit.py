"""Prepare exact outgoing bytes independently of GUI and device access."""
from hexflow.parser import parse_hex


# 这是调试指令发送器，不是大文件传输工具。
MAX_TX_BYTES = 1024
LINE_ENDINGS = {"None": b"", "LF": b"\n", "CR": b"\r", "CRLF": b"\r\n"}


def validate_payload(payload):
    if not isinstance(payload, bytes) or not payload:
        raise ValueError("Enter at least one byte to send")
    if len(payload) > MAX_TX_BYTES:
        raise ValueError(f"Commands are limited to {MAX_TX_BYTES} bytes")
    return payload


def encode_transmission(text, mode, ending="None"):
    """HEX 转换成二进制；ASCII 则按字面发送并可附加行结束符。"""
    if mode == "HEX":
        if ending != "None":
            raise ValueError("Line endings are only available in ASCII mode")
        payload = parse_hex(text)
    elif mode == "ASCII":
        if ending not in LINE_ENDINGS:
            raise ValueError("Unknown line ending")
        try:
            payload = text.encode("ascii") + LINE_ENDINGS[ending]
        except UnicodeEncodeError as error:
            raise ValueError("ASCII mode accepts only ASCII characters") from error
    else:
        raise ValueError("Unknown transmission mode")
    return validate_payload(payload)


def format_traffic(payload, mode):
    # ASCII 显示保留转义符，因此二进制控制字符不会破坏日志行。
    return repr(payload) if mode == "ASCII (escaped)" else payload.hex(" ").upper()
