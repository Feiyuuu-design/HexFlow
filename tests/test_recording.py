"""CSV recording and streaming tests."""
import csv
import pytest

from hexflow.parser import FieldSpec
from hexflow.recording import CSVRecorder, Measurement, export_measurements


def read_rows(path):
    with path.open(encoding="utf-8-sig", newline="") as file:
        return list(csv.reader(file))


def test_record_more_than_plot_capacity(tmp_path):
    fields = [FieldSpec("Pressure", 1, "uint16", unit="kPa"),
              FieldSpec("Current", 3, "int16", unit="A")]
    path = tmp_path / "long.csv"
    with CSVRecorder(path, fields) as recorder:
        for i in range(1500):
            recorder.append(Measurement(i/10, b"\xb0\x00", {
                "Pressure": i, "Current": -2.5,
            }))
        assert recorder.rows == 1500
    rows = read_rows(path)
    assert len(rows) == 1501
    assert rows[0] == ["host_time_s", "raw_hex", "field: Pressure [kPa]", "field: Current [A]"]
    assert rows[-1] == ["149.9", "B0 00", "1499", "-2.5"]


def test_no_overwrite_and_wrong_schema(tmp_path):
    path = tmp_path / "existing.csv"
    path.write_text("original")
    fields = [FieldSpec("X", 0, "uint8")]
    with pytest.raises(FileExistsError):
        CSVRecorder(path, fields)
    assert path.read_text() == "original"
    with CSVRecorder(tmp_path / "valid.csv", fields) as recorder:
        with pytest.raises(ValueError, match="protocol fields"):
            recorder.append(Measurement(0, b"\x01", {"Y": 1}))
        assert recorder.rows == 0


def test_export_retains_units_and_raw_bytes(tmp_path):
    path = tmp_path / "recent.csv"
    fields = [FieldSpec("Temperature", 0, "int16", unit="°C")]
    assert export_measurements(path, fields, [
        Measurement(0.25, b"\xff\x9c", {"Temperature": -10.0})
    ]) == 1
    rows = read_rows(path)
    assert rows[0][-1] == "field: Temperature [°C]"
    assert rows[1] == ["0.25", "FF 9C", "-10.0"]
