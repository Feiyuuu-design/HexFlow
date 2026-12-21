# HexFlow

Decode a sensor's hex dump into readings with units. Describe the fields once in JSON, then use the same template for a single frame or a file of captured HEX chunks.

**Development branch** · Python 3.10+ · PySerial · optional PySide6 / PyQtGraph desktop GUI

The [v0.1.0 CLI preview](https://github.com/Feiyuuu-design/HexFlow/releases/tag/v0.1.0) remains available as a hardware-free release.

## Desktop GUI

Install the optional desktop dependencies and launch the desktop application:

```bash
python3 -m pip install -r requirements-gui.txt
python3 -m hexflow.gui
```

- **Manual decoder:** select a JSON protocol, enter one HEX frame, optionally enable CRC, and click Decode.
- **Live serial:** select or enter the serial port, configure the communication and fixed-length framing settings, then click Connect. The table displays the most recent valid readings; the bounded raw log shows received byte chunks.
- **Plots:** select any decoded field and choose points, connecting lines, or both. Enter a positive symmetric uncertainty in the field's unit and click Apply to show error bars; clear the input and apply to remove them. Uncertainty is supplied by the user, not estimated by HexFlow. The most recent 1,000 accepted frames are retained in memory. The horizontal axis uses host reception time; frames received in the same chunk can share a time. Disconnecting retains the plot, while a new connection resets the history. Connecting lines are not model fits.
- **Serial commands and CSV:** the live page sends exact HEX bytes, ASCII commands with optional LF/CR/CRLF, or a binary file up to 1,024 bytes. No checksum is automatically appended. RX traffic can be shown as HEX or escaped ASCII. Use Record CSV to stream accepted frames from that moment until Stop recording or disconnect, without the plot-history limit. Export recent CSV saves the last 1,000 accepted frames from the current/last connection. Records include host elapsed seconds, complete raw wire HEX, and dynamic field/unit columns. Files use UTF-8 with BOM and are never overwritten; select a new filename.
- **Analysis:** capture a snapshot of the current live plot or load one of the synthetic demo signals. Choose a field, model, and automatic/reference mode; enter optional starting parameters or required reference parameters as comma-separated values. Error bars and a threshold multiplier flag deviations without removing samples. The fit runs in a background worker and displays the model curve, residuals, R², RMSE and in-range model features. Captures remain stable while the live monitor continues receiving. Demo data are explicitly synthetic and do not enter live acquisition.
- **Protocols:** create, open and save JSON templates with editable fields, byte offsets, types, endianness, scale, additive value offset and units. Field width is derived from the numeric type. Optional fixed-length framing saves the header, total wire length and CRC-16/MODBUS setting. Validate a sample HEX frame before saving, then click Use saved template to apply it to both decoders while disconnected. Live framing settings can still be adjusted before connection. Existing fields-only templates remain supported. The editor writes the documented canonical template keys.
- To try live reception without hardware on macOS or Linux, run `python3 -m examples.virtual_sensor` in a second terminal. Enter its printed port in the GUI and connect before pressing Enter in the sensor terminal. Use the example template, header `AA 02`, total length 10, and CRC-16/MODBUS enabled. Disconnect the GUI before closing the virtual sensor.

To verify that field names and units follow the selected device rather than
being hard-coded, open `protocols/example_pressure_current.json` in Live
serial while disconnected. Enter `loop://` as the port, connect, and send
`B0 03 E8 C4 09` in HEX mode. The fictional five-byte frame returns Pressure
100 kPa and Current 2.5 A. The template automatically sets header B0, total
length 5 and disables CRC. Try recording before sending and capture the
live snapshot in Analysis; only the new fields will appear. This loopback
test does not use a physical sensor.

Actual hardware compatibility and Windows desktop behavior remain unverified.

## Model fitting engine (development preview)

The independent NumPy-based fitting module can evaluate a fixed reference line
or compute an unweighted least-squares line. The model diagnostics also accept
predictions from other functions. Try the hardware-free example:

```bash
python3 -m pip install -r requirements-analysis.txt
python3 -m examples.fit_demo
```

The example compares the fixed model y = x and an automatically fitted line
using the same four samples. R² is a model fit score, not measurement accuracy.
Negative scores remain negative; constant observations have undefined R².
RMSE uses the same units as the measured field. User-supplied symmetric error
bounds flag deviations without deleting samples or changing the fit. No
uncertainty is assumed when none is supplied. The Analysis tab exposes these models for captured live data or synthetic demos.

The model registry in `hexflow.models` supports linear and quadratic models,
exponential growth and decay, Gaussian peaks/dips, and sinusoidal signals.
Automatic fitting and evaluation of fixed reference parameters use the same
diagnostic metrics. Try the noisy synthetic data example:

```bash
python3 -m examples.model_demo
```

The nonlinear optimizer requires initial parameters; the engine estimates
several candidates automatically, or accepts explicit initial parameters.
Automatic nonlinear and quadratic fits use `t = x - origin`, where origin
is the smallest x value. The output includes the origin. Fixed reference
models default to origin zero. Exponential auto-fits require a time constant
greater than or equal to the observed span divided by 100. Sine initialization
searches a finite heuristic frequency range and accepts explicit starting
parameters. A converged result is not proof of a unique or physically correct
model. Fits are unweighted and never delete flagged measurements.

## Try a sensor reading

Run these commands from the project root with a Python 3.10+ interpreter. The examples use a fictional device and require no hardware.

```bash
python3 -m hexflow --protocol protocols/example_sensor.json "AA 02 E8 03 FF 9C 0B B8"
```

```text
Raw: AA 02 E8 03 FF 9C 0B B8
Distance: 1000 mm
Temperature: -10.0 °C
Voltage: 3.0 V
```

The [example template](protocols/example_sensor.json) describes three fields. Offsets start at zero and include the header.

| Bytes | HEX | Interpretation | Reading |
| --- | --- | --- | --- |
| 0–1 | AA 02 | Fixed header for stream detection | — |
| 2–3 | E8 03 | Little-endian uint16 | 1000 mm |
| 4–5 | FF 9C | Big-endian int16 × 0.1 | −10.0 °C |
| 6–7 | 0B B8 | Big-endian uint16 × 0.001 | 3.0 V |

Run `python3 -m hexflow --help` for options. With no arguments, HexFlow runs a separate five-byte demo.

## Check a frame with CRC

```bash
python3 -m hexflow --protocol protocols/example_sensor.json --crc16 "AA 02 E8 03 FF 9C 0B B8 4D 9C"
```

Use `--crc16` when the sender appends CRC-16/MODBUS over all preceding bytes, low byte first. HexFlow verifies and removes the two checksum bytes before decoding. Changing `E8` to `E9` while keeping `4D 9C` produces a CRC error. This option implements the checksum algorithm only.

## Recover frames from a capture

```bash
python3 -m hexflow --stream --protocol protocols/example_sensor.json \
  --header "AA 02" --frame-length 10 --crc16 < examples/noisy_stream.hex
```

The [sample capture](examples/noisy_stream.hex) starts with two noise bytes, splits a header across lines and contains a damaged frame between two good frames. Expect distances of **1000 mm** and **1025 mm**. The summary goes to standard error.

```text
Accepted: 2 | Rejected: 1 | Discarded bytes: 12 | Pending bytes: 0
```

- Supply plain HEX text on standard input. Each line can hold a partial frame or multiple frames. Keep the two digits of each byte together.
- Set `--frame-length` to the total wire length, including the header and any CRC. The example uses 8 bytes without CRC or 10 with CRC.
- HexFlow searches for the header, waits for a complete candidate and checks the optional CRC. On failure it advances one byte and searches again, preserving possible overlapping headers.
- Rejected counts failed candidates. Discarded counts skipped bytes, including rejected data. Pending counts bytes left in the buffer at end of input.

| Exit code | Meaning |
| --- | --- |
| 0 | A single frame decoded, or a stream yielded at least one frame with no pending bytes. Check the summary for recoverable errors. |
| 1 | No stream frame was accepted, or bytes remain buffered at end of input. |
| 2 | Argument or input error, including a failed single-frame CRC. |

## Listen to a serial device

Install the live serial dependency in your Python environment:

```bash
python3 -m pip install -r requirements.txt
```

For a hardware-free two-terminal demonstration on macOS or Linux, start the fictional sensor from the project root:

```bash
python3 -m examples.virtual_sensor
```

In a second terminal, use the exact virtual port printed by that sensor (replace the example port below):

```bash
python3 -m hexflow.live --port /dev/ttys002 --baudrate 115200 \
  --protocol protocols/example_sensor.json --header "AA 02" \
  --frame-length 10 --crc16
```

Once the listener reports a connection, press Enter in the sensor terminal to send five frames. Stop the listener with Ctrl+C before closing the virtual sensor. For a physical sensor, use its actual serial device and documented framing and communication settings. Run `python3 -m hexflow.live --help` for all supported options.

The two-terminal demonstration uses a Unix pseudo-terminal. Actual hardware and Windows serial compatibility have not yet been validated.

## Describe another device

Copy the example template and edit its nonempty `fields` array using the device manual. Each field uses `physical_value = raw_value × scale + value_offset`.

| Key | Value |
| --- | --- |
| `name` | Required unique, nonempty string |
| `byte_offset` | Required zero-based starting byte |
| `data_type` | Required. Choose `uint8`, `int8`, `uint16`, `int16`, `uint32`, `int32`, `float32` or `float64`. The type determines width. |
| `endian` | `big` (default) or `little` |
| `scale`, `value_offset` | Numeric multiplier and additive offset, defaulting to 1 and 0 |
| `unit` | Optional display label |

An optional framing block can be added alongside the existing `name` and
`fields` keys, for example:

```json
"framing": {
    "header": "AA 02",
    "frame_length": 10,
    "crc16": true
}
```

This is a fragment of a template, not a complete JSON file. Only fixed-length
header-based framing and the optional CRC-16/MODBUS algorithm are supported
here. Byte widths are derived from the field type; arbitrary field overlaps
are allowed for devices with alternate interpretations of the same bytes.
A template can optionally contain a framing object. The desktop manual decoder enforces those settings and the live GUI pre-fills them. The CLI continues to take stream header, length and CRC settings as command-line options. In single-frame mode with a custom template, the caller supplies the frame boundary. Verify the layout against a known measurement, as a wrong byte order can still produce a plausible value.

## Development

In an activated Python environment, install the runtime and test dependencies and run the suite.

```bash
python3 -m pip install -r requirements-dev.txt
python3 -m pytest -q
```

Install `requirements-gui.txt` as well to run the optional GUI tests. The Qt tests use the offscreen platform by default and are skipped when PySide6 or PyQtGraph is unavailable.

The [simulator](hexflow/simulator.py) generates synthetic frames for repeatable tests. The original CLI consumes HEX text; the separate live CLI reads binary bytes from a serial connection. Variable-length framing and further hardware validation remain future work. See [release notes](CHANGELOG.md).
