"""Tests for deterministic, hardware-free binary protocol decoding."""

import struct

import pytest

from hexflow.parser import FieldSpec, decode_field, decode_frame, parse_hex


def test_example():
    frame = parse_hex("AA 01 00 FA 19")
    fields = [
        FieldSpec("Distance", 2, "uint16", unit="mm"),
        FieldSpec("Temperature", 4, "int8", unit="°C"),
    ]
    assert decode_frame(frame, fields) == {"Distance": 250, "Temperature": 25}


@pytest.mark.parametrize(
    ("data_type", "code", "expected"),
    [
        ("uint8", "B", 255),
        ("int8", "b", -25),
        ("uint16", "H", 1000),
        ("int16", "h", -1000),
        ("uint32", "I", 4_000_000_000),
        ("int32", "i", -100_000),
        ("float32", "f", 12.5),
        ("float64", "d", 12.3456789),
    ],
)
@pytest.mark.parametrize(("endian", "prefix"), [("big", ">"), ("little", "<")])
def test_data_types_and_byte_orders(data_type, code, expected, endian, prefix):
    frame = b"\xaa" + struct.pack(prefix + code, expected)
    spec = FieldSpec("Reading", 1, data_type, endian=endian)
    assert decode_field(frame, spec) == pytest.approx(expected)


def test_scale_and_offset():
    spec = FieldSpec("Temperature", 0, "uint16", scale=0.1, value_offset=-40)
    assert decode_field(parse_hex("02 8A"), spec) == pytest.approx(25)


def test_malformed_hex():
    with pytest.raises(ValueError):
        parse_hex("AA ZZ")


def test_truncated_field():
    with pytest.raises(ValueError, match="exceeds frame length"):
        decode_field(b"\xaa", FieldSpec("Distance", 0, "uint16"))


def test_negative_offset():
    with pytest.raises(ValueError, match="cannot be negative"):
        decode_field(b"\x01", FieldSpec("Reading", -1, "uint8"))


def test_duplicate_field_names():
    field = FieldSpec("Reading", 0, "uint8")
    with pytest.raises(ValueError, match="Duplicate"):
        decode_frame(b"\x01", [field, field])


def test_unknown_data_type():
    with pytest.raises(ValueError, match="Unsupported data type"):
        decode_field(b"\x01", FieldSpec("Reading", 0, "unknown"))


def test_invalid_endian():
    with pytest.raises(ValueError, match="Unsupported byte order"):
        decode_field(b"\x01", FieldSpec("Reading", 0, "uint8", endian="invalid"))
