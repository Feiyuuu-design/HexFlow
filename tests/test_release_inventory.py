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
