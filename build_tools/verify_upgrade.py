"""Native CI migration test on a disposable copy of the actual previously released ZIP."""
import hashlib
import os
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from hexflow.updater import apply_upgrade

target=Path(os.environ["HEXF_TEST_TARGET"]).resolve()
source=ROOT/"dist"/"HexFlow"
runtime=target/"ai_runtime"
runtime.mkdir()
model=runtime/"model.gguf"
# Sentinel deliberately isn't a real model; verify program-only upgrade never
# touches it. Actual inference is independently tested by the offline AI job.
model.write_bytes(b"original offline model sentinel")
custom=target/"user_protocol.json"
custom.write_text("custom user data",encoding="utf-8")
old_hash=hashlib.sha256((target/"HexFlow.exe").read_bytes()).hexdigest()
backup=apply_upgrade(source,target,"windows")
assert model.read_bytes()==b"original offline model sentinel"
assert custom.read_text(encoding="utf-8")=="custom user data"
assert hashlib.sha256((backup/"HexFlow.exe").read_bytes()).hexdigest()==old_hash
assert hashlib.sha256((target/"HexFlow.exe").read_bytes()).hexdigest()==hashlib.sha256((source/"HexFlow.exe").read_bytes()).hexdigest()
print("Native previous-version migration, model preservation and backup verified.")
