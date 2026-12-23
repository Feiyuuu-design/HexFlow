"""Strict numeric ASCII records and bounded line framing for serial streams."""
from dataclasses import dataclass
import math
import re

# 明确的结束符与分隔符，不猜测设备格式或执行任意表达式。
LINE_ENDINGS = {"LF": b"\n", "CR": b"\r", "CRLF": b"\r\n"}
SEPARATORS = {",": ",", ";": ";", "|": "|", "TAB": "\t"}
MAX_LINE_BYTES = 4096
NUMBER = re.compile(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?")
INTEGER = re.compile(r"[+-]?[0-9]+")


@dataclass(frozen=True)
class TextFramingSpec:
    separator: str = ","
    line_ending: str = "LF"
    columns: int = 2
    prefix: str = ""

    @property
    def terminator(self):
        return LINE_ENDINGS[self.line_ending]


@dataclass(frozen=True)
class TextFieldSpec:
    name: str
    column: int
    data_type: str = "float"
    scale: float = 1
    value_offset: float = 0
    unit: str = ""


def validate_text_spec(spec):
    # 前缀是精确的 ASCII 字符串，去掉之后才按列分隔。
    if not isinstance(spec, TextFramingSpec):
        raise ValueError("Invalid ASCII framing")
    if not isinstance(spec.separator, str) or spec.separator not in SEPARATORS:
        raise ValueError("Unsupported ASCII separator")
    if not isinstance(spec.line_ending, str) or spec.line_ending not in LINE_ENDINGS:
        raise ValueError("Unsupported ASCII line ending")
    if type(spec.columns) is not int or not 1 <= spec.columns <= 128:
        raise ValueError("ASCII column count must be from 1 to 128")
    if not isinstance(spec.prefix, str) or len(spec.prefix) > 128 or any(
        not 32 <= ord(ch) <= 126 for ch in spec.prefix
    ):
        raise ValueError("ASCII prefix must contain at most 128 printable ASCII characters")


def text_tokens(frame, spec):
    # 完整线帧必须具有正确结束符；不允许一帧中夹杂另外一行。
    if not isinstance(frame, bytes) or len(frame) > MAX_LINE_BYTES or not frame.endswith(spec.terminator):
        raise ValueError("Invalid ASCII line ending or length")
    try:
        text = frame[:-len(spec.terminator)].decode("ascii")
    except UnicodeDecodeError as error:
        raise ValueError("Non-ASCII data") from error
    if any(not (32 <= ord(ch) <= 126 or ch == "\t") for ch in text):
        raise ValueError("Unexpected control character in ASCII record")
    if not text.startswith(spec.prefix):
        raise ValueError("ASCII prefix does not match")
    tokens = text[len(spec.prefix):].split(SEPARATORS[spec.separator])
    if len(tokens) != spec.columns:
        raise ValueError(f"Expected {spec.columns} ASCII columns, got {len(tokens)}")
    # 这里不是通用 CSV 文件读取器；不接受引号/转义的复杂 CSV。
    if any('"' in token for token in tokens):
        raise ValueError("Quoted ASCII fields are unsupported")
    return [token.strip(" \t") for token in tokens]


def decode_text_frame(frame, spec, fields):
    # 支持正负号、小数和科学计数法；拒绝 NaN、Infinity、空数值及溢出。
    tokens = text_tokens(frame, spec)
    values = {}
    for field in fields:
        token = tokens[field.column]
        pattern = INTEGER if field.data_type == "int" else NUMBER
        if not pattern.fullmatch(token):
            raise ValueError(f"Invalid numeric ASCII field: {field.name}")
        try:
            raw = int(token) if field.data_type == "int" else float(token)
            value = raw * field.scale + field.value_offset
            if not math.isfinite(raw) or not math.isfinite(value):
                raise ValueError(f"Non-finite ASCII field: {field.name}")
        except OverflowError as error:
            raise ValueError(f"ASCII field exceeds numeric range: {field.name}") from error
        values[field.name] = value
    return values


def encode_manual_line(text, spec):
    # 文本编辑框只输入一行内容，软件附加模板规定的结束符。
    if "\r" in text or "\n" in text:
        raise ValueError("Enter one ASCII record without the line ending")
    try:
        return text.encode("ascii") + spec.terminator
    except UnicodeEncodeError as error:
        raise ValueError("Enter ASCII characters only") from error


class DelimitedLineBuffer:
    """保留半帧；拒绝超长帧并丢弃至下一结束符，之后自动恢复。"""
    def __init__(self, terminator, validator):
        if terminator not in LINE_ENDINGS.values():
            raise ValueError("Unsupported line ending")
        self.terminator = terminator
        self.validator = validator
        self._buffer = bytearray()
        self._dropping = False
        self.rejected_frames = 0
        self.discarded_bytes = 0

    @property
    def pending_bytes(self):
        return len(self._buffer)

    def feed(self, chunk):
        self._buffer.extend(chunk)
        frames = []
        while self._buffer:
            end = self._buffer.find(self.terminator)
            if end >= 0:
                end += len(self.terminator)
                frame = bytes(self._buffer[:end])
                del self._buffer[:end]
                if self._dropping:
                    self.discarded_bytes += len(frame)
                    self._dropping = False
                    continue
                try:
                    if len(frame) > MAX_LINE_BYTES:
                        raise ValueError("ASCII record too long")
                    self.validator(frame)
                except (ValueError, OverflowError):
                    self.rejected_frames += 1
                    self.discarded_bytes += len(frame)
                else:
                    frames.append(frame)
                continue
            # 发现无穷长的坏数据：只保留可能是 CRLF 前半段的 CR。
            if self._dropping or len(self._buffer) >= MAX_LINE_BYTES:
                if not self._dropping:
                    self.rejected_frames += 1
                    self._dropping = True
                keep = int(len(self.terminator) == 2 and self._buffer.endswith(b"\r"))
                drop = len(self._buffer) - keep
                self.discarded_bytes += drop
                del self._buffer[:drop]
            break
        return frames
