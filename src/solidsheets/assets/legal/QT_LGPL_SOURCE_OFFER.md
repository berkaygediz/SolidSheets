# Qt / PySide6 LGPL-3.0 source offer and relink notice

SolidSheets is licensed under the Apache License, Version 2.0. SolidSheets
desktop builds dynamically link against PySide6-Essentials, Qt 6, and
Shiboken6. Those Qt libraries are available under the GNU Lesser General Public
License version 3 (LGPL-3.0), and alternatively under GPL or commercial terms
from The Qt Company.

The LGPL-3.0 license text is included in `COPYING.LESSER`, supplemented by the
GNU GPL version 3 text in `COPYING`.

SolidSheets does not modify Qt, PySide6, or Shiboken6. The libraries are
distributed unmodified as shared libraries.

## Relink and replace right

On desktop builds, the Qt, PySide6, and Shiboken6 shared libraries are shipped
as separate dynamic libraries in the installed application directory. On
Android builds, they are stored as separate `.so` files inside the APK under
`lib/arm64-v8a/`.

You may replace those libraries with a compatible build of your own, or relink
the application against a modified version of the libraries, without reverse
engineering SolidSheets. On desktop, replace the installed shared libraries
with your compatible build. On Android, replace the native libraries inside the
APK and re-sign the APK with the Android SDK tools.

## Shipped notices

Every distribution of SolidSheets includes, or makes available in its package
or legal directory:

- `LICENSE` — SolidSheets Apache-2.0 license
- `NOTICE` — SolidSheets notice
- `THIRD_PARTY_NOTICES.md` — third-party component notices and license texts
- `QT_LGPL_SOURCE_OFFER.md` — this notice
- `COPYING` — GNU GPL version 3
- `COPYING.LESSER` — GNU LGPL version 3
- `LICENSE.PYTHON` — Python Software Foundation license

The same material is available from the About dialog's License tab and the
Start screen's legal notices view where the UI provides them.

## Written source offer

SolidSheets source repository: https://github.com/berkaygediz/SolidSheets

Upstream Qt and Qt for Python / PySide6 sources:

- https://www.qt.io/
- https://code.qt.io/cgit/pyside/pyside-setup.git/

If you need corresponding source for a distributed binary, open an issue at
https://github.com/berkaygediz/SolidSheets/issues.

## Note

This document is engineering compliance information, not legal advice. Consult
qualified counsel for questions about your distribution.
