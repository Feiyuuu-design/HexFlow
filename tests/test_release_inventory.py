from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "build_tools"))
from release_inventory import license_path, safe_name, python_inventory


def test_notice_paths():
    assert license_path("numpy.dist-info/licenses/LICENSE.txt")
    assert license_path("numpy/include/COPYING")
    assert license_path("pyqtgraph/colors/CC-BY license - maps.txt")
    assert not license_path("../LICENSE.txt")
    assert not license_path("C:/LICENSE.txt")
    assert not license_path("/LICENSE.txt")
    assert not license_path("package/license.py")
    assert not license_path("package/data.json")
    assert safe_name("example/package") == "example_package"


def test_python_inventory_uses_relative_notice_paths(tmp_path):
    report = python_inventory(tmp_path)
    assert report["version"]
    for relative in report["notices"]:
        assert not Path(relative).is_absolute()
        assert (tmp_path / relative).is_file()


def test_versioned_source_notice_archive():
    import json
    import zipfile
    path = Path(__file__).resolve().parents[1] / "build_tools" / "upstream-notices-6.12.1.zip"
    with zipfile.ZipFile(path) as archive:
        assert archive.testzip() is None
        report = json.loads(archive.read("SOURCE-NOTICE-INVENTORY.json"))
        assert set(report) == {"Qt", "PySide6", "pyserial"}
        assert all(entry["notice_and_attribution_files"] for entry in report.values())
        for member in ("Qt/qtbase/LICENSES/LGPL-3.0-only.txt", "Qt/qtbase/LICENSES/GPL-3.0-only.txt",
                       "PySide6/LICENSES/LGPL-3.0-only.txt", "pyserial/LICENSE.txt"):
            assert len(archive.read(member)) > 100


def test_packaging_filter_excludes_windows_qt6pdf_and_keeps_pypdf():
    from release_inventory import keep_packaged_entry
    for name in ("PySide6/Qt6Pdf.dll", "PySide6/QtPdf.framework/QtPdf",
                 "PySide6/libQt6Pdf.so.6", "plugins/imageformats/qpdf.dll",
                 "Qt6VirtualKeyboard.dll", "pdfium.dll"):
        assert not keep_packaged_entry((name, "source", "BINARY"))
        assert not keep_packaged_entry(("destination", name.upper(), "BINARY"))
    assert keep_packaged_entry(("PySide6/Qt6Gui.dll", "source", "BINARY"))
    assert keep_packaged_entry(("pypdf/__init__.py", "source", "DATA"))


def test_completed_windows_distribution_rejects_excluded_dll(tmp_path):
    import pytest
    from release_inventory import assert_no_excluded_native_components
    native = tmp_path / "_internal" / "PySide6"
    native.mkdir(parents=True)
    (native / "Qt6Gui.dll").touch()
    notices = tmp_path / "_internal" / "third-party" / "Qt6Pdf"
    notices.mkdir(parents=True)
    (notices / "LICENSE.txt").touch()
    assert_no_excluded_native_components(tmp_path)
    (native / "Qt6Pdf.dll").touch()
    with pytest.raises(RuntimeError, match="Qt6Pdf"):
        assert_no_excluded_native_components(tmp_path)
