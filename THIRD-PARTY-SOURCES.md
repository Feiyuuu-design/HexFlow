# Third-party sources and library replacement / 第三方源码与库替换

**Release candidate information — publication gate, not certification.** The Qt/PySide6/Shiboken binaries are from the 6.12.1 Python wheels. HexFlow dynamically uses these libraries. Qt and PySide6 are separate third-party works; their source, licenses, notices and users' rights remain distinct from HexFlow's original copyright. This release does not intentionally modify their source code. PyInstaller does perform platform-specific binary packaging, including Mach-O install-name/rpath adjustment and local signing on macOS.

## Source delivery / 源码提供

The following upstream archives are staged for delivery at no charge alongside the binaries in the final release. The archive SHA-256 values were verified against the official upstream listings. **Check the final release actually contains them and verify exact upstream build/source correspondence before distributing the binaries.** These are the nominal source release versions, not evidence by themselves that every vendor wheel was built from identical content.

| Upstream package | Source archive | SHA-256 |
|---|---|---|
| Qt 6.12.1 | `qt-everywhere-src-6.12.1.tar.xz` | `cedb7a6dd4aec5d1c9d03df46028a523c9a274869528a6f3041667f47d14966f` |
| PySide6 and Shiboken6 6.12.1 | `pyside-setup-everywhere-src-6.12.1.tar.xz` | `0aa1cc6fccad1a3d326c01a793597d2c7cc9c81a9da2c2dd37e5d0bab04f2300` |
| pySerial 3.5 | `pyserial-3.5.tar.gz` | `3c77e014170dfffbd816e6ffc205e9842efb10be9f58ec16d3e8675b4925cddb` |

Official upstream source locations:

- https://download.qt.io/official_releases/qt/6.12/6.12.1/single/
- https://download.qt.io/official_releases/QtForPython/pyside6/PySide6-6.12.1-src/
- https://pypi.org/project/pyserial/3.5/#files

The source delivery should include applicable build scripts, patches and installation information. The application includes a build inventory, applicable license texts and the versioned notice archive (`upstream-notices-6.12.1.zip`). The offline edition also includes the runtime and model license notices. If a source or license is missing, report the exact version and platform through the project issue tracker: https://github.com/Feiyuuu-design/HexFlow/issues . The distribution must not impose restrictions on the exercise of third-party license rights.

## Rebuild using a compatible modified Qt library / 使用兼容的修改版 Qt 库重新构建

1. Obtain the source matching the HexFlow build from the release. The project's source tree includes `build_tools/HexFlow.spec`, `build_macos.py` and `build_windows.py`. Refer to the Qt for Python upstream build instructions: https://doc.qt.io/qtforpython-6/building_from_source/index.html . Build ABI-compatible Qt and PySide6/Shiboken6 wheels for the same architecture and Python ABI. Keep version metadata consistent with the source actually used.
2. In an isolated environment using the intended Python interpreter, install the matching project development/build requirements, then install the compatible wheels built from modified sources in place of the original wheels. Review the versioned notice inventory for the modified build before distributing it. The application source/packaging recipe is available from the matching Git commit/release. `COPYRIGHT.md` clarifies users' private replacement/rebuild and debugging permissions; it does not limit third-party rights.
3. Validate `python -m pytest -q`. Build with `python build_tools/build_macos.py` on macOS, or `python build_tools/build_windows.py` on Windows. Run the resulting app with `--no-splash --self-test`. The workflow is local and does not require a Feiyuuu Studio private signing key. No DRM or mandatory service activation is used. On macOS the public beta build is locally ad-hoc signed and not notarized; follow the normal OS security process. Do not disable system-wide security protections.
4. The portable Windows package stores Qt shared libraries with its collected application dependencies; an ABI-compatible replacement can be tested on a disposable copy. On macOS, frameworks are found under `Contents/Frameworks/PySide6/Qt/lib`; the copied bundle's library install names/rpaths and local signature must remain valid. Prefer the rebuild recipe above when a replacement changes ABI or internal dependency layouts. The same-version QtSvg restoration in review was tested, but substitution of an independently modified build is still a verification item.

中文版：Qt/PySide6 的第三方源码、许可证及可替换权利独立于 HexFlow 的原创部分。发行包需同时提供对应源码、完整通知及适用的构建资料。可在独立 Python 环境中使用兼容的修改版 Qt/PySide6/Shiboken6 wheels，运行单元测试及各平台的打包脚本，验证重新构建后的应用。不得通过 HexFlow 的版权声明限制第三方许可证赋予的权利。

## Native dependency review note

The local Mac build inventory recorded `xz` 5.6.4 (Conda build h80987f9_1), but only `liblzma.5.dylib` is packaged, not the xz command-line utilities or GPL scripts. The installed upstream `COPYING` explains that liblzma itself uses 0BSD. The notice is included in the native dependency inventory. The full package's combined license expression should not be interpreted as licensing every individual binary under GPL. Review the actual collected components of each final platform build, not just the package names.

Official license information: https://www.qt.io/development/open-source-lgpl-obligations ; https://doc.qt.io/qtforpython-6/licenses.html .

## Windows system-runtime edition (review candidate)

The Windows packaging script excludes separately collected Microsoft VC++ /
Universal CRT DLLs. It requires the current Microsoft VC++ x64
Redistributable installed directly from Microsoft, and Windows 10/11's
system UCRT. It adjusts only validated import-table names in affected
unsigned NumPy binaries from the wheel-private hashed MSVCP filename
to the canonical system DLL name. No Microsoft binary is modified.
The original NumPy wheel licenses remain with the application. The
packaged `WINDOWS-SYSTEM-RUNTIME.json` records each excluded file, exact
changed import, and original/modified hashes; the packaging script
reproduces the transformation from the upstream wheel. The modification
does not alter NumPy's numerical computations. The packaged app and actual
AI inference must pass native Windows verification using the system
runtime, with build-tool directories removed from PATH. These changes
address separate runtime redistribution only, not every downstream
linked-code or corresponding-source requirement.

Microsoft official runtime:
https://learn.microsoft.com/cpp/windows/latest-supported-vc-redist
