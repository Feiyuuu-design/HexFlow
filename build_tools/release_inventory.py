"""Collect build provenance and available upstream notices, not a compliance certification."""
from importlib import metadata
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import shutil
import sys
import sysconfig
import zipfile

# Include the packaging bootloader as well as direct runtime dependencies.
REQUIRED_DISTRIBUTIONS = (
    "PySide6", "PySide6-Essentials", "PySide6-Addons", "shiboken6",
    "numpy", "scipy", "pyqtgraph", "pyserial", "pypdf", "pyinstaller",
)


# Qt on Windows uses Qt6Pdf.dll, not QtPdf.framework or libQt6Pdf.so.
# The module is unused: PDF parsing uses pypdf, not Qt/PDFium.
EXCLUDED_NATIVE_TOKENS = (
    "virtualkeyboard", "qtpdf", "qt6pdf", "libqpdf", "qpdf.dll", "pdfium",
)


def keep_packaged_entry(entry):
    """Exclude unused native Qt/PDF components by source and destination path."""
    return not any(token in str(value).casefold() for value in entry[:2]
                   for token in EXCLUDED_NATIVE_TOKENS)


def assert_no_excluded_native_components(dist):
    """Fail release packaging if an excluded component still reaches the output."""
    for path in Path(dist).rglob("*"):
        relative = path.relative_to(dist).as_posix()
        # Third-party notices may legitimately mention excluded optional modules.
        if "/third-party/" in f"/{relative.lower()}/":
            continue
        if not keep_packaged_entry((relative,)):
            raise RuntimeError(f"Unexpected excluded component in distribution: {relative}")


def license_path(path):
    """Recognise notice files while excluding Python modules and unsafe RECORD paths."""
    path = PurePosixPath(str(path).replace("\\", "/"))
    if path.is_absolute() or ".." in path.parts or any(":" in part for part in path.parts):
        return False
    name = path.name.casefold()
    return not name.endswith((".py", ".pyc", ".pyo")) and (
        "license" in name or "licence" in name or "copying" in name
        or "copyright" in name or "notice" in name or "licenses" in [part.casefold() for part in path.parts[:-1]]
    )


def safe_name(value):
    name = re.sub(r"[^A-Za-z0-9._-]", "_", value)
    return name if name not in ("", ".", "..") else "_"


def distribution_inventory(output, pure, binaries):
    packages = metadata.packages_distributions()
    names = set(REQUIRED_DISTRIBUTIONS)
    for entry in pure:
        names.update(packages.get(entry[0].split(".")[0], ()))
    # PySide6 shares the namespace with optional QtPdf/WebEngine wheels.
    # Do not imply their binaries are redistributed when they are excluded.
    for optional in ("webengine", "pdf"):
        if not any("qt" + optional in str(entry[0]).casefold() for entry in [*pure, *binaries]):
            names = {name for name in names if not (name.casefold().startswith("pyside6") and optional in name.casefold())}
    records = []
    seen = set()
    for name in sorted(names, key=str.casefold):
        try:
            dist = metadata.distribution(name)
        except metadata.PackageNotFoundError:
            records.append({"name": name, "status": "distribution metadata missing"})
            continue
        canonical = dist.metadata["Name"]
        key = re.sub(r"[-_.]+", "-", canonical.lower())
        if key in seen:
            continue
        seen.add(key)
        copied = []
        for entry in dist.files or ():
            if not license_path(entry):
                continue
            source = Path(dist.locate_file(entry))
            if not source.is_file():
                continue
            relative = PurePosixPath(str(entry).replace("\\", "/"))
            target = output / "licenses" / safe_name(canonical) / safe_name(dist.version) / Path(*relative.parts)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, target)
            copied.append(target.relative_to(output).as_posix())
        records.append({
            "name": canonical, "version": dist.version,
            "declared_license": dist.metadata.get("License-Expression") or dist.metadata.get("License"),
            "license_classifiers": [c for c in dist.metadata.get_all("Classifier", []) if c.startswith("License ::")],
            "project_urls": dist.metadata.get_all("Project-URL", []),
            "notices": sorted(copied),
            "status": "notices collected; verify completeness" if copied else "license files not found; review required",
        })
    return records


def python_inventory(output):
    found = []
    for path in (Path(sysconfig.get_path("stdlib")) / "LICENSE.txt",
                 Path(sys.base_prefix) / "LICENSE.txt", Path(sys.base_prefix) / "LICENSE"):
        if path.is_file():
            target = output / "licenses" / "Python" / "LICENSE.txt"
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(path, target)
            found.append(target.relative_to(output).as_posix())
            break
    return {"version": sys.version, "notices": found,
            "status": "verify interpreter vendor and bundled native dependencies"}


def conda_inventory(output, binaries):
    """Associate collected native binaries with installed Conda package records, if present."""
    prefix = Path(sys.base_prefix)
    meta = prefix / "conda-meta"
    if not meta.is_dir():
        return []
    sources = set()
    for _, source, *_ in binaries:
        try:
            sources.add(Path(source).relative_to(prefix).as_posix())
        except ValueError:
            continue
    result = []
    for record in sorted(meta.glob("*.json")):
        payload = json.loads(record.read_text(encoding="utf-8"))
        matches = sorted(sources.intersection(payload.get("files", [])))
        if not matches:
            continue
        name, version = payload["name"], payload["version"]
        notices = []
        local_cache = payload.get("link", {}).get("source")
        if local_cache:
            directory = Path(local_cache) / "info" / "licenses"
            for source in sorted(directory.rglob("*")):
                if not source.is_file():
                    continue
                target = output / "licenses" / "conda-native" / safe_name(name) / safe_name(version) / source.relative_to(directory)
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(source, target)
                notices.append(target.relative_to(output).as_posix())
        result.append({"name": name, "version": version, "build": payload.get("build"),
                       "declared_license": payload.get("license"), "matched_files": matches,
                       "notices": notices, "status": "review source/redistribution conditions"})
    return result


def build_inventory(root, pure, binaries):
    """Called by the spec before collection/signing. All paths in the report are portable."""
    output = root / "build" / "release-inventory"
    if output.exists():
        shutil.rmtree(output)
    output.mkdir(parents=True)
    from PySide6.QtCore import qVersion
    from PySide6 import __version__ as pyside_version
    if (qVersion(), pyside_version, metadata.version("pyserial")) != ("6.12.1", "6.12.1", "3.5"):
        raise RuntimeError("Upstream notice archive version does not match the build; regenerate notices")
    archive = root / "build_tools" / "upstream-notices-6.12.1.zip"
    if not archive.is_file():
        raise RuntimeError("Missing versioned upstream notice archive")
    with zipfile.ZipFile(archive) as source:
        if source.testzip() is not None:
            raise RuntimeError("Corrupt upstream notice archive")
        for name in ("Qt/qtbase/LICENSES/LGPL-3.0-only.txt", "Qt/qtbase/LICENSES/GPL-3.0-only.txt",
                     "PySide6/LICENSES/LGPL-3.0-only.txt", "pyserial/LICENSE.txt"):
            target = output / "upstream-notices" / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(source.read(name))
        source_report = json.loads(source.read("SOURCE-NOTICE-INVENTORY.json"))
    shutil.copyfile(archive, output / archive.name)
    report = {
        "upstream_notice_archive": {"name": archive.name, "sha256": hashlib.sha256(archive.read_bytes()).hexdigest(), "source_archive_records": source_report},
        "qt_runtime_version": qVersion(),
        "status": "INTERNAL CANDIDATE — license/source and redistribution review required",
        "python": python_inventory(output),
        "python_distributions": distribution_inventory(output, pure, binaries),
        "conda_native_packages": conda_inventory(output, binaries),
        "bundled_binary_destinations": sorted({str(e[0]).replace("\\", "/") for e in binaries}),
        "review_required": [
            "Qt/PySide6/Shiboken exact corresponding source and replacement/relinking arrangements",
            "Qt embedded third-party notices and selected plugins",
            "Native library inventory, interpreter vendor and redistribution rights",
            "Separate offline AI model/runtime provenance and license notices, if bundled",
        ],
    }
    (output / "BUILD-INVENTORY.json").write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    for name in ("COPYRIGHT.md", "THIRD-PARTY-REVIEW.md", "THIRD-PARTY-SOURCES.md"):
        shutil.copyfile(root / name, output / name)
    return output
