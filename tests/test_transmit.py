"""Verify precise outgoing bytes without hardware."""
import pytest

from hexflow.transmit import encode_transmission, validate_payload, format_traffic


@pytest.mark.parametrize("text,mode,ending,expected", [
    ("AA 00 FF", "HEX", "None", b"\xaa\x00\xff"),
    ("A1b2", "HEX", "None", b"\xa1\xb2"),
    ("read", "ASCII", "None", b"read"),
    ("read", "ASCII", "LF", b"read\n"),
    ("read", "ASCII", "CR", b"read\r"),
    ("read", "ASCII", "CRLF", b"read\r\n"),
])
def test_exact_outgoing_bytes(text, mode, ending, expected):
    assert encode_transmission(text, mode, ending) == expected


@pytest.mark.parametrize("text,mode,ending", [
    ("GG", "HEX", "None"), ("A", "HEX", "None"),
    ("", "HEX", "None"), ("00", "HEX", "LF"),
    ("温度", "ASCII", "None"), ("", "ASCII", "None"),
    ("x", "ASCII", "bad"), ("x", "unknown", "None"),
])
def test_invalid_transmissions(text, mode, ending):
    with pytest.raises(ValueError):
        encode_transmission(text, mode, ending)


def test_binary_limit_and_display():
    assert validate_payload(bytes(1024)) == bytes(1024)
    with pytest.raises(ValueError):
        validate_payload(bytes(1025))
    assert format_traffic(b"A\n\xff", "HEX") == "41 0A FF"
    assert format_traffic(b"A\n\xff", "ASCII (escaped)") == repr(b"A\n\xff")
