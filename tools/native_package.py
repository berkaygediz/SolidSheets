"""Unified native desktop packager supporting PyInstaller and Nuitka builds."""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]


def build_command(builder: str, output_dir: Path) -> list[str]:
    """Return the subprocess command list for `pyinstaller` or `nuitka`."""
    if builder == "pyinstaller":
        return [
            sys.executable,
            "-m",
            "PyInstaller",
            "--noconfirm",
            "--distpath",
            str(output_dir),
            str(REPO_ROOT / "packaging" / "solidsheets.spec"),
        ]
    if builder == "nuitka":
        legal_files = (
            "LICENSE",
            "NOTICE",
            "THIRD_PARTY_NOTICES.md",
            "QT_LGPL_SOURCE_OFFER.md",
            "COPYING",
            "COPYING.LESSER",
            "LICENSE.PYTHON",
        )
        return [
            sys.executable,
            "-m",
            "nuitka",
            "--standalone",
            "--enable-plugin=pyside6",
            "--windows-console-mode=disable",
            f"--windows-icon-from-ico={REPO_ROOT / 'assets' / 'icons' / 'solidsheets.ico'}",
            f"--include-data-dir={REPO_ROOT / 'src' / 'solidsheets' / 'locales'}=solidsheets/locales",
            f"--include-data-dir={REPO_ROOT / 'src' / 'solidsheets' / 'assets' / 'legal'}"
            "=solidsheets/assets/legal",
            f"--include-data-dir={REPO_ROOT / 'assets'}=assets",
            *(
                f"--include-data-files={REPO_ROOT / name}={name}"
                for name in legal_files
            ),
            f"--output-dir={output_dir}",
            str(REPO_ROOT / "src" / "solidsheets" / "__main__.py"),
        ]
    raise ValueError(f"Unsupported builder: {builder}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build SolidSheets desktop bundle.")
    parser.add_argument("--builder", choices=("pyinstaller", "nuitka"), default="pyinstaller")
    parser.add_argument("--out", default=str(REPO_ROOT / "dist"))
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)

    out_dir = Path(args.out).resolve()
    cmd = build_command(args.builder, out_dir)
    print(" ".join(cmd))
    if args.dry_run:
        return 0
    return subprocess.run(cmd, cwd=REPO_ROOT, check=False).returncode


if __name__ == "__main__":
    raise SystemExit(main())
