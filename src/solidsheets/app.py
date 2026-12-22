"""GUI entrypoint for SolidSheets."""

from __future__ import annotations

import os
import sys
from pathlib import Path

from PySide6.QtCore import QTimer
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication


def _write_android_ui_ready_flag() -> None:
    """Signal the native Android splash overlay to dismiss immediately after first paint."""
    bundle_dir = (
        os.environ.get("PYSIDE_ANDROID_BUNDLE_DIR")
        or os.environ.get("SOLIDSHEETS_BUNDLE_DIR")
        or ""
    )
    if not bundle_dir:
        return
    try:
        flag = Path(bundle_dir) / "ui_ready.flag"
        flag.parent.mkdir(parents=True, exist_ok=True)
        flag.write_text("ready\n", encoding="utf-8")
    except OSError:
        pass


def _resolve_startup_file(args: list[str]) -> str | None:
    """Support both desktop argv ([prog, file]) and Android single-arg argv ([file])."""
    candidates = args[1:] if len(args) > 1 else args
    for arg in candidates:
        if arg and not arg.startswith("-") and os.path.exists(arg):
            return arg
    return None


def main(argv: list[str] | None = None) -> int:
    """Launch the SolidSheets PySide6 desktop/mobile application."""
    args = list(sys.argv if argv is None else argv)
    app = QApplication.instance() or QApplication(args if args else ["solidsheets"])
    assert isinstance(app, QApplication)
    app.setApplicationName("SolidSheets")
    app.setOrganizationName("BerkayGediz")

    is_android = bool(
        os.environ.get("PYSIDE_ANDROID_BUNDLE_DIR")
        or os.environ.get("ANDROID_ROOT")
        or os.environ.get("QT_QPA_PLATFORM") == "android"
    )
    if is_android:
        # Match desktop layout Android base font clamp so labels/tabs never exceed headings
        base_font = app.font()
        if base_font.pixelSize() > 13 or (
            base_font.pixelSize() <= 0 and base_font.pointSizeF() > 10.5
        ):
            base_font.setPointSizeF(9.75)
            app.setFont(base_font)

    # Apply app icon on taskbar/dock/window switcher
    pkg_icon = Path(__file__).resolve().parent / "assets" / "icons" / "solidsheets.png"
    base = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    icon_path = str(pkg_icon) if pkg_icon.is_file() else os.path.join(base, "assets", "icons", "solidsheets.png")
    if os.path.exists(icon_path):
        app.setWindowIcon(QIcon(icon_path))

    # Lazy-import MainWindow after QApplication exists for snappier cold-start feedback
    from solidsheets.ui.main_window import MainWindow

    file_arg = _resolve_startup_file(args)
    window = MainWindow(show_start=(file_arg is None))
    window.showMaximized() if is_android else window.show()
    QTimer.singleShot(0, _write_android_ui_ready_flag)
    if file_arg:
        window.open_file(file_arg)
    return int(app.exec())


if __name__ == "__main__":
    raise SystemExit(main())
