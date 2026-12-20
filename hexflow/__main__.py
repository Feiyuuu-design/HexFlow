"""Run a demonstration using a fictional sensor's protocol."""

import argparse

from hexflow.parser import FieldSpec, decode_frame, parse_hex

# This is a synthetic protocol, not a real or proprietary device protocol.
DEMO_FIELDS = [
    FieldSpec("Distance", 2, "uint16", unit="mm"),
    FieldSpec("Temperature", 4, "int8", unit="°C"),
]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "hex_data", nargs="?", default="AA 01 00 FA 19",
        help="Complete binary frame written as hexadecimal text",
    )
    args = parser.parse_args()
    try:
        frame = parse_hex(args.hex_data)
        # The fictional demo uses a five-byte packet with a fixed header.
        if len(frame) != 5 or frame[0] != 0xAA:
            raise ValueError("Demo expects five bytes starting with AA")
        values = decode_frame(frame, DEMO_FIELDS)
    except ValueError as error:
        parser.error(str(error))

    print(f"Raw frame: {frame.hex(' ').upper()}")
    for field in DEMO_FIELDS:
        print(f"{field.name}: {values[field.name]} {field.unit}".rstrip())


if __name__ == "__main__":
    main()
