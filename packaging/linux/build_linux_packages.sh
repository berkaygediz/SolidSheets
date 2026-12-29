#!/usr/bin/env bash
set -euo pipefail

VERSION="${1:-2.4.1}"
REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
BUNDLE="${REPO_ROOT}/dist/SolidSheets"
LINUX_DIR="${REPO_ROOT}/packaging/linux"

if [[ ! -d "${BUNDLE}" ]]; then
  echo "error: ${BUNDLE} missing; build PyInstaller bundle first" >&2
  exit 1
fi

# 1. Tarball
TAR_STAGE="${REPO_ROOT}/dist/SolidSheets-${VERSION}-linux-x86_64"
rm -rf "${TAR_STAGE}"
mkdir -p "${TAR_STAGE}"
cp -a "${BUNDLE}/." "${TAR_STAGE}/"
tar -C "${REPO_ROOT}/dist" -czf "${REPO_ROOT}/dist/SolidSheets-${VERSION}-linux-x86_64.tar.gz" \
  "SolidSheets-${VERSION}-linux-x86_64"
rm -rf "${TAR_STAGE}"

# 2. DEB
DEB_STAGE="${REPO_ROOT}/dist/solidsheets_${VERSION}_amd64"
rm -rf "${DEB_STAGE}"
mkdir -p "${DEB_STAGE}/DEBIAN" "${DEB_STAGE}/opt/solidsheets" "${DEB_STAGE}/usr/bin" \
  "${DEB_STAGE}/usr/share/applications" "${DEB_STAGE}/usr/share/metainfo" \
  "${DEB_STAGE}/usr/share/icons/hicolor/512x512/apps"
cp -a "${BUNDLE}/." "${DEB_STAGE}/opt/solidsheets/"
ln -sf /opt/solidsheets/SolidSheets "${DEB_STAGE}/usr/bin/solidsheets"
cp "${LINUX_DIR}/io.github.berkaygediz.solidsheets.desktop" "${DEB_STAGE}/usr/share/applications/"
cp "${LINUX_DIR}/io.github.berkaygediz.solidsheets.metainfo.xml" "${DEB_STAGE}/usr/share/metainfo/"
cp "${REPO_ROOT}/assets/icons/solidsheets.png" "${DEB_STAGE}/usr/share/icons/hicolor/512x512/apps/io.github.berkaygediz.solidsheets.png"
cat > "${DEB_STAGE}/DEBIAN/control" <<EOF
Package: solidsheets
Version: ${VERSION}
Section: editors
Priority: optional
Architecture: amd64
Maintainer: Berkay Gediz
Depends: libc6 (>= 2.31), libstdc++6, libxcb1, libxcb-cursor0, libgl1, libegl1,
 libfontconfig1, libxkbcommon0, libxkbcommon-x11-0, libdbus-1-3
Description: Desktop and mobile spreadsheet editor.
 SolidSheets is a desktop and mobile spreadsheet editor for XLSX, XLS, ODS,
 CSV, and SSFS workbooks with formulas, charts, pivot tables, and PDF export.
EOF
dpkg-deb --build --root-owner-group "${DEB_STAGE}" "${REPO_ROOT}/dist/solidsheets_${VERSION}_amd64.deb"
rm -rf "${DEB_STAGE}"

# 3. RPM (Fedora/RHEL portable with AutoReqProv: no)
RPM_TOP="${REPO_ROOT}/build/rpm"
rm -rf "${RPM_TOP}"
mkdir -p "${RPM_TOP}"/{BUILD,BUILDROOT,RPMS,SOURCES,SPECS,SRPMS}
cp -a "${BUNDLE}" "${RPM_TOP}/SOURCES/SolidSheets"
cp "${LINUX_DIR}/io.github.berkaygediz.solidsheets.desktop" "${RPM_TOP}/SOURCES/"
cp "${LINUX_DIR}/io.github.berkaygediz.solidsheets.metainfo.xml" "${RPM_TOP}/SOURCES/"
cp "${REPO_ROOT}/assets/icons/solidsheets.png" "${RPM_TOP}/SOURCES/io.github.berkaygediz.solidsheets.png"
cp "${LINUX_DIR}/solidsheets.spec" "${RPM_TOP}/SPECS/"
rpmbuild -bb --define "_topdir ${RPM_TOP}" --define "solidsheets_version ${VERSION}" \
  "${RPM_TOP}/SPECS/solidsheets.spec"
cp "${RPM_TOP}/RPMS/x86_64/solidsheets-${VERSION}-1.x86_64.rpm" "${REPO_ROOT}/dist/"

# 4. Flatpak (org.freedesktop.Platform//25.08)
FP_DIR="${REPO_ROOT}/build/flatpak"
rm -rf "${FP_DIR}"
mkdir -p "${FP_DIR}/payload/opt/solidsheets" "${FP_DIR}/payload/bin" \
  "${FP_DIR}/payload/usr/share/applications" "${FP_DIR}/payload/usr/share/metainfo" \
  "${FP_DIR}/payload/usr/share/icons/hicolor/512x512/apps"
cp -a "${BUNDLE}/." "${FP_DIR}/payload/opt/solidsheets/"
printf '#!/bin/sh\nexec /app/opt/solidsheets/SolidSheets "$@"\n' > "${FP_DIR}/payload/bin/solidsheets"
chmod 755 "${FP_DIR}/payload/bin/solidsheets"
cp "${LINUX_DIR}/io.github.berkaygediz.solidsheets.desktop" "${FP_DIR}/payload/usr/share/applications/"
cp "${LINUX_DIR}/io.github.berkaygediz.solidsheets.metainfo.xml" "${FP_DIR}/payload/usr/share/metainfo/"
cp "${REPO_ROOT}/assets/icons/solidsheets.png" "${FP_DIR}/payload/usr/share/icons/hicolor/512x512/apps/io.github.berkaygediz.solidsheets.png"
cp "${LINUX_DIR}/io.github.berkaygediz.solidsheets.yml" "${FP_DIR}/manifest.yml"
(
  cd "${FP_DIR}"
  flatpak-builder --force-clean --disable-rofiles-fuse --default-branch=stable \
    --repo repo build manifest.yml
)
flatpak build-bundle --arch=x86_64 "${FP_DIR}/repo" \
  "${REPO_ROOT}/dist/io.github.berkaygediz.solidsheets-${VERSION}-x86_64.flatpak" \
  io.github.berkaygediz.solidsheets stable
