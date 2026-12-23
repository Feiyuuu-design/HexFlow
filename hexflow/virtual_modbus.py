"""Deterministic in-memory read-only demo sensor (no hardware)."""
from hexflow.checksum import append_crc16, verify_crc16
from hexflow.sync import HeaderFrameBuffer

REQUEST = bytes.fromhex("01 03 00 00 00 02 C4 0B")


class VirtualModbusSensor:
    """只在收到正确的读指令时产生一帧；其余指令被忽略。"""
    def __init__(self):
        self.buffer = HeaderFrameBuffer(8, REQUEST[:-2], verify_crc16)
        self.samples = 0

    def feed(self, data):
        replies = []
        for request in self.buffer.feed(data):
            # 使用确定性的模拟测量值，第一帧完全等于文档样本。
            if request != REQUEST:
                continue
            n = self.samples
            moisture = 486 + n % 40
            temperature = -97 + n % 20
            payload = bytes.fromhex("01 03 04") + moisture.to_bytes(2, "big") + temperature.to_bytes(2, "big", signed=True)
            replies.append(append_crc16(payload))
            self.samples += 1
        return replies


DEMO_PORT = "demo://sen0600"


class DemoSerial:
    """PySerial-compatible subset for a clearly synthetic, request-driven demo."""

    MAX_PENDING = 64 * 1024

    def __init__(self, baudrate, data_bits, parity, stop_bits):
        # 确保应用提交了手册中明确写出的连接设置。
        if (baudrate, data_bits, parity, stop_bits) != (9600, 8, "N", 1):
            raise ValueError("SEN0600 virtual demo requires 9600 8N1")
        self.sensor = VirtualModbusSensor()
        self.pending = bytearray()
        self.is_open = True

    def _check_open(self):
        if not self.is_open:
            raise OSError("Virtual demo port is closed")

    @property
    def in_waiting(self):
        self._check_open()
        return len(self.pending)

    def read(self, size=1):
        self._check_open()
        data = bytes(self.pending[:size])
        del self.pending[:size]
        return data

    def write(self, data):
        self._check_open()
        for reply in self.sensor.feed(bytes(data)):
            if len(self.pending) + len(reply) > self.MAX_PENDING:
                raise OSError("Virtual demo receive buffer is full")
            self.pending.extend(reply)
        return len(data)

    def close(self):
        self.is_open = False
        self.pending.clear()
