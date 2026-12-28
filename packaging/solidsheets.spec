# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec for SolidSheets 2.4.0 (onedir build)."""

from pathlib import Path

ROOT = Path(SPECPATH).parent
SRC = ROOT / "src"

datas = [
    (str(SRC / "solidsheets" / "locales"), "solidsheets/locales"),
    (str(SRC / "solidsheets" / "assets" / "legal"), "solidsheets/assets/legal"),
    (str(ROOT / "assets"), "assets"),
    (str(ROOT / "LICENSE"), "."),
    (str(ROOT / "NOTICE"), "."),
    (str(ROOT / "THIRD_PARTY_NOTICES.md"), "."),
    (str(ROOT / "QT_LGPL_SOURCE_OFFER.md"), "."),
    (str(ROOT / "COPYING"), "."),
    (str(ROOT / "COPYING.LESSER"), "."),
    (str(ROOT / "LICENSE.PYTHON"), "."),
]

hiddenimports = [
    "solidsheets.cli",
    "solidsheets.core.settings",
    "solidsheets.core.stats",
    "solidsheets.io.dispatch",
    "solidsheets.io.export_formats",
    "solidsheets.mcp.live_ipc",
    "solidsheets.mcp.live_tools",
    "solidsheets.mcp.server",
    "solidsheets.model.sheet_model",
    "solidsheets.bridge.meshranium",
    "solidsheets.charts.extractor",
    "solidsheets.charts.engine",
    "solidsheets.ui.about_help",
    "solidsheets.ui.live_mcp",
    "solidsheets.ui.main_window",
    "solidsheets.ui.responsive",
    "solidsheets.ui.settings_dialog",
    "solidsheets.ui.stats_dialog",
    "solidsheets.ui.sheet_view",
    "solidsheets.ui.sheet_geo",
    "solidsheets.ui.sheet_painter",
    "solidsheets.ui.grid_engine",
    "solidsheets.ui.graph_dock",
    "solidsheets.ui.theme",
    "unified_libs.xml",
    "unified_libs.xml.nodes",
    "unified_libs.opc",
    "unified_libs.cfb",
    "unified_libs.sheet",
    "unified_libs.numfmt",
    "unified_libs.xlsx",
    "unified_libs.xls",
    "unified_libs.ods",
]

a = Analysis(
    [str(SRC / "solidsheets" / "__main__.py")],
    pathex=[str(SRC)],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    runtime_hooks=[],
    excludes=[
        "tkinter",
        "unittest",
        "pytest",
        "ruff",
        "PySide6.QtWebEngineCore",
        "PySide6.QtWebEngineWidgets",
        "PySide6.Qt3DCore",
        "PySide6.QtCharts",
        "PySide6.QtQuick",
        "PySide6.QtQml",
        "PySide6.QtMultimedia",
        "PySide6.QtTest",
        "PySide6.QtSql",
        "PySide6.QtDBus",
        "PySide6.QtXml",
        "PySide6.QtNetwork",
        "PySide6.QtOpenGL",
        "PySide6.QtOpenGLWidgets",
        "PySide6.QtPdf",
        "PySide6.QtPdfWidgets",
    ],
    noarchive=False,
)

pyz = PYZ(a.pure)

# Drop the software OpenGL fallback (19.7 MB) to keep the bundle lean.
a.binaries = [entry for entry in a.binaries if "opengl32sw" not in entry[0].lower()]
a.datas = [entry for entry in a.datas if "opengl32sw" not in entry[0].lower()]

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="SolidSheets",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    icon=str(ROOT / "assets" / "icons" / "solidsheets.ico")
    if (ROOT / "assets" / "icons" / "solidsheets.ico").exists()
    else None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="SolidSheets",
)
