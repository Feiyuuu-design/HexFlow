"""Length-field based binary framing with bounded buffering and idle recovery."""
from dataclasses import dataclass
from hexflow.checksum import verify_crc16


MAX_WIRE_BYTES = 4096


@dataclass(frozen=True)
class LengthFramingSpec:
    # 长度字段从帧首零起算；总线上长度 = 无符号长度值 + 固定修正量。
    header: bytes
    length_offset: int
    length_size: int
    endian: str
    length_adjustment: int
    min_frame_length: int
    max_frame_length: int
    crc16: bool = True
    idle_timeout_ms: int = 1000

    @property
    def length_end(self):
        return self.length_offset + self.length_size

    @property
    def payload_length(self):
        # 所有测量字段必须存在于最短合法帧中，CRC 不计入字段。
        return self.min_frame_length - (2 if self.crc16 else 0)


def validate_length_spec(spec):
    if not isinstance(spec, LengthFramingSpec):
        raise ValueError("Invalid length-field framing")
    if not isinstance(spec.header, bytes) or not 1 <= len(spec.header) <= 128:
        raise ValueError("Length-field header must contain 1 to 128 bytes")
    if type(spec.length_offset) is not int or spec.length_offset < len(spec.header):
        raise ValueError("Length field must follow the complete header")
    if type(spec.length_size) is not int or spec.length_size not in (1, 2):
        raise ValueError("Length field must be 1 or 2 bytes")
    if spec.endian not in ("big", "little"):
        raise ValueError("Invalid length-field byte order")
    if type(spec.length_adjustment) is not int or not -MAX_WIRE_BYTES <= spec.length_adjustment <= MAX_WIRE_BYTES:
        raise ValueError("Length adjustment out of range")
    if type(spec.crc16) is not bool:
        raise ValueError("crc16 must be true or false")
    if type(spec.min_frame_length) is not int or type(spec.max_frame_length) is not int or not (
        1 <= spec.min_frame_length <= spec.max_frame_length <= MAX_WIRE_BYTES
    ):
        raise ValueError("Wire length bounds must be within 1 to 4096 bytes")
    if spec.payload_length < spec.length_end:
        raise ValueError("Minimum wire length is too short for the length field and CRC")
    # 检查长度值的可表示范围；防止模板描述出长度字段根本无法产生的帧。
    maximum = (1 << (8 * spec.length_size)) - 1
    if spec.min_frame_length < spec.length_adjustment or spec.max_frame_length > maximum + spec.length_adjustment:
        raise ValueError("Wire length bounds cannot be represented by the length field")
    if type(spec.idle_timeout_ms) is not int or not 100 <= spec.idle_timeout_ms <= 60000:
        raise ValueError("Idle recovery timeout must be 100 to 60000 milliseconds")


def declared_wire_length(frame, spec):
    # 读取长度字段前必须先收到完整的帧头与长度字段。
    if len(frame) < spec.length_end:
        raise ValueError("Incomplete length field")
    raw = int.from_bytes(frame[spec.length_offset:spec.length_end], spec.endian)
    total = raw + spec.length_adjustment
    if not spec.min_frame_length <= total <= spec.max_frame_length:
        raise ValueError("Declared wire length outside configured bounds")
    return total


def variable_payload(frame, spec):
    """验证单一完整线帧，返回不包含尾部 CRC 的字节。"""
    if not frame.startswith(spec.header):
        raise ValueError("Frame header does not match template")
    total = declared_wire_length(frame, spec)
    if total != len(frame):
        raise ValueError(f"Declared wire length {total}, received {len(frame)} bytes")
    if spec.crc16:
        if not verify_crc16(frame):
            raise ValueError("CRC validation failed")
        return frame[:-2]
    return frame


class LengthFrameBuffer:
    """已知帧头与长度字段；仅在候选无效/空闲超时时重新同步。"""

    def __init__(self, spec, validator=None):
        validate_length_spec(spec)
        self.spec = spec
        self.validator = validator
        self._buffer = bytearray()
        self.rejected_frames = 0
        self.discarded_bytes = 0

    @property
    def pending_bytes(self):
        return len(self._buffer)

    def _discard(self, count):
        del self._buffer[:count]
        self.discarded_bytes += count

    def _reject(self):
        # 不相信可能损坏的长度值；只滑过一个字节，再寻找真实帧头。
        self.rejected_frames += 1
        self._discard(1)

    def feed(self, chunk):
        self._buffer.extend(chunk)
        return self._extract(expired=False)

    def expire_partial(self):
        # 由调用方在串口连续空闲达到模板阈值后调用。
        # 已截断的候选不再等待；尝试恢复其后可能存在的完整有效帧。
        return self._extract(expired=True)

    def _extract(self, expired):
        frames = []
        spec = self.spec
        while self._buffer:
            start = self._buffer.find(spec.header)
            if start < 0:
                # 分包可能恰好断于帧头中间，正常接收时保留其最长后缀。
                keep = 0
                if not expired:
                    for size in range(min(len(self._buffer), len(spec.header) - 1), 0, -1):
                        if self._buffer[-size:] == spec.header[:size]:
                            keep = size
                            break
                self._discard(len(self._buffer) - keep)
                break
            self._discard(start)
            if len(self._buffer) < spec.length_end:
                if expired:
                    self._reject()
                    continue
                break
            try:
                total = declared_wire_length(self._buffer, spec)
            except ValueError:
                self._reject()
                continue
            if len(self._buffer) < total:
                if expired:
                    self._reject()
                    continue
                # 即使未完成候选含有类似帧头的字节，也不提前切断真实有效帧。
                break
            frame = bytes(self._buffer[:total])
            try:
                payload = variable_payload(frame, spec)
                if self.validator is not None:
                    self.validator(payload)
            except (ValueError, OverflowError):
                self._reject()
                continue
            frames.append(frame)
            del self._buffer[:total]
        return frames
