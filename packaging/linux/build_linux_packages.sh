#!/usr/bin/env bash
set -euo pipefail

VERSION="${1:-2.5.0}"
REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
BUNDLE="${REPO_ROOT}/dist/SolidSheets"
LINUX_DIR="${REPO_ROOT}/packaging/linux"
LEGAL_FILES=(
  LICENSE
  NOTICE
  THIRD_PARTY_NOTICES.md
  COPYING
  COPYING.LESSER
  LICENSE.PYTHON
  QT_LGPL_SOURCE_OFFER.md
)

if [[ ! -d "${BUNDLE}" ]]; then
  echo "error: ${BUNDLE} missing; build PyInstaller bundle first" >&2
  exit 1
fi

for legal in "${LEGAL_FILES[@]}"; do
  if [[ ! -f "${REPO_ROOT}/${legal}" ]]; then
    echo "error: missing legal file ${legal}" >&2
    exit 1
  fi
done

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
  "${DEB_STAGE}/usr/share/icons/hicolor/512x512/apps" "${DEB_STAGE}/usr/share/doc/solidsheets"
cp -a "${BUNDLE}/." "${DEB_STAGE}/opt/solidsheets/"
ln -sf /opt/solidsheets/SolidSheets "${DEB_STAGE}/usr/bin/solidsheets"
cp "${LINUX_DIR}/io.github.berkaygediz.solidsheets.desktop" "${DEB_STAGE}/usr/share/applications/"
cp "${LINUX_DIR}/io.github.berkaygediz.solidsheets.metainfo.xml" "${DEB_STAGE}/usr/share/metainfo/"
cp "${REPO_ROOT}/assets/icons/solidsheets.png" "${DEB_STAGE}/usr/share/icons/hicolor/512x512/apps/io.github.berkaygediz.solidsheets.png"
for legal in "${LEGAL_FILES[@]}"; do
  cp "${REPO_ROOT}/${legal}" "${DEB_STAGE}/usr/share/doc/solidsheets/${legal}"
done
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

# 5. AppImage (x86_64 via appimage-builder)
APPIMAGE_DIR="${REPO_ROOT}/build/appimage"
rm -rf "${APPIMAGE_DIR}" "${REPO_ROOT}/AppDir"
mkdir -p "${APPIMAGE_DIR}"
sed -E \
  -e "s/^([[:space:]]+version:[[:space:]]*).*/\1${VERSION}/" \
  -e "s/^([[:space:]]*file_name:[[:space:]]*).*/\1SolidSheets-${VERSION}-x86_64.AppImage/" \
  "${LINUX_DIR}/AppImageBuilder.yml" > "${APPIMAGE_DIR}/AppImageBuilder.yml"
(
  cd "${REPO_ROOT}"
  appimage-builder --recipe "${APPIMAGE_DIR}/AppImageBuilder.yml"
)
APPIMAGE_NAME="SolidSheets-${VERSION}-x86_64.AppImage"
if [[ -f "${REPO_ROOT}/${APPIMAGE_NAME}" ]]; then
  mv -f "${REPO_ROOT}/${APPIMAGE_NAME}" "${REPO_ROOT}/dist/${APPIMAGE_NAME}"
fi
rm -rf "${REPO_ROOT}/AppDir"
if [[ ! -s "${REPO_ROOT}/dist/${APPIMAGE_NAME}" ]]; then
  echo "error: appimage-builder did not produce dist/${APPIMAGE_NAME}" >&2
  exit 1
fi

# 6. Snap (core24 destructive-mode amd64)
SNAP_DIR="${REPO_ROOT}/build/snap"
rm -rf "${SNAP_DIR}"
mkdir -p "${SNAP_DIR}/payload/opt/solidsheets" "${SNAP_DIR}/payload/bin" \
  "${SNAP_DIR}/payload/usr/share/applications" "${SNAP_DIR}/payload/usr/share/metainfo" \
  "${SNAP_DIR}/payload/usr/share/icons/hicolor/512x512/apps" \
  "${SNAP_DIR}/payload/usr/share/doc/solidsheets"
cp -a "${BUNDLE}/." "${SNAP_DIR}/payload/opt/solidsheets/"
printf '#!/bin/sh\nexec "$SNAP/opt/solidsheets/SolidSheets" "$@"\n' > "${SNAP_DIR}/payload/bin/solidsheets"
chmod 755 "${SNAP_DIR}/payload/bin/solidsheets"
cp "${LINUX_DIR}/io.github.berkaygediz.solidsheets.desktop" "${SNAP_DIR}/payload/usr/share/applications/"
cp "${LINUX_DIR}/io.github.berkaygediz.solidsheets.metainfo.xml" "${SNAP_DIR}/payload/usr/share/metainfo/"
cp "${REPO_ROOT}/assets/icons/solidsheets.png" "${SNAP_DIR}/payload/usr/share/icons/hicolor/512x512/apps/io.github.berkaygediz.solidsheets.png"
for legal in "${LEGAL_FILES[@]}"; do
  cp "${REPO_ROOT}/${legal}" "${SNAP_DIR}/payload/usr/share/doc/solidsheets/${legal}"
done
sed -E "s/^version:[[:space:]]*.*/version: \"${VERSION}\"/" \
  "${LINUX_DIR}/snapcraft.yaml" > "${SNAP_DIR}/snapcraft.yaml"
(
  cd "${SNAP_DIR}"
  snapcraft pack --destructive-mode
)
SNAP_NAME="solidsheets_${VERSION}_amd64.snap"
if [[ -f "${SNAP_DIR}/${SNAP_NAME}" ]]; then
  mv -f "${SNAP_DIR}/${SNAP_NAME}" "${REPO_ROOT}/dist/${SNAP_NAME}"
fi
if [[ ! -s "${REPO_ROOT}/dist/${SNAP_NAME}" ]]; then
  echo "error: snapcraft did not produce dist/${SNAP_NAME}" >&2
  exit 1
fi

# Per-artifact .sha256 sidecars and combined SHA256SUMS-linux.txt
(
  cd "${REPO_ROOT}/dist"
  LINUX_ARTIFACTS=(
    "SolidSheets-${VERSION}-linux-x86_64.tar.gz"
    "solidsheets_${VERSION}_amd64.deb"
    "solidsheets-${VERSION}-1.x86_64.rpm"
    "io.github.berkaygediz.solidsheets-${VERSION}-x86_64.flatpak"
    "${APPIMAGE_NAME}"
    "${SNAP_NAME}"
  )
  : > SHA256SUMS-linux.txt
  for artifact in "${LINUX_ARTIFACTS[@]}"; do
    sha256sum "${artifact}" | tee "${artifact}.sha256" >> SHA256SUMS-linux.txt
  done
)
