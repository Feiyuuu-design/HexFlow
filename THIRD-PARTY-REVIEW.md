# Third-party build inventory — internal review only

`BUILD-INVENTORY.json` records the interpreter, selected installed distributions and binary destinations for this build. The `licenses/` directory contains notice files found in distribution records and the local interpreter/Conda packages. A missing license file is a review item, not a declaration that code is unlicensed. Collected notices alone do not establish redistribution compliance. The offline AI edition has its own runtime/model provenance and notices.

Before any public binary distribution, verify exact upstream licenses and corresponding sources, including build/patch provenance, Qt/PySide6/Shiboken LGPL notices and practical library replacement/relinking, bundled native libraries and embedded Qt third-party component notices. Preserve third-party rights; this review is separate from the original HexFlow copyright notice. Do not publish this candidate until those checks are complete.

For the current macOS environment, the nominal Qt and PySide release is 6.12.1. The official upstream source archives are available at https://download.qt.io/official_releases/qt/6.12/ and https://download.qt.io/official_releases/QtForPython/pyside6/PySide6-6.12.1-src/. Verify exact wheel/build correspondence and arrange source delivery before public distribution. A link to an archive is not, by itself, confirmation of the required source coverage.

The new candidate uses pypdf 7.4.2 (BSD-3-Clause) for text-only PDF extraction, not Qt PDF/PDFium. The versioned upstream notice archive was generated from the official SHA-256-verified Qt 6.12.1, PySide6 6.12.1, and pySerial 3.5 source archives. The source notice archive is deliberately over-inclusive; check the actual module, plugin and native inventory separately. Full source archives are retained in internal release staging and are not embedded in normal desktop ZIP files. Exact corresponding-source delivery and replacement instructions remain review items.

Official references:
- https://doc.qt.io/qt-6/licensing.html
- https://doc.qt.io/qt-6/licenses-used-in-qt.html
- https://www.qt.io/development/open-source-lgpl-obligations
- https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/customizing-your-repository/licensing-a-repository

This file is not legal advice or a certification of compliance.
