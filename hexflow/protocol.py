"""Read, validate and save backward-compatible JSON protocol templates."""
from dataclasses import asdict, dataclass
import json
import math
import os
from pathlib import Path
import struct
import tempfile

from hexflow.parser import (
    FieldSpec, TYPE_FORMATS, ENDIAN_FORMATS, decode_frame, parse_hex,
)
from hexflow.checksum import verify_crc16


@dataclass(frozen=True)
class FramingSpec:
    """固定帧头、线上总长度，以及可选 CRC-16/MODBUS。"""

    header: bytes
    frame_length: int
    crc16: bool = False

    @property
    def payload_length(self):
        # 字段偏移量从帧头开始，校验字节不属于字段数据。
        return self.frame_length - (2 if self.crc16 else 0)


@dataclass(frozen=True)
class ProtocolTemplate:
    """同一份模板可用于手动解析和实时串口监听。"""

    name: str
    fields: tuple[FieldSpec, ...]
    framing: FramingSpec | None = None


def field_width(data_type):
    # 类型决定字节长度，不让用户独立填写可能矛盾的长度。
    if not isinstance(data_type, str) or data_type not in TYPE_FORMATS:
        raise ValueError(f"Unsupported data type: {data_type}")
    return struct.calcsize(">" + TYPE_FORMATS[data_type])


def validate_template(template):
    """在打开设备或保存文件之前验证协议结构，不需要真实数据帧。"""
    if not isinstance(template.name, str) or not template.name.strip():
        raise ValueError("Protocol name cannot be empty")
    if not template.fields:
        raise ValueError("Protocol must contain at least one field")

    framing = template.framing
    payload_length = None
    if framing is not None:
        if not isinstance(framing.header, bytes) or not framing.header:
            raise ValueError("Frame header cannot be empty")
        if type(framing.frame_length) is not int or not 1 <= framing.frame_length <= 4096:
            raise ValueError("Frame length must be an integer from 1 to 4096")
        if type(framing.crc16) is not bool:
            raise ValueError("crc16 must be true or false")
        payload_length = framing.payload_length
        if payload_length < len(framing.header):
            raise ValueError("Frame length is too short for header and CRC")

    names = set()
    for field in template.fields:
        # 逐项检查数据类型与名称，避免错误配置直到运行时才暴露。
        if not isinstance(field.name, str) or not field.name.strip():
            raise ValueError("Field name cannot be empty")
        if field.name.strip() in names:
            raise ValueError(f"Duplicate field name: {field.name}")
        names.add(field.name.strip())
        width = field_width(field.data_type)
        if not isinstance(field.endian, str) or field.endian not in ENDIAN_FORMATS:
            raise ValueError(f"Unsupported byte order: {field.endian}")
        if type(field.byte_offset) is not int or field.byte_offset < 0:
            raise ValueError(f"Field '{field.name}' byte offset must be a nonnegative integer")
        for value, label in [(field.scale, "scale"), (field.value_offset, "value offset")]:
            if type(value) not in (int, float):
                raise ValueError(f"Field '{field.name}' {label} must be numeric")
            try:
                finite = math.isfinite(value)
            except OverflowError:
                finite = False
            if not finite:
                raise ValueError(f"Field '{field.name}' {label} must be finite")
        if not isinstance(field.unit, str):
            raise ValueError(f"Field '{field.name}' unit must be text")
        if payload_length is not None and field.byte_offset + width > payload_length:
            raise ValueError(f"Field '{field.name}' exceeds frame length (excluding CRC)")


def load_template(path):
    # 读取旧的 fields-only 模板，也支持新增的可选 framing 对象。
    path = Path(path)
    with path.open("r", encoding="utf-8") as file:
        config = json.load(file)
    if not isinstance(config, dict) or not isinstance(config.get("fields"), list):
        raise ValueError("Protocol must contain a fields list")
    try:
        fields = tuple(FieldSpec(**field) for field in config["fields"])
    except TypeError as error:
        raise ValueError(f"Invalid field configuration: {error}") from error

    framing = None
    if "framing" in config:
        raw = config["framing"]
        if not isinstance(raw, dict):
            raise ValueError("framing must be a JSON object")
        if not {"header", "frame_length"} <= raw.keys() or raw.keys() - {
            "header", "frame_length", "crc16",
        }:
            raise ValueError("framing requires header and frame_length; optional crc16")
        if not isinstance(raw["header"], str):
            raise ValueError("Frame header must be HEX text")
        framing = FramingSpec(
            parse_hex(raw["header"]), raw["frame_length"], raw.get("crc16", False)
        )
    template = ProtocolTemplate(config.get("name", path.stem), fields, framing)
    validate_template(template)
    return template


def load_fields(path: str) -> list[FieldSpec]:
    # 保持已有 CLI、GUI 和测试使用的接口。
    return list(load_template(path).fields)


def save_template(path, template):
    """以标准 JSON 保存已验证的配置；临时文件避免写入一半的协议。"""
    validate_template(template)
    config = {
        "name": template.name,
        "fields": [asdict(field) for field in template.fields],
    }
    if template.framing is not None:
        config["framing"] = {
            "header": template.framing.header.hex(" ").upper(),
            "frame_length": template.framing.frame_length,
            "crc16": template.framing.crc16,
        }
    content = json.dumps(config, indent=4, ensure_ascii=False, allow_nan=False) + "\n"
    path = Path(path)
    temporary = None
    try:
        # 同一目录内原子替换：旧模板不会因写入中断变成半个 JSON。
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=path.parent, delete=False,
        ) as file:
            temporary = file.name
            file.write(content)
        os.replace(temporary, path)
    finally:
        if temporary is not None and os.path.exists(temporary):
            os.unlink(temporary)


def decode_template_frame(frame, template):
    """验证完整线帧并复用通用解析引擎，不复制字段解析逻辑。"""
    validate_template(template)
    framing = template.framing
    if framing is not None:
        if len(frame) != framing.frame_length:
            raise ValueError(f"Expected {framing.frame_length} wire bytes, got {len(frame)}")
        if not frame.startswith(framing.header):
            raise ValueError("Frame header does not match template")
        if framing.crc16:
            if not verify_crc16(frame):
                raise ValueError("CRC validation failed")
            frame = frame[:-2]
    return decode_frame(frame, template.fields)
