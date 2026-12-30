# Changelog

All notable changes to SolidSheets are documented in this file.

## 2.5.0

- Unified `CommandPaletteDialog` with window-bounded dim backdrop, vector close icon, multi-token fuzzy search, hover selection, and mobile 44px touch targets.
- Expanded automated desktop and mobile release packaging parity (Windows NSIS installer and portable ZIP, Linux tarball/DEB/RPM/Flatpak/AppImage/Snap, macOS DMG, and Android APK).
- Upgraded GitHub Actions workflows to current major versions (`checkout@v7`, `setup-python@v7`, `upload-artifact@v7`, `download-artifact@v8`, `action-gh-release@v3`) and aligned with `unified-libs>=2.5.0`.

## 2.4.1

- Added WYSIWYG font family picker with theme fonts, typeface previews, script samples, and search filtering.
- Improved grid selection glide, wheel scrolling smoothness, and high-contrast scrollbars across all scales.
- Fixed Paste Values, sheet-scoped conditional formatting and sparklines, data validation enforcement and dropdowns, Backstage print controls, and PDF export fidelity.
- Completed Ribbon group captions and core spreadsheet workflows across Insert, Page Layout, Formulas, Data, Review, and View tabs.
- Fixed Linux Flatpak hicolor icon packaging and standard XLSX bold persistence.

## 2.4.0

- Unified visual language, seven-theme palette system, and Start screen with the SolidWriting suite.
- Added custom `QPainter` sheet canvas, row/column header context menus, and Linux tarball/DEB/RPM/Flatpak packaging.
- Migrated workbook I/O and formula evaluation onto `unified-libs`.
