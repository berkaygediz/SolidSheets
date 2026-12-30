#!/usr/bin/env bash
# macOS .app bundle and external .dmg packager for SolidSheets.
# Minimum macOS 12.0, universal2 (arm64 + x64), legal files staged.
# Developer ID signing and notarytool notarization credentials come only from
# the environment at release gate; no certificates, keys or passwords are
# stored in this repository.
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
VERSION="${1:-$(python3 -c "import pathlib, tomllib; print(tomllib.loads(pathlib.Path('${REPO_ROOT}/pyproject.toml').read_text(encoding='utf-8'))['project']['version'])")}"
if [[ -z "${VERSION}" ]]; then
  echo "error: could not determine SolidSheets version" >&2
  exit 1
fi

DIST_DIR="${REPO_ROOT}/dist"
APP_BUNDLE="${DIST_DIR}/SolidSheets.app"
DMG_OUT="${DIST_DIR}/SolidSheets-${VERSION}-macOS-universal.dmg"
PLIST_SRC="${REPO_ROOT}/packaging/macos/Info.plist"
ENTITLEMENTS="${REPO_ROOT}/packaging/macos/entitlements.plist"
ICON_PNG="${REPO_ROOT}/assets/icons/solidsheets.png"
ICONSET_DIR="${DIST_DIR}/SolidSheets.iconset"
ICNS_PATH="${DIST_DIR}/SolidSheets.icns"
LEGAL_FILES=(LICENSE NOTICE THIRD_PARTY_NOTICES.md COPYING COPYING.LESSER LICENSE.PYTHON QT_LGPL_SOURCE_OFFER.md)

for legal in "${LEGAL_FILES[@]}"; do
  if [[ ! -f "${REPO_ROOT}/${legal}" ]]; then
    echo "error: missing legal file ${legal}" >&2
    exit 1
  fi
done
for metadata in "${PLIST_SRC}" "${ENTITLEMENTS}"; do
  if [[ ! -f "${metadata}" ]]; then
    echo "error: missing macOS metadata file ${metadata}" >&2
    exit 1
  fi
done
if ! command -v pyinstaller >/dev/null 2>&1; then
  echo "error: pyinstaller is required on PATH" >&2
  exit 1
fi

mkdir -p "${DIST_DIR}"
if command -v sips >/dev/null 2>&1 && command -v iconutil >/dev/null 2>&1; then
  rm -rf "${ICONSET_DIR}"
  mkdir -p "${ICONSET_DIR}"
  for sz in 16 32 128 256 512; do
    sips -z "${sz}" "${sz}" "${ICON_PNG}" --out "${ICONSET_DIR}/icon_${sz}x${sz}.png" >/dev/null
    dbl=$((sz * 2))
    sips -z "${dbl}" "${dbl}" "${ICON_PNG}" --out "${ICONSET_DIR}/icon_${sz}x${sz}@2x.png" >/dev/null
  done
  iconutil -c icns "${ICONSET_DIR}" -o "${ICNS_PATH}"
fi

cd "${REPO_ROOT}"
export MACOSX_DEPLOYMENT_TARGET="${MACOSX_DEPLOYMENT_TARGET:-12.0}"
PYINSTALLER_ARGS=(
  --noconfirm --clean --windowed --name "SolidSheets"
  --target-arch universal2
  --paths "src"
  --add-data "src/solidsheets/locales:solidsheets/locales"
  --add-data "src/solidsheets/assets/legal:solidsheets/assets/legal"
  --add-data "assets:assets"
  --hidden-import solidsheets.cli
  --hidden-import solidsheets.core.settings
  --hidden-import solidsheets.core.stats
  --hidden-import solidsheets.io.dispatch
  --hidden-import solidsheets.io.export_formats
  --hidden-import solidsheets.mcp.live_ipc
  --hidden-import solidsheets.mcp.live_tools
  --hidden-import solidsheets.mcp.server
  --hidden-import solidsheets.model.sheet_model
  --hidden-import solidsheets.bridge.meshranium
  --hidden-import solidsheets.charts.extractor
  --hidden-import solidsheets.charts.engine
  --hidden-import solidsheets.ui.about_help
  --hidden-import solidsheets.ui.live_mcp
  --hidden-import solidsheets.ui.main_window
  --hidden-import solidsheets.ui.responsive
  --hidden-import solidsheets.ui.settings_dialog
  --hidden-import solidsheets.ui.stats_dialog
  --hidden-import solidsheets.ui.sheet_view
  --hidden-import solidsheets.ui.sheet_geo
  --hidden-import solidsheets.ui.sheet_painter
  --hidden-import solidsheets.ui.grid_engine
  --hidden-import solidsheets.ui.graph_dock
  --hidden-import solidsheets.ui.theme
  --hidden-import unified_libs.xml
  --hidden-import unified_libs.xml.nodes
  --hidden-import unified_libs.opc
  --hidden-import unified_libs.cfb
  --hidden-import unified_libs.sheet
  --hidden-import unified_libs.numfmt
  --hidden-import unified_libs.xlsx
  --hidden-import unified_libs.xls
  --hidden-import unified_libs.ods
  --exclude-module pytest --exclude-module ruff
  --exclude-module PySide6.QtWebEngineCore --exclude-module PySide6.QtWebEngineWidgets
)
for legal in "${LEGAL_FILES[@]}"; do
  PYINSTALLER_ARGS+=(--add-data "${legal}:.")
done
pyinstaller "${PYINSTALLER_ARGS[@]}" src/solidsheets/__main__.py

if [[ ! -d "${APP_BUNDLE}" ]]; then
  echo "error: PyInstaller did not create ${APP_BUNDLE}" >&2
  exit 1
fi

cp "${PLIST_SRC}" "${APP_BUNDLE}/Contents/Info.plist"
if command -v /usr/libexec/PlistBuddy >/dev/null 2>&1; then
  /usr/libexec/PlistBuddy -c "Set :CFBundleShortVersionString ${VERSION}" "${APP_BUNDLE}/Contents/Info.plist"
  /usr/libexec/PlistBuddy -c "Set :CFBundleVersion ${VERSION}" "${APP_BUNDLE}/Contents/Info.plist"
fi
mkdir -p "${APP_BUNDLE}/Contents/Resources"
if [[ -f "${ICNS_PATH}" ]]; then
  cp "${ICNS_PATH}" "${APP_BUNDLE}/Contents/Resources/SolidSheets.icns"
fi
for legal in "${LEGAL_FILES[@]}"; do
  cp "${REPO_ROOT}/${legal}" "${APP_BUNDLE}/Contents/Resources/${legal}"
done

if [[ -n "${MACOS_SIGN_IDENTITY:-}" ]]; then
  if [[ -z "${MACOS_NOTARY_APPLE_ID:-}" || -z "${MACOS_NOTARY_TEAM_ID:-}" || -z "${MACOS_NOTARY_PASSWORD:-}" ]]; then
    echo "error: MACOS_SIGN_IDENTITY requires MACOS_NOTARY_APPLE_ID, MACOS_NOTARY_TEAM_ID and MACOS_NOTARY_PASSWORD" >&2
    exit 1
  fi
  echo "Signing ${APP_BUNDLE} with hardened runtime..."
  codesign --force --deep --options runtime --timestamp \
    --sign "${MACOS_SIGN_IDENTITY}" \
    --entitlements "${ENTITLEMENTS}" "${APP_BUNDLE}"
  codesign --verify --deep --strict --verbose=2 "${APP_BUNDLE}"
fi

hdiutil create -volname "SolidSheets" -srcfolder "${APP_BUNDLE}" -ov -format UDZO "${DMG_OUT}"

if [[ -n "${MACOS_SIGN_IDENTITY:-}" ]]; then
  echo "Signing ${DMG_OUT} with Developer ID..."
  codesign --force --options runtime --timestamp \
    --sign "${MACOS_SIGN_IDENTITY}" "${DMG_OUT}"
  codesign --verify --verbose=2 "${DMG_OUT}"
  echo "Submitting ${DMG_OUT} for notarization..."
  xcrun notarytool submit "${DMG_OUT}" \
    --apple-id "${MACOS_NOTARY_APPLE_ID}" \
    --team-id "${MACOS_NOTARY_TEAM_ID}" \
    --password "${MACOS_NOTARY_PASSWORD}" \
    --wait
  xcrun stapler staple "${DMG_OUT}"
  xcrun stapler validate "${DMG_OUT}"
  hdiutil verify "${DMG_OUT}"
else
  echo "warning: MACOS_SIGN_IDENTITY is not set; producing unsigned local DMG" >&2
fi

(
  cd "${DIST_DIR}"
  shasum -a 256 "$(basename "${DMG_OUT}")" > "$(basename "${DMG_OUT}").sha256"
  cp "$(basename "${DMG_OUT}").sha256" SHA256SUMS-macos.txt
)
echo "Created ${DMG_OUT}"
