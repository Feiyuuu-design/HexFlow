import pytest

from hexflow.parser import FieldSpec, decode_frame, parse_hex


FIELDS = [
    FieldSpec("Distance", 2, "uint16", "little", unit="mm"),
    FieldSpec("Temperature", 4, "int16", "big", scale=0.1, unit="°C"),
    FieldSpec("Voltage", 6, "uint16", "big", scale=0.001, unit="V")
]


def test_multifield_sensor():
    frame = parse_hex("AA 02 E8 03 FF 9C 0B B8")
    result = decode_frame(frame, FIELDS)

    assert result["Distance"] == 1000
    assert result["Temperature"] == pytest.approx(-10.0)
    assert result["Voltage"] == pytest.approx(3.0)


def test_incomplete_sensor_frame():
    frame = parse_hex("AA 02 E8 03 FF 9C 0B")

    with pytest.raises(ValueError, match="Voltage"):
        decode_frame(frame, FIELDS)

