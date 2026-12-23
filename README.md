# HexFlow

Decode a sensor's hex dump into readings with units. Describe the fields once in JSON, then use the same template for a single frame or a file of captured HEX chunks.

**Development branch** · Python 3.10+ · PySerial · optional PySide6 / PyQtGraph desktop GUI

The [v0.1.0 CLI preview](https://github.com/FeiyuuuStudio/HexFlow/releases/tag/v0.1.0) remains available as a hardware-free release.

## macOS desktop preview (v0.2.0-rc.12)

The standalone macOS preview packages Python, PySide6, NumPy, SciPy, PySerial,
PyQtGraph and the bundled protocol examples. On the build machine, open
`dist/HexFlow.app` in Finder. No separate Python installation is required
to launch this preview. Keep editable JSON templates and CSV recordings outside
the application bundle.

To build locally on macOS, use an isolated environment:

```bash
python3 -m venv .build-venv
source .build-venv/bin/activate
python -m pip install -r requirements-build.txt
python build_tools/build_macos.py
```

The app is built for the current Mac CPU architecture. Verify the actual
packaged executable (not the source tree) from another working directory:

```bash
QT_QPA_PLATFORM=offscreen ./dist/HexFlow.app/Contents/MacOS/HexFlow --self-test
codesign --verify --deep --strict ./dist/HexFlow.app
```

This is a local, ad-hoc-signed release candidate, not a Developer ID-signed
or Apple-notarized public installer. Public distribution requires release
review, including third-party licensing/notice obligations, platform testing
and appropriate distribution signing. The Windows candidate build recipe is provided below; the Windows executable has not yet been verified.

## Windows x64 candidate (verification pending)

On Windows, use Python 3.13 x64 in a fresh environment:

```powershell
py -3.13 -m venv .build-venv
.\.build-venv\Scripts\python.exe -m pip install -r requirements-dev.txt -r requirements-build.txt
.\.build-venv\Scripts\python.exe -m pytest -q
.\.build-venv\Scripts\python.exe build_tools/build_windows.py
$p = Start-Process -FilePath ".\dist\HexFlow\HexFlow.exe" -ArgumentList "--self-test","--no-splash" -Wait -PassThru
$p.ExitCode
```

A successful self-test exits with code 0. Keep the entire `dist/HexFlow`
folder together; do not distribute only the EXE. The Windows x64 desktop
build workflow performs these steps and uploads a portable ZIP and SHA256
checksum when successful. The Unix PTY sensor simulator is not required on
Windows; use the built-in virtual sensor or `loop://` for hardware-free serial tests. Actual COM-port
hardware, drivers and public distribution signing remain to be verified.

### Windows offline AI candidate (native verification pending)

Run the `Windows x64 desktop build` GitHub Actions workflow manually with
`offline_ai` selected. Leave the draft release tag blank for a test-only run.
It builds the portable app, checks the pinned Qwen model size and SHA-256,
downloads the official llama.cpp b13665 Windows CPU x64 runtime and checks
its release-provided SHA-256, then invokes the **packaged** app's real
`--self-test-offline-ai` demo. The Windows candidate uses CPU-only inference;
no GPU, Python, Ollama or separate model download is required at runtime
if the complete bundle is installed. Available memory and speed vary by device.

On a Windows build machine, the equivalent steps after the lightweight build are:

```powershell
.\.build-venv\Scripts\python.exe build_tools/install_offline_ai_windows.py dist/HexFlow
$p = Start-Process -FilePath ".\dist\HexFlow\HexFlow.exe" -ArgumentList "--no-splash","--self-test-offline-ai" -PassThru -Wait
if ($p.ExitCode -ne 0) { throw "Offline AI self-test failed" }
```

The full ZIP exceeds GitHub's per-release-asset 2 GiB limit. For release
staging only, supply an existing **draft** release tag in the manual
workflow. It creates a ZIP64 archive, checks its integrity, splits it into
1.7 GB parts and uploads the parts and a SHA-256 manifest only to that draft
after the native tests pass. It does not publish the release. No multi-GB
Actions artifact is uploaded for test-only builds. A simple end-user
download/reassembly experience is still to be prepared before public release.

The Windows recipe is a candidate, not proof that the packaged EXE or real
COM hardware works; wait for a successful native runner test and device
testing. The same split helper can prepare the already verified Mac ZIP:
`python build_tools/split_release_archive.py /path/to/full.zip release-parts`.

## ASCII numeric text protocols (desktop preview)

Choose **Demo — ASCII laboratory readings** from Template library, or open
`protocols/example_ascii.json`. In Manual decoder, type one text record
without its line ending, for example `MEAS:23.5,48.6,3.29`. The decoder
appends the configured ending for this manual-only test. Live serial requires
the actual ending on the wire.

In Live serial, **Prepare ASCII demo** sets the template, loopback port, ASCII TX
mode, CRLF ending and example data. Connect and click Send; the loopback
returns the text as if received from a device. Change the numeric values and
send again to test plotting, fitting and CSV recording. This is synthetic
loopback data, not a real sensor.

In Protocols, click **ASCII example** to start an editable text template.
Set the exact optional prefix, separator (comma, semicolon, pipe or TAB),
column count and line ending (LF, CR or CRLF). Field indices start at zero
after removing the prefix. Select integer or float, scale, additive offset
and unit. Save as a new JSON file; applying it never opens or transmits on a
real port automatically. Binary templates remain compatible.

The ASCII receiver accepts variable-length numeric records with an exact
column count; malformed, non-ASCII, non-finite, or overlong lines (over 4096
wire bytes including the terminator) are rejected. The receiver retains split
lines and recovers after the next terminator instead of disconnecting. This
does not implement quoted CSV, key-value parsing, SCPI/NMEA-specific checksums,
or arbitrary text protocols. AI import supports these documented numeric ASCII
records. The earlier CLI is binary-only; use the desktop for ASCII.
Loopback sessions are labelled simulated; raw bytes in CSV remain HEX.

## Length-field binary protocols (desktop preview)

Choose **Demo — length-field binary** in Template library, or open the bundled
`protocols/example_variable.json`. The synthetic demo has header AA 55, a
one-byte unsigned length at zero-based offset 2, and total wire bytes =
length field + 5. Two measurement fields are always present; additional
payload bytes may vary. CRC-16/MODBUS is at the end.

In Live serial click **Prepare length-field demo**, Connect, then Send.
The initial 9-byte frame is `AA 55 04 E8 03 FF 9C 68 F6` (1000 mm,
−10 °C). Replace the transmit text with the 12-byte frame
`AA 55 07 01 04 FF A1 11 22 33 FA 0C` (1025 mm, −9.5 °C) and Send.
Both records can be plotted and recorded in the same session. Loopback is
synthetic; no physical sensor or AI model is needed.

In Protocols click **Length example**, edit the frame header, zero-based
length-field offset, width (1 or 2 unsigned bytes), endian, signed fixed
length adjustment, minimum/maximum total wire bytes (within 4096), CRC option
and idle timeout (100–60000 ms). Offset and length bounds must match the actual
device documentation, and every configured numeric field must fit in the
shortest valid frame. Save a new JSON template before applying it.

The receiver retains split packets and concatenated frames. Impossible
lengths and failed CRCs reject the candidate, advance one byte and find the
next header. An incomplete yet plausible length may block until a configured
period of observed host-side serial inactivity; after this, the incomplete
candidate is discarded and complete candidates behind it are rechecked.
Choose the timeout greater than legitimate inter-byte gaps. This is not a
device timestamp or guaranteed detection of every wire-level gap. Without CRC,
plausible corrupted lengths/data cannot always be distinguished from valid
frames. This implementation does not infer arbitrary framing, variable field
offsets, length values in units other than bytes, or device-specific checksums.
AI import supports this documented length-field layout. The original CLI still
supports fixed binary framing only.

## Desktop GUI

Install the optional desktop dependencies and launch the desktop application:

```bash
python3 -m pip install -r requirements-gui.txt
python3 -m hexflow.gui
```

- **Feiyuuu Studio:** original Yuuu flying-fish mascot, product icon and a short animated startup. Click the opening screen or press Escape to skip it, or launch with `python3 -m hexflow.gui --no-splash`.
- **Language and support:** switch English / 简体中文 with the sidebar language button; the choice is remembered on restart. Device-defined field names, units, raw data and original diagnostic details stay unchanged. The About / Support action credits Feiyuuu and links to the [studio website](https://feiyuuu-studio.pages.dev/#support). Support is optional; no payment link is active.
- **Workspace:** switch between the five pages using the sidebar. Choose a dark or light theme without interrupting an active connection or clearing a plot or analysis snapshot. The desktop starts in dark mode. Drag the live-page divider to resize the settings and monitoring columns.
- **Manual decoder:** choose a built-in profile from Template library, or open a JSON protocol; enter one HEX frame and click Decode. Full framing templates configure CRC automatically.
- **Live serial:** select or enter the serial port, configure the communication and fixed-length framing settings, then click Connect. The table displays the most recent valid readings; the bounded raw log shows received byte chunks.
- **Plots:** select any decoded field and choose points, connecting lines, or both. Enter a positive symmetric uncertainty in the field's unit and click Apply to show error bars; clear the input and apply to remove them. Uncertainty is supplied by the user, not estimated by HexFlow. The most recent 1,000 accepted frames are retained in memory. The horizontal axis uses host reception time; frames received in the same chunk can share a time. Disconnecting retains the plot, while a new connection resets the history. Connecting lines are not model fits.
- **Serial commands and CSV:** the live page sends exact HEX bytes, ASCII commands with optional LF/CR/CRLF, or a binary file up to 1,024 bytes. No checksum is automatically appended. RX traffic can be shown as HEX or escaped ASCII. Use Record CSV to stream accepted frames from that moment until Stop recording or disconnect, without the plot-history limit. Export recent CSV saves the last 1,000 accepted frames from the current/last connection. Records include host elapsed seconds, complete raw wire HEX, and dynamic field/unit columns. Files use UTF-8 with BOM and are never overwritten; select a new filename.
- **Analysis:** capture a snapshot of the current live plot or load one of the synthetic demo signals. Choose a field, model, and automatic/reference mode; enter optional starting parameters or required reference parameters as comma-separated values. Error bars and a threshold multiplier flag deviations without removing samples. The fit runs in a background worker and displays the model curve, residuals, R², RMSE and in-range model features. Captures remain stable while the live monitor continues receiving. Demo data are explicitly synthetic and do not enter live acquisition.
- **Protocols:** create, open and save JSON templates with editable fields, byte offsets, types, endianness, scale, additive value offset and units. Field width is derived from the numeric type. Optional fixed-length framing saves the header, total wire length and CRC-16/MODBUS setting. Validate a sample HEX frame before saving, then click Use saved template to apply it to both decoders while disconnected. Live framing settings can still be adjusted before connection. Optional serial parameters and an explicitly documented, CRC-verified Modbus read request can also be saved. Applying a template prepares the settings and request; it never connects or sends automatically. Existing fields-only templates remain supported. The editor writes the documented canonical template keys.


### AI protocol import (local preview)

In **Protocols → AI import**, open a text-layer PDF, a UTF-8 TXT/MD document,
or paste the relevant response/register section. English and Chinese synthetic manuals and a manufacturer-derived Modbus excerpt
are included as hardware-free demos, alongside ASCII and length-field manuals.

Two desktop editions are planned:

- **Full Offline AI (Apple Silicon preview):** includes Qwen 2.5 7B Q4_K_M
  (4.68 GB model) and an application-owned llama.cpp runtime. No separate
  Ollama installation, model download, account or API key is required.
  The model loads when needed and the child process exits after generation.
  It uses an authenticated temporary loopback-only port, with CPU fallback
  if GPU startup fails. CPU inference can take several minutes; allow enough
  storage and available memory. The source tree does not contain the weights.
- **Lightweight:** all non-AI features work without Ollama. For AI import only,
  install [Ollama](https://ollama.com/download), start it, and download
  one supported model using `ollama pull qwen2.5:7b` (or
  `ollama pull qwen2.5:3b`). HexFlow calls the local service at
  `127.0.0.1:11434`. There is no cloud fallback.

Both editions retain the same validation and review requirements. To build
the full macOS preview on an Apple Silicon build machine that already has
the pinned official Ollama runtime and model, stage a copy of the built
app, then run:

```bash
python build_tools/install_offline_ai_macos.py /path/to/staged/HexFlow.app
```

Re-sign the staged bundle after adding the assets. Verify actual offline
AI generation with the packaged executable:

```bash
QT_QPA_PLATFORM=offscreen /path/to/staged/HexFlow.app/Contents/MacOS/HexFlow --self-test-offline-ai
```

The pinned model SHA-256 is checked while packaging; upstream license,
runtime notices and provenance are included in the app. The AI engine and
model are not included in Git. A Windows packaging recipe is available; native Windows execution and physical
hardware validation remain pending. Public distribution needs licensing
and platform-signing review.

Choose **Auto detect** or explicitly select Fixed binary, ASCII numeric lines,
or Length-field binary. Click **Generate JSON draft** for one documented
response profile. The importer checks the schema, byte or column ranges,
supported numeric types, framing and CRC configuration. It locates the response sample in the document and
decodes it locally, comparing extracted reference readings when provided.
Matching readings are a consistency check, not proof of correctness. Review
the framing, field evidence and actual values, acknowledge the review, load
the draft into the editor, then save a JSON file and apply it to the decoders.
The importer also extracts explicitly documented serial settings and complete
Modbus function 03/04 read requests when unambiguous. It independently verifies
the read request CRC, address, function, and expected response length. Missing
or ambiguous settings and requests require manual review; no command is invented.
Nothing is executed, transmitted to a device, or automatically saved by AI.

The importer supports explicitly documented fixed binary and length-field binary
responses with no checksum or trailing CRC-16/MODBUS, and numeric ASCII lines
with a documented delimiter, prefix, column count, line ending and no checksum.
Length-field imports require explicit wire-length bounds and a fixed byte adjustment.
It does not synthesize queries, poll automatically, interpret arbitrary variable
layouts, mixed word-order registers, bitfields, custom checksums, or infer a
physical protocol from raw bytes alone. Auto detection is heuristic; select a
single response section and override the mode when necessary. Missing
protocol facts or a failed documented-sample check block draft loading. PDF
scans need text extraction/OCR outside HexFlow; review tables and extracted
text before generating. Limit the source to 10,000 characters (select the
relevant manual section). Documents are not sent to any cloud API by HexFlow.
### Local protocol lessons and independent evaluation

HexFlow includes 26 synthetic English and Simplified Chinese teaching examples,
covering all supported numeric types, byte orders, one-based and zero-based
positions, scaling, calibration offsets, reserved bytes, CRC-16/MODBUS, and
cases that must be refused. For fixed-binary imports, HexFlow selects a matching positive
example and a refusal example; the two new modes each use a separate illustrative example; only the current user manual supplies actual
device facts. This is in-context learning, not fine-tuning: the Qwen model
weights are not modified, and no user documents are retained as training data.
An explicitly unsupported checksum with no documented supported alternative, or a packed bitfield range, is rejected before inference. Select a whole-byte measurement response from the manual. A field-overlap error triggers at most one structural correction; missing
information and failed documented-sample checks are never bypassed. The Chinese
demo can be loaded separately from the English demo.

The reference examples and 14 independent synthetic benchmark cases are tested
without requiring Ollama. To measure actual local-model extraction on the held-out
cases (may take several minutes), run:

```bash
python -m examples.ai_protocol_benchmark
```

The benchmark compares complete frame settings, measurement fields, decoded
values, source evidence and appropriate refusals. A successful result is not
proof of arbitrary-protocol support or physical hardware compatibility.
On 22 December 2026, local qwen2.5:7b passed 11/14 initial cases; after
targeted normalization and deterministic unsupported-format checks, the three
failed cases passed rechecks (combined 14/14, including two pre-inference
refusals). See the [recorded results](examples/ai_protocol_benchmark_results.json)
for individual outcomes and limits.
On 23 December 2026, qwen2.5:7b generated usable drafts for the bundled ASCII
and length-field examples after adding mode-specific examples; both decoded all
documented reference measurements. This is a smoke check, not a broad evaluation
of those new modes. Physical sensor and Windows runtime validation remain pending.



### Where to obtain a sensor protocol

Start with the exact manufacturer/model and firmware version. Find its serial
communication manual or Modbus register map, including interface, serial
settings, request/response layout, byte order, signedness, scale, unit and
checksum. If the vendor does not publish these, ask the seller or manufacturer.
A raw byte capture alone does not establish the physical meaning of bytes.
In HexFlow, select a matching bundled profile, import a compatible JSON, or use
Protocols to enter documented rules and validate a known response before saving.

**First manufacturer-documented profile: DFRobot SEN0600.** The
[manufacturer's communication manual](https://wiki.dfrobot.com/sen0600/docs/19789)
documents the default 9600 8N1 connection and an address-1 read of registers 0–1.
Select the SEN0600 entry from Template library. Its manual-decoder sample
`01 03 04 01 E6 FF 9F 1B A0` gives 48.6% soil moisture and −9.7 °C.
In Live serial, the template configures a nine-byte response, header
`01 03 04`, CRC-16/MODBUS and default serial settings. The read request
`01 03 00 00 00 02 C4 0B` is prepared in the HEX transmit field but is
sent only by explicit user action after connecting to the correct adapter.
Use the vendor's electrical connection instructions. This is a specific read
response profile, not automatic Modbus discovery, automatic polling, or
support for every register/address. Adjust the profile and request if your device
configuration differs. The documented bytes are tested in software, but physical
SEN0600 hardware has not been tested.

### Request/response simulation without hardware

In Live serial, click **Prepare virtual demo**, **Connect**, then **Send**.
The built-in `demo://sen0600` port simulates a sensor only after it receives
the exact supported query at 9600 8N1. The first response decodes to 48.6%
and −9.7 °C; subsequent queries return slowly changing synthetic readings.
Use the plots and CSV recording as with a physical connection, but keep
simulation and real measurements separate. No external serial port or Ollama
is required for this demo. To test an AI-generated SEN0600 template instead,
apply that saved template, select the demo port directly, connect and send.

For a separate macOS/Linux PTY-based request/response simulation, run
`python3 -m examples.virtual_modbus_sensor` and select its printed port
instead of the demo port. These tests verify software handling, not electrical
compatibility or real sensor accuracy.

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
