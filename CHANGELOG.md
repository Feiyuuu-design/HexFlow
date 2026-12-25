# 0.2.0-beta.3 — candidate

- Add a dedicated scrollable, bilingual update announcement panel. The installed version shows bundled notes; after an explicit check, show the verified available release's notes as plain text.
- Provide explicit Download update, Install and restart, and Not now actions; no automatic download or installation.
- Build matching program-only and full offline AI editions from the same source revision. Existing installations continue using program-only updates and retain the model.

# 0.2.0-beta.2

- AI fixed-frame importer now recognises explicit CRC low/high placeholders in an original format-only example and leaves the draft sample-unverified. Genuine truncated, corrupted or fabricated samples are still rejected. CRC decoding remains enabled.
- Distinguishes an absent reference reading from a decoded mismatch; makes original-source quotation warnings bilingual and clearer; requests exact verbatim framing evidence instead of paraphrases.
- Adds user-initiated software updates, using only the official versioned GitHub program ZIP and the API-provided SHA-256. Offline model files do not need to be downloaded again. A previous-version backup is retained; do not delete it before testing.
- Existing beta.1 users must once run the new lightweight package from a separate folder, then use Software updates → Upgrade an existing installation. Close the old program first. Later updates can be downloaded and installed within the software.
- Windows native migration test and real bundled inference remain release gates; original beta.1 packages stay available until the beta.2 candidates are verified.
- Update integrity uses HTTPS and GitHub SHA-256, not independent publisher signing. Mac build is ad-hoc signed and not notarized; Windows is not Authenticode-signed. Do not disable OS security protections.

# HexFlow release notes

## Unreleased

- Prepare a Windows x64 CPU-only offline AI build recipe with pinned model and runtime verification, independent DLL loading in frozen applications, and opt-in native executable/inference self-tests in GitHub Actions. Add ZIP64 packaging and bounded release-asset splitting with SHA-256 manifests. The workflow only stages full package parts to an explicitly named existing draft; native verification and public release remain pending.

- Add an Apple Silicon full offline AI preview with a bundled Qwen 2.5 7B model and app-managed llama.cpp runtime, isolated loopback inference, CPU startup fallback and shared draft validation. The lightweight edition retains optional Ollama support; bilingual onboarding states the edition requirements. Verify model integrity during packaging and include upstream notices. Windows offline packaging and hardware validation remain pending.

- Fix the AI import dialog background-worker signal connection: the completion slot no longer shadows the native QDialog finished signal. Exercise actual button clicks and queued success/error delivery, and restore controls after worker setup failures.

- Extend local AI protocol import to fixed binary, documented numeric ASCII and bounded length-field binary responses. Add auto/manual mode selection, two new demo manuals, independent sample decoding and schema validation, plus a review requirement. Verify the two new demo manuals via actual local qwen2.5:7b and retain fixed-binary Modbus import. No automatic transmission. These are limited protocol families, not universal inference.

- Add desktop length-field binary protocol templates with 1/2-byte unsigned lengths, endian, fixed signed byte adjustment, bounded wire length, optional CRC-16/MODBUS and configurable idle recovery. Support manual decoding, protocol editor, streaming frame recovery, plots, CSV and a synthetic loopback demo. Reject invalid lengths, CRC and non-finite measurements. Existing fixed binary and ASCII templates remain compatible. Native physical hardware validation remains pending.

- Add desktop ASCII numeric text protocols with a fixed optional prefix, delimited columns and LF/CR/CRLF record boundaries. Accept changing record lengths, signs, decimals and scientific notation; reject malformed/oversized records and resynchronize at the next boundary. Support manual decoding, editable JSON templates, live monitoring, plots and CSV, with an integrated loopback demo. Existing binary templates remain compatible. The original CLI remains fixed-binary only.

- Extend optional protocol metadata with serial settings and a documented read-only Modbus 03/04 query. Extract explicit settings and complete query bytes from the source, validate the CRC and response framing locally, and prepare them for manual review and explicit transmission. Existing templates remain compatible.
- Add a built-in cross-platform SEN0600 request/response simulator and Unix PTY example. The virtual sensor returns clearly simulated readings only after a matching request. Verify the complete desktop workflow without hardware; native Windows hardware tests remain pending.

- Add 26 bilingual, synthetic in-context protocol lessons (no model weight changes), 14 independent evaluation cases and a repeatable actual Ollama benchmark. Improve explicit Modbus response offsets, one-based positions and Chinese technical terms. Reject explicitly unsupported checksum algorithms and packed bitfield ranges before inference and allow one bounded correction for overlapping fields without bypassing refusals or sample mismatch checks. Add a Chinese demo button and an explicit terminal message once the GUI is shown.

- Add local Ollama AI protocol import preview for text PDFs, TXT/MD and pasted manuals, with a synthetic demonstration, strict structured JSON validation, evidence review, documented-response decoding and an explicit review step before loading an editable draft. Local generation is not bundled; install a supported Qwen model. Verified local qwen2.5:7b extraction on the synthetic pressure/current manual and a manufacturer-derived SEN0600 excerpt after explicitly excluding fixed framing bytes from measurement fields. Physical device tests and broader manual coverage remain pending.

- Add a bilingual in-app template library with two synthetic examples and the manufacturer-documented DFRobot SEN0600 soil moisture/temperature response. Verify documented sample and CRC in software; real hardware testing remains pending. Live selection prepares the read request without automatically transmitting it.
- Update official studio and repository links to the new branding.

- Add English/Simplified Chinese desktop switching, persisted language preferences, and a Feiyuuu author/support dialog. Switching language preserves acquisition, plots and fit state. Protocol names, units and diagnostic details are not translated; voluntary support payments are not yet enabled.
- Add a native Windows x64 portable packaging recipe and GitHub Actions test/build workflow. A Windows runner must still verify the executable; physical serial hardware testing and signing remain pending.

- Add a macOS release-candidate build recipe, generated native Yuuu application icon, bundled example protocols and executable-level hardware-free self-test. Protect bundled protocol files from accidental edits. Public release signing and distribution review remain pending.

- Add the Feiyuuu Studio identity, original Yuuu flying-fish mascot, app icon and a short skippable startup animation.

- Refresh the desktop visual design with an original HexFlow mark, sidebar navigation, dark/light themes, resizable live-monitor layout, and coordinated plot and analysis colours. Theme changes preserve acquisition and analysis state.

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
