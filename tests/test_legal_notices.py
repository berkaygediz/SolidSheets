"""Regression tests for SolidSheets legal documents and packaging notices."""

from __future__ import annotations

import importlib.util
import sys
import tomllib
from pathlib import Path
from types import ModuleType

import pytest

from solidsheets.ui.about_help import _find_repo_file, _read_legal_text

ROOT = Path(__file__).resolve().parents[1]
LEGAL_DOCS = (
    "LICENSE",
    "NOTICE",
    "THIRD_PARTY_NOTICES.md",
    "QT_LGPL_SOURCE_OFFER.md",
    "COPYING",
    "COPYING.LESSER",
    "LICENSE.PYTHON",
)


def test_legal_documents_ship_in_the_repository_and_package_legal_folder() -> None:
    """Every required notice ships at the root and inside the application package."""
    package_legal = ROOT / "src" / "solidsheets" / "assets" / "legal"
    for name in LEGAL_DOCS:
        root_file = ROOT / name
        package_file = package_legal / name
        assert root_file.is_file(), name
        assert root_file.stat().st_size > 0, name
        assert package_file.is_file(), name
        assert package_file.read_bytes() == root_file.read_bytes(), name
    assert (ROOT / "SUPPORT.md").is_file()


def test_license_notice_and_about_metadata_carry_current_copyright() -> None:
    """Current release metadata names the 2026 project copyright consistently."""
    copyright_line = "Copyright 2026 Berkay Gediz and SolidSheets contributors"
    for name in ("LICENSE", "NOTICE"):
        assert copyright_line in (ROOT / name).read_text(encoding="utf-8")
    about_help = (ROOT / "src" / "solidsheets" / "ui" / "about_help.py").read_text(
        encoding="utf-8"
    )
    assert copyright_line in about_help
    assert "Copyright 2024" not in about_help
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert copyright_line in readme
    assert "Copyright 2024" not in readme


def test_about_help_legal_reader_combines_license_and_notice() -> None:
    """The About/Start screen legal view shows both LICENSE and NOTICE text."""
    license_path = _find_repo_file("LICENSE")
    notice_path = _find_repo_file("NOTICE")
    assert license_path is not None and notice_path is not None
    legal_text = _read_legal_text()
    assert "Apache License" in legal_text
    assert "Version 2.0, January 2004" in legal_text
    assert "SolidSheets" in legal_text
    assert "THIRD_PARTY_NOTICES.md" in legal_text
    assert "QT_LGPL_SOURCE_OFFER.md" in legal_text
    assert legal_text.index("Apache License") < legal_text.index("THIRD_PARTY_NOTICES.md")


def test_find_repo_file_checks_the_frozen_executable_directory(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Standalone desktop builds find legal files next to the executable."""
    fake_exe = tmp_path / "SolidSheets.exe"
    fake_exe.write_bytes(b"")
    notice = tmp_path / "NOTICE"
    notice.write_text("frozen notice", encoding="utf-8")
    monkeypatch.setattr(sys, "executable", str(fake_exe))
    assert _find_repo_file("NOTICE") == notice


def test_packaging_manifests_include_every_legal_document() -> None:
    """PyInstaller, Nuitka, and wheel/sdist metadata carry the legal files."""
    spec_text = (ROOT / "packaging" / "solidsheets.spec").read_text(encoding="utf-8")
    for name in LEGAL_DOCS:
        assert name in spec_text
    assert "solidsheets/assets/legal" in spec_text

    tools_path = ROOT / "tools" / "native_package.py"
    spec = importlib.util.spec_from_file_location("solidsheets_native_package", tools_path)
    assert spec is not None and spec.loader is not None
    module = ModuleType("solidsheets_native_package")
    module.__file__ = str(tools_path)
    sys.modules[spec.name] = module
    output_dir = ROOT / "dist"
    try:
        spec.loader.exec_module(module)
        nuitka_cmd = module.build_command("nuitka", output_dir)
    finally:
        sys.modules.pop(spec.name, None)
    joined = "\n".join(nuitka_cmd)
    for name in LEGAL_DOCS:
        assert f"--include-data-files={ROOT / name}={name}" in joined
    assert "solidsheets/assets/legal" in joined
    assert str(output_dir) in joined

    pyproject = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    license_files = pyproject["project"]["license-files"]
    for name in ("LICENSE", "NOTICE", "THIRD_PARTY_NOTICES.md", "COPYING", "COPYING.LESSER"):
        assert name in license_files
    sdist_include = pyproject["tool"]["hatch"]["build"]["targets"]["sdist"]["include"]
    for name in (*LEGAL_DOCS, "SUPPORT.md"):
        assert name in sdist_include
