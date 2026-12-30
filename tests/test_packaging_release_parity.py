# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and SolidSheets contributors
"""Contract and unit regression tests for SolidSheets desktop + mobile release parity."""

from __future__ import annotations

import importlib.util
import plistlib
import subprocess
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]


def _load_nsis_module():
    path = REPO_ROOT / "packaging" / "windows" / "build_nsis.py"
    spec = importlib.util.spec_from_file_location("solidsheets_build_nsis", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_funding_manifest_is_absent() -> None:
    assert not (REPO_ROOT / ".github" / "FUNDING.yml").exists()


def test_github_workflows_use_current_action_majors() -> None:
    for rel in (".github/workflows/tests.yml", ".github/workflows/release.yml"):
        text = (REPO_ROOT / rel).read_text(encoding="utf-8")
        assert "actions/checkout@v7" in text
        assert "actions/setup-python@v7" in text
        assert "actions/checkout@v6" not in text
        assert "actions/setup-python@v6" not in text

    release_text = (REPO_ROOT / ".github" / "workflows" / "release.yml").read_text(
        encoding="utf-8"
    )
    assert "actions/upload-artifact@v7" in release_text
    assert "actions/download-artifact@v8" in release_text
    assert "softprops/action-gh-release@v3" in release_text
    assert "actions/upload-artifact@v6" not in release_text
    assert "actions/download-artifact@v6" not in release_text
    assert "softprops/action-gh-release@v2" not in release_text


def test_release_workflow_covers_windows_linux_macos_android_and_checksums() -> None:
    release_text = (REPO_ROOT / ".github" / "workflows" / "release.yml").read_text(
        encoding="utf-8"
    )
    for required in (
        "build-windows:",
        "packaging/windows/build_nsis.py",
        "SolidSheets-Setup-*.exe",
        "SolidSheets-*-windows-x64-portable.zip",
        "build-linux:",
        "appimage-builder",
        "snapcraft",
        "SolidSheets-*-x86_64.AppImage",
        "solidsheets_*.snap",
        "build-macos:",
        "packaging/macos/build_macos_dmg.sh",
        "build-android:",
        "actions/setup-java@v6",
        "gradle/actions/setup-gradle@v6",
        "android-actions/setup-android@v4",
        "needs: [verify, build-windows, build-linux, build-macos, build-android]",
        "SHA256SUMS.txt",
    ):
        assert required in release_text, f"Missing release workflow contract: {required}"
    assert "ENABLE_ANDROID_RELEASE" not in release_text


def test_linux_packaging_manifests_and_script_cover_all_six_formats() -> None:
    appimage_yml = (
        REPO_ROOT / "packaging" / "linux" / "AppImageBuilder.yml"
    ).read_text(encoding="utf-8")
    assert "id: io.github.berkaygediz.solidsheets" in appimage_yml
    assert "exec: usr/bin/SolidSheets" in appimage_yml
    assert "QT_LGPL_SOURCE_OFFER.md" in appimage_yml

    snap_yml = (REPO_ROOT / "packaging" / "linux" / "snapcraft.yaml").read_text(
        encoding="utf-8"
    )
    assert "name: solidsheets" in snap_yml
    assert "base: core24" in snap_yml
    assert "command: bin/solidsheets" in snap_yml

    build_sh = (
        REPO_ROOT / "packaging" / "linux" / "build_linux_packages.sh"
    ).read_text(encoding="utf-8")
    for token in (
        ".tar.gz",
        ".deb",
        ".rpm",
        ".flatpak",
        ".AppImage",
        ".snap",
        "SHA256SUMS-linux.txt",
        ".sha256",
    ):
        assert token in build_sh


def test_macos_plists_and_dmg_script_are_valid() -> None:
    info_path = REPO_ROOT / "packaging" / "macos" / "Info.plist"
    ent_path = REPO_ROOT / "packaging" / "macos" / "entitlements.plist"
    info = plistlib.loads(info_path.read_bytes())
    ent = plistlib.loads(ent_path.read_bytes())

    assert info["CFBundleIdentifier"] == "io.github.berkaygediz.solidsheets"
    assert info["CFBundleExecutable"] == "SolidSheets"
    assert info["LSMinimumSystemVersion"] == "12.0"
    exts = {
        ext
        for doc_type in info["CFBundleDocumentTypes"]
        for ext in doc_type["CFBundleTypeExtensions"]
    }
    assert {"xlsx", "xls", "ods", "csv", "ssfs"} <= exts
    assert ent["com.apple.security.cs.allow-jit"] is True

    dmg_sh = (REPO_ROOT / "packaging" / "macos" / "build_macos_dmg.sh").read_text(
        encoding="utf-8"
    )
    assert "--target-arch universal2" in dmg_sh
    assert "SolidSheets-${VERSION}-macOS-universal.dmg" in dmg_sh
    assert "SHA256SUMS-macos.txt" in dmg_sh


def test_windows_nsis_script_and_compiler_wrapper(tmp_path: Path) -> None:
    nsi_text = (
        REPO_ROOT / "packaging" / "windows" / "solidsheets.nsi"
    ).read_text(encoding="utf-8")
    assert 'OutFile "${OutDir}\\SolidSheets-Setup-${MyAppVersion}.exe"' in nsi_text
    assert 'Software\\Classes\\.xlsx\\OpenWithProgids' in nsi_text
    assert 'Software\\Classes\\.ods\\OpenWithProgids' in nsi_text
    assert 'Software\\Classes\\.ssfs\\OpenWithProgids' in nsi_text

    mod = _load_nsis_module()
    assert mod.parse_makensis_version("v3.10") == (3, 10, 0, 0)
    assert mod.parse_makensis_version("MakeNSIS v3.11-1") == (3, 11, 0, 0)

    bundle = tmp_path / "dist" / "SolidSheets"
    bundle.mkdir(parents=True)
    (bundle / "SolidSheets.exe").write_bytes(b"MZ" + b"\x00" * 64)
    for legal in mod.REQUIRED_LEGAL_FILES:
        (bundle / legal).write_text("notice\n", encoding="utf-8")

    fake_makensis = tmp_path / "makensis.exe"
    fake_makensis.write_bytes(b"MZ")
    out_dir = tmp_path / "out"
    seen_commands: list[list[str]] = []

    def _fake_runner(cmd: list[str], **_kwargs: object) -> subprocess.CompletedProcess[str]:
        seen_commands.append(cmd)
        if "-VERSION" in cmd:
            return subprocess.CompletedProcess(cmd, 0, stdout="v3.10\n", stderr="")
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / "SolidSheets-Setup-2.4.1.exe").write_bytes(b"MZ" + b"\x90" * 128)
        return subprocess.CompletedProcess(cmd, 0, stdout="ok\n", stderr="")

    installer = mod.compile_nsis(
        repo_root=REPO_ROOT,
        bundle=bundle,
        dist_dir=out_dir,
        makensis=fake_makensis,
        runner=_fake_runner,
        version="2.4.1",
    )
    assert installer == out_dir / "SolidSheets-Setup-2.4.1.exe"
    sidecar = out_dir / "SolidSheets-Setup-2.4.1.exe.sha256"
    assert sidecar.is_file()
    assert "SolidSheets-Setup-2.4.1.exe" in sidecar.read_text(encoding="ascii")
    assert any("/DMyAppVersion=2.4.1" in arg for cmd in seen_commands for arg in cmd)
