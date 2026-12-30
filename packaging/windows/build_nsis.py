#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and SolidSheets contributors
"""Compile the unsigned NSIS Windows installer for SolidSheets.

Locates makensis (NSIS 3+), verifies its version, checks the frozen PyInstaller
bundle and legal files, invokes makensis with the project version, verifies the
PE output header, and writes a ``.sha256`` sidecar.
"""

from __future__ import annotations

import argparse
import hashlib
import os
import re
import shutil
import subprocess
import sys
import tomllib
from collections.abc import Callable
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
NSIS_MIN_VERSION = "3.0"
MIN_NSIS_TUPLE = (3, 0, 0, 0)
REQUIRED_LEGAL_FILES: tuple[str, ...] = (
    "LICENSE",
    "NOTICE",
    "THIRD_PARTY_NOTICES.md",
    "COPYING",
    "COPYING.LESSER",
    "LICENSE.PYTHON",
    "QT_LGPL_SOURCE_OFFER.md",
)
CommandRunner = Callable[..., subprocess.CompletedProcess[str]]


class PackagingError(RuntimeError):
    """Raised when a packaging precondition or external build tool fails."""


def read_project_version(repo_root: Path = REPO_ROOT) -> str:
    """Read the SolidSheets semantic version from pyproject.toml."""
    data = tomllib.loads((repo_root / "pyproject.toml").read_text(encoding="utf-8"))
    version = str(data.get("project", {}).get("version", "")).strip()
    if not re.fullmatch(r"\d+\.\d+\.\d+", version):
        raise PackagingError(f"Unsupported project version in pyproject.toml: {version!r}")
    return version


def normalize_version(text: str) -> tuple[int, int, int, int]:
    parts = [int(part) for part in text.strip().split(".")]
    while len(parts) < 4:
        parts.append(0)
    return (parts[0], parts[1], parts[2], parts[3])


def parse_makensis_version(output: str) -> tuple[int, int, int, int] | None:
    """Extract the NSIS version tuple from ``makensis -VERSION`` output."""
    stripped = output.strip()
    match = re.fullmatch(
        r"v?(\d+\.\d+(?:\.\d+){0,2})(?:[-+][0-9A-Za-z._-]+)?", stripped
    )
    if match is not None:
        return normalize_version(match.group(1))
    banner = re.search(
        r"(?:MakeNSIS|NSIS)[^\n]{0,40}?v?(\d+\.\d+(?:\.\d+){0,2})",
        output,
        re.IGNORECASE,
    )
    if banner is not None:
        return normalize_version(banner.group(1))
    return None


def find_makensis(explicit: Path | str | None = None) -> Path:
    if explicit is not None:
        path = Path(explicit)
        if not path.is_file():
            raise PackagingError(f"makensis executable not found: {path}")
        return path
    env_path = os.environ.get("MAKENSIS_PATH")
    if env_path:
        path = Path(env_path)
        if not path.is_file():
            raise PackagingError(f"MAKENSIS_PATH does not exist: {path}")
        return path
    for name in ("makensis.exe", "makensis"):
        found = shutil.which(name)
        if found:
            return Path(found)
    candidates: list[Path] = []
    roots = [
        Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")),
        Path(os.environ.get("ProgramFiles", r"C:\Program Files")),
        Path(os.environ.get("LOCALAPPDATA", "")) / "Programs",
    ]
    for root in roots:
        if not root.is_dir():
            continue
        for pattern in ("NSIS/makensis.exe", "NSIS */makensis.exe"):
            candidates.extend(root.glob(pattern))
    if candidates:
        return sorted(candidates)[-1]
    raise PackagingError(
        "makensis.exe was not found; install NSIS "
        f"{NSIS_MIN_VERSION}+ or pass --makensis / MAKENSIS_PATH"
    )


def verify_makensis_version(
    makensis: Path,
    *,
    minimum: tuple[int, int, int, int] = MIN_NSIS_TUPLE,
    runner: CommandRunner | None = None,
) -> tuple[int, int, int, int]:
    execute = runner or subprocess.run
    for args in ([str(makensis), "-VERSION"], [str(makensis), "/VERSION"]):
        completed = execute(
            args,
            text=True,
            encoding="utf-8",
            errors="replace",
            capture_output=True,
            check=False,
        )
        output = (completed.stdout or "") + "\n" + (completed.stderr or "")
        parsed = parse_makensis_version(output)
        if parsed is not None:
            if parsed < minimum:
                raise PackagingError(
                    f"NSIS makensis {'.'.join(map(str, parsed))} is older than required "
                    f"{NSIS_MIN_VERSION}"
                )
            return parsed
    raise PackagingError(
        f"could not determine makensis version from {makensis}; "
        f"expected NSIS {NSIS_MIN_VERSION}+"
    )


def validate_bundle(bundle: Path) -> None:
    if not bundle.is_dir():
        raise PackagingError(f"Frozen bundle directory missing: {bundle}")
    exe = bundle / "SolidSheets.exe"
    if not exe.is_file():
        raise PackagingError(f"Frozen bundle executable missing: {exe}")
    internal = bundle / "_internal"
    for legal_name in REQUIRED_LEGAL_FILES:
        if not (bundle / legal_name).is_file() and not (internal / legal_name).is_file():
            raise PackagingError(f"Frozen bundle missing legal notice file: {legal_name}")


def write_sha256_sidecar(artifact: Path) -> Path:
    digest = hashlib.sha256()
    with artifact.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1 << 20), b""):
            digest.update(chunk)
    sidecar = artifact.with_name(artifact.name + ".sha256")
    sidecar.write_text(f"{digest.hexdigest()}  {artifact.name}\n", encoding="ascii")
    return sidecar


def compile_nsis(
    *,
    repo_root: Path = REPO_ROOT,
    nsi_path: Path | None = None,
    bundle: Path | None = None,
    dist_dir: Path | None = None,
    makensis: Path | str | None = None,
    runner: CommandRunner | None = None,
    version: str | None = None,
    verify_version: bool = True,
) -> Path:
    repo_root = repo_root.resolve()
    version = version or read_project_version(repo_root)
    nsi_path = (
        nsi_path or repo_root / "packaging" / "windows" / "solidsheets.nsi"
    ).resolve()
    if not nsi_path.is_file():
        raise PackagingError(f"NSIS script is missing: {nsi_path}")
    bundle = (bundle or repo_root / "dist" / "SolidSheets").resolve()
    validate_bundle(bundle)
    dist_dir = (dist_dir or repo_root / "dist").resolve()
    dist_dir.mkdir(parents=True, exist_ok=True)
    executable = find_makensis(makensis)
    if verify_version:
        verify_makensis_version(executable, runner=runner)
    command = [
        str(executable),
        f"/DMyAppVersion={version}",
        f"/DBundleDir={bundle}",
        f"/DOutDir={dist_dir}",
        str(nsi_path),
    ]
    execute = runner or subprocess.run
    completed = execute(
        command,
        cwd=str(repo_root),
        text=True,
        encoding="utf-8",
        errors="replace",
        capture_output=True,
        check=False,
    )
    if completed.returncode != 0:
        output = ((completed.stdout or "") + "\n" + (completed.stderr or "")).strip()
        raise PackagingError(
            f"makensis failed ({completed.returncode}): {' '.join(command)}\n{output}"
        )
    expected = dist_dir / f"SolidSheets-Setup-{version}.exe"
    if not expected.is_file():
        raise PackagingError(
            f"makensis reported success but did not create expected installer: {expected}"
        )
    if expected.read_bytes()[:2] != b"MZ":
        raise PackagingError(f"installer output is not a PE executable: {expected}")
    write_sha256_sidecar(expected)
    return expected


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--nsi", type=Path, default=None)
    parser.add_argument("--bundle", type=Path, default=None)
    parser.add_argument("--dist-dir", type=Path, default=None)
    parser.add_argument("--makensis", type=Path, default=None)
    parser.add_argument("--version", default=None)
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    try:
        output = compile_nsis(
            nsi_path=args.nsi,
            bundle=args.bundle,
            dist_dir=args.dist_dir,
            makensis=args.makensis,
            version=args.version,
        )
    except (PackagingError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    print(output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
