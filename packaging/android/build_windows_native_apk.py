"""Cross-platform Android APK build wrapper for SolidSheets via PySide6-Android-Native."""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path

DEFAULT_VERSION_NAME = "2.0.0"
DEFAULT_VERSION_CODE = 2_000_000
DEFAULT_ABI = "arm64-v8a"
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
    parser.add_argument("--version", default=DEFAULT_VERSION_NAME, help="App version string")
    parser.add_argument("--abi", default=DEFAULT_ABI, help="Android ABI (default: arm64-v8a)")
    parser.add_argument("--out", default="", help="Output APK path")
    parser.add_argument("--sdk", default="", help="Optional Android SDK root")
    parser.add_argument("--install", action="store_true", help="Install via adb after build")
    parser.add_argument("--launch", action="store_true", help="Launch on device after install")
    args = parser.parse_args(argv)

    repo_root = Path(__file__).resolve().parents[2]
    kit_root = resolve_kit_root(args.kit_root)
    builder = kit_root / ("windows" if sys.platform == "win32" else "linux") / "build_apk.py"
    out_apk = (
        Path(args.out)
        if args.out
        else repo_root / "dist" / f"SolidSheets-{args.version}-android-{args.abi}-debug.apk"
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
        args.version,
        "--version-code",
        str(DEFAULT_VERSION_CODE),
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
