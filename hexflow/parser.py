"""Decode fields from a complete binary frame."""

from dataclasses import dataclass
import struct

# struct format codes: each specifies the raw binary data type.
TYPE_FORMATS = {
    "uint8": "B", "int8": "b",
    "uint16": "H", "int16": "h",
    "uint32": "I", "int32": "i",
    "float32": "f", "float64": "d",
}
ENDIAN_FORMATS = {"big": ">", "little": "<"}


@dataclass(frozen=True)
class FieldSpec:
    """Describe how one field is encoded in a binary frame."""

    name: str
    byte_offset: int
    data_type: str
    endian: str = "big"
    scale: float = 1
    value_offset: float = 0
    unit: str = ""


def parse_hex(text: str) -> bytes:
    """Convert whitespace-separated hexadecimal text to bytes."""
    return bytes.fromhex(text)


def decode_field(frame: bytes, spec: FieldSpec) -> int | float:
    """Read one field and convert its raw value to a physical value."""
    if spec.data_type not in TYPE_FORMATS:
        raise ValueError(f"Unsupported data type: {spec.data_type}")
    if spec.endian not in ENDIAN_FORMATS:
        raise ValueError(f"Unsupported byte order: {spec.endian}")
    if spec.byte_offset < 0:
        raise ValueError("Byte offset cannot be negative")

    fmt = ENDIAN_FORMATS[spec.endian] + TYPE_FORMATS[spec.data_type]
    length = struct.calcsize(fmt)

    if spec.byte_offset + length > len(frame):
        raise ValueError(f"Field '{spec.name}' exceeds frame length")

    raw_value = struct.unpack_from(fmt, frame, spec.byte_offset)[0]
    return raw_value * spec.scale + spec.value_offset


def decode_frame(frame: bytes, fields: list[FieldSpec]) -> dict[str, int | float]:
    """Decode all configured fields, rejecting ambiguous duplicate names."""
    result = {}
    for field in fields:
        if not field.name.strip():
            raise ValueError("Field name cannot be empty")
        if field.name in result:
            raise ValueError(f"Duplicate field name: {field.name}")
        result[field.name] = decode_field(frame, field)
    return result
