"""Synthetic bilingual protocol lessons; fixed ground truth, not model-generated.

Examples are supplied as contextual demonstrations, never treated as the user's
device manual. The installed Ollama model weights remain unchanged.
"""
from dataclasses import dataclass
import json
import re
import struct

from hexflow.checksum import append_crc16
from hexflow.parser import TYPE_FORMATS, ENDIAN_FORMATS


@dataclass(frozen=True)
class Lesson:
    key: str
    language: str
    tags: tuple[str, ...]
    manual: str
    answer: dict


def lesson(key, language, title, header, fields, *, crc=False, one_based=False, pad=0, sample=True):
    """独立构造已知原始字节、字段规则和手册；可用于复核模型输出。

    fields: (name, type, endian, raw, scale, value_offset, unit)
    """
    zh = language == "zh"
    wire = bytearray.fromhex(header)
    header_len = len(wire)
    wire.extend(b"\x00" * pad)
    rows, specs, expected = [], [], []
    types_zh = {"uint8": "无符号8位整数", "int8": "有符号8位整数",
                "uint16": "无符号16位整数", "int16": "有符号16位整数",
                "uint32": "无符号32位整数", "int32": "有符号32位整数",
                "float32": "IEEE 754 单精度浮点数", "float64": "IEEE 754 双精度浮点数"}
    for name, kind, endian, raw, scale, shift, unit in fields:
        offset = len(wire)
        data = struct.pack(ENDIAN_FORMATS[endian] + TYPE_FORMATS[kind], raw)
        wire.extend(data)
        first, last = offset + one_based, len(wire) - 1 + one_based
        if zh:
            order = "大端序" if endian == "big" else "小端序"
            row = f"{name}：第{first}至{last}字节，{types_zh[kind]}（{kind}），{order}，倍率{scale}，数值偏移{shift}，单位{unit or '无'}。"
        else:
            row = f"{name}: bytes {first}–{last}, {kind}, {endian}-endian, scale {scale}, offset {shift}, unit {unit or 'none'}."
        rows.append(row)
        specs.append(dict(name=name, byte_offset=offset, data_type=kind, endian=endian,
                          scale=scale, value_offset=shift, unit=unit, evidence=row))
        decoded_raw = struct.unpack(ENDIAN_FORMATS[endian] + TYPE_FORMATS[kind], data)[0]
        expected.append(dict(field=name, value=decoded_raw * scale + shift))
    wire = append_crc16(wire) if crc else bytes(wire)
    length = len(wire)
    if zh:
        framing = f"响应固定{length}字节，帧头 {header}，" + ("末尾2字节CRC-16/MODBUS校验。" if crc else "无校验。")
        indexing = f"所有字节位置从{'1' if one_based else '0'}开始计数，含帧头。"
        padding = f"帧头后的{pad}字节为保留字节，不是测量值。" if pad else ""
        sample_row = "响应示例："
        reference = "该响应的参考读数："
    else:
        framing = f"Fixed {length}-byte response, header {header}, " + ("CRC-16/MODBUS in the last two bytes." if crc else "no checksum.")
        indexing = f"Byte positions are {'one' if one_based else 'zero'}-based, including the header."
        padding = f"{pad} reserved bytes after the {header_len}-byte header; not measurements." if pad else ""
        sample_row = "Example response: "
        reference = "Documented reference readings for this response: "
    manual = "\n".join(filter(None, [title + ("（虚构教学示例）" if zh else " (synthetic lesson)"), framing, indexing, padding, *rows]))
    sample_hex = wire.hex(" ").upper() if sample else ""
    if sample:
        manual += "\n" + sample_row + sample_hex + ".\n" + reference + "; ".join(
            f"{e['field']} {e['value']:.12g} {s['unit']}" for e, s in zip(expected, specs)) + "."
    tags = tuple({kind for _, kind, *_ in fields} | {endian for _, _, endian, *_ in fields}
                 | ({"crc"} if crc else set()) | ({"one_based"} if one_based else set())
                 | ({"reserved"} if pad else set()) | ({"no_sample"} if not sample else set())
                 | ({"modbus_response"} if crc and header_len == 3 and wire[1] in (3, 4) else set()))
    answer = {"status": "draft", "notes": "Synthetic reference; verify actual manuals.",
              "template": {"name": title, "framing": {"header": header, "frame_length": length,
                         "crc16": crc, "evidence": framing}, "fields": specs},
              "sample_hex": sample_hex, "expected": expected if sample else []}
    return Lesson(key, language, tags, manual, answer)


def refusal(key, language, source, reason, *tags):
    """不支持、未给全、相互矛盾的数据必须拒绝，而不是制造协议。"""
    return Lesson(key, language, tuple(tags), source, {
        "status": "insufficient", "notes": reason, "template": None,
        "sample_hex": "", "expected": []})


# 教学案例：覆盖传感器领域、长度、端序、负数、浮点、偏移、CRC 和保留字节。
LESSONS = (
    lesson("modbus-zh", "zh", "双通道气压温度模块", "07 03 04", [("气压", "uint16", "big", 1014, .1, 0, "kPa"), ("温度", "int16", "big", -51, .1, 0, "°C")], crc=True),
    lesson("modbus-en", "en", "Liquid level and temperature", "08 04 04", [("Level", "uint16", "big", 192, .1, 0, "cm"), ("Temperature", "int16", "big", -87, .1, 0, "°C")], crc=True),
    lesson("temperature-en", "en", "Thermometer", "A1", [("Temperature", "int16", "big", -125, .1, 0, "°C")]),
    lesson("pressure-zh", "zh", "压力电流模块", "C7", [("压力", "uint16", "big", 825, .1, 0, "kPa"), ("电流", "int16", "little", -1200, .001, 0, "A")]),
    lesson("temperature-zh", "zh", "温度采集器", "AC 12", [("温度", "int16", "big", -86, .1, 0, "°C")], crc=True),
    lesson("optical-en", "en", "Optical intensity", "A2 77", [("Intensity", "uint32", "little", 34000, .01, 0, "lx")], crc=True),
    lesson("gas-zh", "zh", "气体浓度模块", "F3 01", [("浓度", "uint16", "big", 456, .5, 0, "ppm")], crc=True, one_based=True),
    lesson("acceleration-en", "en", "Accelerometer", "A4", [("Acceleration X", "int16", "little", -320, .01, 0, "m/s²"), ("Acceleration Y", "int16", "little", 405, .01, 0, "m/s²")]),
    lesson("float-zh", "zh", "电压采集模块", "A5", [("电压", "float32", "little", 2.5, 1, 0, "V")]),
    lesson("power-en", "en", "Power monitor", "A6 11", [("Power", "float32", "big", 12.5, 1, 0, "W"), ("Energy", "float64", "little", 120.25, 1, 0, "Wh")], crc=True),
    lesson("offset-zh", "zh", "位移校准模块", "A7", [("位移", "int32", "little", 2500, .01, -12, "mm")], pad=1, one_based=True),
    lesson("humidity-en", "en", "Humidity probe", "A8", [("Humidity", "uint8", "big", 70, 1, 0, "%"), ("Temperature", "int8", "big", -5, 1, 0, "°C")]),
    lesson("flow-en", "en", "Flow meter", "A9", [("Flow", "uint16", "little", 234, .25, 1.5, "L/min")], sample=False),
    lesson("magnetic-zh", "zh", "磁场测量仪", "BA 10", [("磁感应强度", "float64", "big", -.125, 1, 0, "T")], sample=False),
    lesson("force-en", "en", "Load cell", "B2 34", [("Force", "int32", "big", -23400, .001, 2, "N")], pad=2, one_based=True),
    lesson("rpm-zh", "zh", "转速与方向传感器", "B3", [("转速", "uint32", "big", 3600, 1, 0, "rpm"), ("方向", "int8", "little", -1, 1, 0, "")], crc=True),
    refusal("no-checksum-en", "en", "Fixed 3 byte response AA; speed uint16 big-endian starts at zero-based byte 1, scale 1 rpm. Checksum setting not documented.", "Checksum policy must be explicit.", "missing"),
    refusal("no-sign-zh", "zh", "帧头 F1，固定3字节，无校验。第1至2字节为温度，倍率0.1，单位°C。未说明有符号还是无符号、端序未知。", "Signedness and byte order are missing.", "missing"),
    refusal("ascii-en", "en", "ASCII response: T=23.5,H=55 followed by CR LF; length variable.", "ASCII and variable length are unsupported.", "ascii", "variable"),
    refusal("ascii-zh", "zh", "输出 ASCII 文本 T=23.5，换行结尾，每次长度不固定。", "ASCII and variable length are unsupported.", "ascii", "variable"),
    refusal("bitfield-zh", "zh", "固定2字节，帧头A0，无校验。第1字节低3位表示压力等级，高5位表示状态。", "Packed bitfields are unsupported.", "bitfield"),
    refusal("crc8-zh", "zh", "帧头A0，固定4字节；数据为无符号16位大端整数；末尾CRC-8/MAXIM。", "Unsupported CRC algorithm.", "crc", "checksum"),
    refusal("crc8-en", "en", "Fixed 4 byte reply, header C8, offset 1 uint16 big-endian, final byte XOR checksum.", "Only CRC-16/MODBUS or explicitly no checksum is supported.", "checksum"),
    refusal("mixed-en", "en", "Four-byte float held in swapped 16-bit words, order CDAB; header BB; six-byte response, no CRC.", "Mixed word order is unsupported.", "mixed", "float32"),
    refusal("variable-zh", "zh", "帧头AA，第二字节N为长度，后面N字节数据，长度可以动态变化。", "Variable-length framing is unsupported.", "variable"),
    refusal("conflict-en", "en", "Manual section A: header AA, fixed 5 bytes, no CRC. Section B: same response header BB, fixed 8 bytes, CRC-16/MODBUS. No revision is specified.", "Conflicting response descriptions require a selected revision.", "conflict"),
)


def select_lessons(source):
    """按语言和格式选一个正例和一个拒绝例，限制上下文与模型延时。"""
    lang = "zh" if re.search(r"[\u3400-\u9fff]", source) else "en"
    s = source.casefold()
    aliases = {
        "crc": ("crc", "modbus", "校验"), "uint16": ("uint16", "无符号16"),
        "int16": ("int16", "有符号16"), "uint32": ("uint32", "无符号32"),
        "int32": ("int32", "有符号32"), "float32": ("float32", "单精度", "32-bit float"),
        "float64": ("float64", "双精度", "64-bit float"),
        "big": ("big-endian", "大端"), "little": ("little-endian", "小端"),
        "one_based": ("one-based", "从1开始", "从 1 开始", "第1个字节"),
        "reserved": ("reserved", "padding", "保留"), "ascii": ("ascii",),
        "variable": ("variable", "动态", "不定长", "可变长"),
        "bitfield": ("bitfield", "位域", "低3位", "高5位", "bit0", "bit4"),
        "mixed": ("swapped", "cdab", "混合端序", "字交换"),
        "missing": ("unknown", "not documented", "未知", "未说明"),
        "checksum": ("crc-8", "crc8", "xor", "checksum8"), "conflict": ("conflict", "contradict", "table b", "矛盾"),
    }
    hits = {key for key, words in aliases.items() if any(
        (re.search(r"(?<![a-z0-9])" + re.escape(word) + r"(?![a-z0-9])", s)
         if word in ("int16", "uint16", "int32", "uint32", "float32", "float64") else word in s)
        for word in words)}
    explicit_no_checksum = any(word in s for word in ("no checksum", "no crc", "无校验"))
    if explicit_no_checksum and not any(word in s for word in ("crc-16", "crc16", "modbus", "crc-8", "crc8")):
        hits.discard("crc")
    has_sample = any(word in s for word in ("example response", "响应示例", "参考读数", "参考物理读数"))
    if "crc" in hits and re.search(r"(?<![0-9a-f])[0-9a-f]{2}\s+0[34]\s+[0-9a-f]{2}(?![0-9a-f])", s):
        hits.add("modbus_response")
    # 共同测量类型比端序匹配更重要; 语言匹配优先。
    def score(item):
        return (item.language == lang, sum(8 if tag == "modbus_response" else 3 if tag not in ("big", "little") else 1
                                         for tag in hits.intersection(item.tags)))
    good_candidates = [item for item in LESSONS if item.answer["status"] == "draft"]
    # 保持正例的校验策略一致，减少错误地把无校验协议套成 CRC。
    if explicit_no_checksum and "crc" not in hits:
        good_candidates = [item for item in good_candidates if "crc" not in item.tags]
    elif "crc" in hits and "checksum" not in hits:
        good_candidates = [item for item in good_candidates if "crc" in item.tags]
    if has_sample:
        good_candidates = [item for item in good_candidates if "no_sample" not in item.tags]
    good = max(good_candidates, key=score)
    bad = max((item for item in LESSONS if item.answer["status"] == "insufficient"), key=score)
    return good, bad


def lesson_messages(source):
    """将明确标注的范例放入对话；最后一条用户消息才是待解析手册。"""
    messages = []
    for item in select_lessons(source):
        messages.extend([
            {"role": "user", "content": "Training illustration (not the actual device):\n" + item.manual},
            {"role": "assistant", "content": json.dumps(item.answer, ensure_ascii=False, separators=(",", ":"))},
        ])
    return messages
