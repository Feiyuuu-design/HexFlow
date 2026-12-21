"""Streaming CSV export of accepted wire frames and decoded measurements."""
from dataclasses import dataclass
import csv
from pathlib import Path


@dataclass(frozen=True)
class Measurement:
    """保存每一帧的主机接收时间、原始线上数据和完整解析结果。"""

    elapsed: float
    frame: bytes
    values: dict[str, int | float]


def measurement_columns(fields):
    # CSV 元数据使用固定列名，物理量使用动态列名并明确标记单位。
    # field: 前缀避免字段名称被表格软件当作公式，也避免与元数据列冲突。
    columns = ["host_time_s", "raw_hex"]
    for field in fields:
        base = f"field: {field.name}" + (f" [{field.unit}]" if field.unit else "")
        label, number = base, 2
        while label in columns:
            label = f"{base} ({number})"
            number += 1
        columns.append(label)
    return columns


class CSVRecorder:
    """逐帧写入 CSV，不依赖有长度上限的图表缓存。"""

    def __init__(self, path, fields):
        self.path = Path(path)
        self.fields = tuple(fields)
        if not self.fields:
            raise ValueError("Recording requires at least one protocol field")
        self.rows = 0
        # 使用 x 模式防止覆盖现有记录。UTF-8 BOM 便于 Excel 识别单位字符。
        self.file = self.path.open("x", encoding="utf-8-sig", newline="")
        try:
            self.writer = csv.writer(self.file)
            self.writer.writerow(measurement_columns(self.fields))
            self.file.flush()
        except BaseException:
            self.file.close()
            raise

    def append(self, record):
        if self.file.closed:
            raise ValueError("CSV recorder is closed")
        # 录制期间字段结构固定，不能把另一传感器的列混入当前记录。
        expected = {field.name for field in self.fields}
        if set(record.values) != expected:
            raise ValueError("Measurement does not match the recording's protocol fields")
        self.writer.writerow([
            record.elapsed, record.frame.hex(" ").upper(),
            *(record.values[field.name] for field in self.fields),
        ])
        self.rows += 1

    def flush(self):
        # 一次串口读取中的多帧统一刷新，避免每个字节都执行磁盘操作。
        self.file.flush()

    def close(self):
        self.file.close()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        self.close()


def export_measurements(path, fields, records):
    """导出已有测量快照，不改变实时记录状态。"""
    with CSVRecorder(path, fields) as recorder:
        for record in records:
            recorder.append(record)
        return recorder.rows
