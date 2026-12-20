# HexFlow

Universal Serial Protocol Analyzer — a hardware-independent Python project for
decoding configurable binary device protocols into meaningful physical values.

## Status

Day 1 prototype (towards v0.1). HexFlow currently decodes complete frames from
manual hexadecimal input. Serial I/O, stream framing, checksums, CRC, templates,
visualisation and GUI are planned future work, not implemented features.

## Getting started

Python 3.10+ is required. For a fresh environment:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-dev.txt
python -m hexflow
python -m pytest -q
```

Try a different input:

```bash
python -m hexflow "AA 01 01 F4 FB"
```

Expected result:

```text
Raw frame: AA 01 01 F4 FB
Distance: 500 mm
Temperature: -5 °C
```

## How decoding works

A field specifies its name, zero-based byte offset, binary type, byte order,
scale, additive offset and unit. Field width is inferred from the binary type.

```python
from hexflow.parser import FieldSpec, decode_frame, parse_hex

frame = parse_hex("AA 01 00 FA 19")
fields = [
    FieldSpec("Distance", 2, "uint16", unit="mm"),
    FieldSpec("Temperature", 4, "int8", unit="°C"),
]
print(decode_frame(frame, fields))
# {'Distance': 250, 'Temperature': 25}
```

The conversion is `physical_value = raw_value * scale + value_offset`.

This sample defines a fictional sensor protocol; HexFlow does not infer
meaning from unknown byte streams.

## Roadmap

- v0.1: Manual hexadecimal input and basic decoding
- v0.2: Editable protocol fields and conversions
- v0.3: Serial communication
- v0.4: Stream framing, integrity checks and CRC
- v0.5: Live plotting
- v0.6: Templates and CSV export
- v1.0: Cross-platform desktop application

No proprietary device code or protocols are included.
