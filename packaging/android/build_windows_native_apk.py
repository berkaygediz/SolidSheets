"""Cross-platform Android APK build wrapper for SolidSheets via PySide6-Android-Native."""

from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
import tomllib
from pathlib import Path

DEFAULT_ABI = "arm64-v8a"
_VERSION_RE = re.compile(r"^(\d+)\.(\d+)\.(\d+)(?:\.(\d+))?$")


def read_project_version(repo_root: Path) -> str:
    """Read the SolidSheets version from pyproject.toml."""
    data = tomllib.loads((repo_root / "pyproject.toml").read_text(encoding="utf-8"))
    version = str(data.get("project", {}).get("version", "")).strip()
    if _VERSION_RE.fullmatch(version) is None:
        raise ValueError(f"Unsupported project version: {version!r}")
    return version


def android_version_code(version: str, build: int = 0) -> int:
    """Derive the Android version code from a semantic version string."""
    match = _VERSION_RE.fullmatch(version.strip())
    if match is None:
        raise ValueError(f"Unsupported Android version name: {version!r}")
    major, minor, patch = (int(match.group(index)) for index in (1, 2, 3))
    build_number = build or int(match.group(4) or 0)
    return major * 1_000_000 + minor * 10_000 + patch * 100 + build_number
NUMPY_ANDROID_WHEEL_URL = (
    "https://files.pythonhosted.org/packages/e9/38/"
    "f7abab5f5a48866da203ab54b8426da301446899eb43068c2fb00d7321c6/"
    "numpy-2.6.0rc1-cp314-cp314-android_24_arm64_v8a.whl"
)
EXTRA_SITE_PACKAGES: tuple[str, ...] = (
    "openpyxl",
    "et_xmlfile",
    "xlrd",
    "pyqtgraph",
    "colorama",
)


def resolve_kit_root(explicit: str = "") -> Path:
    """Locate PySide6-Android-Native via argument, env var, or common checkout paths."""
    repo_root = Path(__file__).resolve().parents[2]
    candidates = [
        Path(explicit) if explicit else None,
        Path(os.environ["PYSIDE6_ANDROID_NATIVE_ROOT"])
        if os.environ.get("PYSIDE6_ANDROID_NATIVE_ROOT")
        else None,
        repo_root.parent / "PySide6-Android-Native",
        Path.home() / "source" / "repos" / "PySide6-Android-Native",
    ]
    sub = "windows/build_apk.py" if sys.platform == "win32" else "linux/build_apk.py"
    for cand in candidates:
        if cand is not None and (cand / sub).is_file():
            return cand.resolve()
    raise FileNotFoundError(
        "PySide6-Android-Native not found. Set PYSIDE6_ANDROID_NATIVE_ROOT or pass --kit-root."
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build SolidSheets Android APK via PySide6-Android-Native.")
    parser.add_argument("--kit-root", default="", help="Path to PySide6-Android-Native checkout")
    parser.add_argument("--version", default="", help="App version string")
    parser.add_argument(
        "--version-code",
        type=int,
        default=0,
        help="Android version code (defaults to derived from version)",
    )
    parser.add_argument("--abi", default=DEFAULT_ABI, help="Android ABI (default: arm64-v8a)")
    parser.add_argument("--out", default="", help="Output APK path")
    parser.add_argument("--sdk", default="", help="Optional Android SDK root")
    parser.add_argument("--install", action="store_true", help="Install via adb after build")
    parser.add_argument("--launch", action="store_true", help="Launch on device after install")
    args = parser.parse_args(argv)

    repo_root = Path(__file__).resolve().parents[2]
    version = args.version.strip() or read_project_version(repo_root)
    version_code = args.version_code or android_version_code(version)
    kit_root = resolve_kit_root(args.kit_root)
    builder = kit_root / ("windows" if sys.platform == "win32" else "linux") / "build_apk.py"
    out_apk = (
        Path(args.out)
        if args.out
        else repo_root / "dist" / f"SolidSheets-{version}-android-{args.abi}-debug.apk"
    )

    cmd = [
        sys.executable,
        str(builder),
        "--project-root",
        str(repo_root / "src"),
        "--build-dir",
        str(repo_root / "build" / "pyside_android_native"),
        "--package-name",
        "io.github.berkaygediz.solidsheets",
        "--app-name",
        "SolidSheets",
        "--lib-name",
        "solidsheets",
        "--activity-class",
        "SolidSheetsActivity",
        "--package-dir",
        "solidsheets",
        "--entry",
        "solidsheets.app:main",
        "--version",
        version,
        "--version-code",
        str(version_code),
        "--abi",
        args.abi,
        "--icon",
        str(repo_root / "assets" / "icons" / "solidsheets.png"),
        "--manifest",
        str(repo_root / "packaging" / "android" / "AndroidManifest.xml"),
        "--android-wheel",
        NUMPY_ANDROID_WHEEL_URL,
        "--out",
        str(out_apk),
    ]
    for pkg in EXTRA_SITE_PACKAGES:
        cmd.extend(["--extra-site-package", pkg])
    if args.sdk:
        cmd.extend(["--sdk", args.sdk])
    if args.install:
        cmd.append("--install")
    if args.launch:
        cmd.append("--launch")

    return subprocess.run(cmd, check=False).returncode


if __name__ == "__main__":
    raise SystemExit(main())
