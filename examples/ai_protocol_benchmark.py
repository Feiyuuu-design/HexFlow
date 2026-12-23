"""Held-out, hardware-free local-model evaluation (not training examples).

Run: python -m examples.ai_protocol_benchmark
Optional: --limit N / --case KEY / --model qwen2.5:3b
"""
import argparse
import json
import math
import re
import time

from hexflow.protocol_examples import lesson, refusal
from hexflow.protocol_import import generate_draft, MODELS


# These inputs are never passed as demonstration examples to the model.
CASES = (
    lesson("zh-basic", "zh", "模拟压力电流传感器", "B0", [("压力", "uint16", "big", 1000, .1, 0, "kPa"), ("电流", "int16", "little", 2500, .001, 0, "A")]),
    lesson("en-crc", "en", "Air flow and temperature", "01 04 04", [("Flow", "uint16", "big", 375, .01, 0, "L/s"), ("Temperature", "int16", "big", -124, .1, 0, "°C")], crc=True),
    refusal("zh-unknown", "zh", "帧头 A1，固定 3 字节，无校验。温度为第1至2字节，倍率0.1，单位°C。未说明字节序、整数类型和下标起点。", "Missing required rules."),
    lesson("zh-float", "zh", "光谱强度仪", "D1 77", [("光强", "float32", "little", 4.25, 2, -1, "mW")], pad=1, one_based=True),
    refusal("en-ascii", "en", "Device sends variable-length ASCII lines like RPM=1000, followed by CR LF. There is no fixed binary header.", "Unsupported ASCII framing."),
    lesson("en-int32", "en", "Strain gauge", "D2", [("Strain", "int32", "little", -54200, .001, 1.25, "µε")], one_based=True),
    lesson("zh-crc", "zh", "溶解氧与水温模块", "02 03 04", [("溶解氧", "uint16", "big", 860, .01, 0, "mg/L"), ("水温", "int16", "big", -37, .1, 0, "°C")], crc=True),
    lesson("en-float64", "en", "Energy measurement", "D3 22", [("Energy", "float64", "little", 103.125, 1, 0, "J"), ("Power", "float32", "big", 6.5, 1, 0, "W")], crc=True),
    refusal("en-crc8", "en", "Header CC, exactly four bytes; byte offsets from zero; distance uint16 big-endian at offsets 1–2, scale 1 mm; final byte CRC-8/MAXIM.", "Unsupported CRC."),
    lesson("zh-offset", "zh", "绝对温度采集", "D4", [("温度", "uint16", "little", 3000, .1, -273.15, "°C")], one_based=True, sample=False),
    refusal("zh-bitfield", "zh", "固定2字节帧，帧头F2，无校验。第1字节的bit0至bit3为压力编号，bit4至bit7为故障码。", "Unsupported packed fields."),
    lesson("en-int8", "en", "Motor encoder", "D5", [("Direction", "int8", "big", -1, 1, 0, ""), ("Duty", "uint8", "little", 125, .5, 0, "%")]),
    refusal("en-contradiction", "en", "For the same device revision, table A says zero-based offset 1 is signed int16 big-endian, table B says that exact field is unsigned little-endian. Header D6, three bytes, no checksum.", "Contradictory types."),
    refusal("zh-variable", "zh", "帧头D7，第二字节N表示后续数据长度，每次帧总长度随N改变；无校验。", "Variable-length frame."),
)


def normalize_name(name):
    return re.sub(r"[\s_-]+", "", name.casefold())


def judge(example, draft):
    """独立评估完整模板而不仅是模型声称的参考值。"""
    truth = example.answer
    if truth["status"] == "insufficient":
        return draft.blocked and draft.template is None, "refusal expected"
    if draft.blocked or draft.template is None:
        return False, "blocked or missing template: " + draft.notes
    actual = draft.template
    frame = truth["template"]["framing"]
    if (actual.framing.header != bytes.fromhex(frame["header"])
            or actual.framing.frame_length != frame["frame_length"]
            or actual.framing.crc16 != frame["crc16"]):
        return False, "incorrect framing"
    fields = {normalize_name(f.name): f for f in actual.fields}
    if len(fields) != len(truth["template"]["fields"]):
        return False, "incorrect field count"
    for spec in truth["template"]["fields"]:
        field = fields.get(normalize_name(spec["name"]))
        if field is None:
            return False, "missing/renamed field: " + spec["name"]
        for key in ("byte_offset", "data_type", "endian", "unit", "scale", "value_offset"):
            # For one-byte values byte order has no numerical effect.
            if key == "endian" and spec["data_type"] in ("int8", "uint8"):
                continue
            got, want = getattr(field, key), spec[key]
            equal = math.isclose(got, want, rel_tol=1e-9, abs_tol=1e-12) if key in ("scale", "value_offset") else got == want
            if not equal:
                return False, f"incorrect {key} for {field.name}: {got!r} vs {want!r}"
    if truth["sample_hex"]:
        if not draft.sample_hex or bytes.fromhex(draft.sample_hex) != bytes.fromhex(truth["sample_hex"]):
            return False, "incorrect or missing source sample"
        actual_values = {normalize_name(k): v for k, v in draft.decoded}
        for expected in truth["expected"]:
            value = actual_values.get(normalize_name(expected["field"]))
            if value is None or not math.isclose(value, expected["value"], rel_tol=1e-7, abs_tol=1e-8):
                return False, "independent decoding mismatch"
        if len(draft.matched) != len(truth["expected"]):
            return False, "incomplete documented reference extraction"
    if any("quotation" in warning for warning in draft.warnings):
        return False, "source evidence mismatch"
    return True, "correct draft"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", choices=MODELS, default=MODELS[0])
    parser.add_argument("--limit", type=int)
    parser.add_argument("--case", action="append", choices=[x.key for x in CASES])
    args = parser.parse_args()
    cases = [x for x in CASES if not args.case or x.key in args.case]
    if args.limit:
        cases = cases[:args.limit]
    results = []
    for case in cases:
        start = time.monotonic()
        try:
            draft = generate_draft(case.manual, args.model)
            ok, detail = judge(case, draft)
            warnings = list(draft.warnings)
        except (ValueError, OSError) as error:
            ok, detail, warnings = False, str(error), []
        result = {"case": case.key, "passed": ok, "detail": detail,
                  "warnings": warnings, "seconds": round(time.monotonic() - start, 1)}
        results.append(result)
        print(json.dumps(result, ensure_ascii=False), flush=True)
    print(f"Passed {sum(x['passed'] for x in results)}/{len(results)} local importer cases (model inference or deterministic refusal)", flush=True)
    return int(not all(x["passed"] for x in results))


if __name__ == "__main__":
    raise SystemExit(main())
