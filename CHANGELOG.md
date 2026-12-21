# HexFlow release notes

## Unreleased

- Add live serial command transmission in HEX, ASCII and bounded binary-file modes, escaped ASCII reception display, continuous CSV recording and recent-frame export with dynamic field columns and raw wire bytes.

- Add a visual protocol editor with canonical JSON save/load, numeric field validation, optional fixed-length framing metadata, HEX test-frame decoding and safe application of saved templates to the desktop decoders.

- Add a desktop Analysis workspace with live snapshots, isolated synthetic demos, background fitting, reference models, residual plots, uncertainty-bound highlights and model-derived characteristic points.

- Add a selectable mathematical model registry with quadratic, exponential growth/decay, Gaussian and sinusoidal fitting; support fixed reference parameters, automatic or manual initial guesses and shared fit diagnostics. Add a synthetic noisy-data demonstration.

- Add an independent linear fitting and reference-model evaluation engine with R², RMSE, residuals and configurable uncertainty-bound flags. Include a hardware-free example and automated tests. Desktop fitting controls are not yet included.

- Add live plots with selectable fields, visible sample markers, display modes, bounded histories and optional user-supplied symmetric error bars. Reception times are host-side, not device timestamps.

- Add an optional PySide6 desktop interface for manual HEX decoding and live serial monitoring.
- Add serial settings, JSON import, latest readings, bounded raw reception log and automated GUI tests.

- Add configurable PySerial connections and serial port discovery.
- Add continuous binary serial decoding with reusable protocol templates and optional CRC-16/MODBUS.
- Add a Unix virtual sensor and automated live CLI integration tests. Hardware compatibility remains unverified.

## v0.1.0 — CLI preview

Decode fixed-layout sensor frames from HEX text using JSON field templates. The included example combines a little-endian distance, a signed temperature and a scaled voltage.

- Read one frame or replay a capture through standard input.
- Recover frame boundaries across split reads and skip noise using a fixed header and wire length.
- Enable CRC-16/MODBUS to reject damaged candidates and resume searching one byte later.
- Reproduce a recovery case with the sample capture and run the hardware-free test suite.

### Scope

This preview runs from source with Python 3.10+. It has been tested with simulated data. Hardware compatibility, live serial I/O and a desktop interface remain future work.
