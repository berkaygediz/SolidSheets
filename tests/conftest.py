"""Shared pytest fixtures: offscreen Qt default and isolated QSettings."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


@pytest.fixture(autouse=True, scope="session")
def _isolate_qt_settings(tmp_path_factory: pytest.TempPathFactory) -> None:
    import PySide6.QtCore as qt_core

    RealQSettings = qt_core.QSettings
    ini_dir: Path = tmp_path_factory.mktemp("qsettings")
    RealQSettings.setDefaultFormat(RealQSettings.Format.IniFormat)
    RealQSettings.setPath(
        RealQSettings.Format.IniFormat,
        RealQSettings.Scope.UserScope,
        str(ini_dir),
    )

    class _IsolatedQSettings(RealQSettings):
        def __init__(self, *args: object, **kwargs: object) -> None:
            if args and isinstance(args[0], str):
                app = args[1] if len(args) > 1 and isinstance(args[1], str) else "app"
                ini_file = ini_dir / f"{args[0]}_{app}.ini"
                super().__init__(str(ini_file), RealQSettings.Format.IniFormat)
            else:
                super().__init__(*args, **kwargs)  # type: ignore[arg-type]

    for mod_name in (
        "PySide6.QtCore",
        "solidsheets.ui.main_window",
        "solidsheets.ui.session_controller",
        "solidsheets.ui.settings_store",
    ):
        __import__(mod_name)
        mod = __import__(mod_name, fromlist=["QSettings"])
        if hasattr(mod, "QSettings"):
            mod.QSettings = _IsolatedQSettings
