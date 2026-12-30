%{!?solidsheets_version:%global solidsheets_version 2.5.0}
%global debug_package %{nil}
%global _build_id_links none
%global __brp_strip %{nil}
%global __brp_strip_static_archive %{nil}
%global __brp_strip_comment_note %{nil}
%global __brp_check_rpaths %{nil}

Name:           solidsheets
Version:        %{solidsheets_version}
Release:        1
Summary:        Desktop and mobile spreadsheet editor.
License:        Apache-2.0
URL:            https://github.com/berkaygediz/SolidSheets
BuildArch:      x86_64
AutoReqProv:    no
Requires:       libX11, libxcb, libxkbcommon, libxkbcommon-x11, xcb-util-cursor
Requires:       fontconfig, freetype, libglvnd-glx, libglvnd-egl, dbus-libs

%description
SolidSheets is a desktop and mobile spreadsheet editor for XLSX, XLS, ODS,
CSV, and SSFS workbooks with formulas, charts, pivot tables, and PDF export.

%prep
# Staged by build_linux_packages.sh.

%build
# Frozen bundle.

%install
rm -rf %{buildroot}
install -d %{buildroot}/opt/solidsheets %{buildroot}/usr/bin
cp -a %{_sourcedir}/SolidSheets/. %{buildroot}/opt/solidsheets/
ln -sf /opt/solidsheets/SolidSheets %{buildroot}/usr/bin/solidsheets
install -Dm644 %{_sourcedir}/io.github.berkaygediz.solidsheets.desktop \
  %{buildroot}/usr/share/applications/io.github.berkaygediz.solidsheets.desktop
install -Dm644 %{_sourcedir}/io.github.berkaygediz.solidsheets.metainfo.xml \
  %{buildroot}/usr/share/metainfo/io.github.berkaygediz.solidsheets.metainfo.xml
install -Dm644 %{_sourcedir}/io.github.berkaygediz.solidsheets.png \
  %{buildroot}/usr/share/icons/hicolor/512x512/apps/io.github.berkaygediz.solidsheets.png

%post
if command -v update-desktop-database >/dev/null 2>&1; then
  update-desktop-database /usr/share/applications >/dev/null 2>&1 || :
fi

%postun
if command -v update-desktop-database >/dev/null 2>&1; then
  update-desktop-database /usr/share/applications >/dev/null 2>&1 || :
fi

%files
/opt/solidsheets
/usr/bin/solidsheets
/usr/share/applications/io.github.berkaygediz.solidsheets.desktop
/usr/share/metainfo/io.github.berkaygediz.solidsheets.metainfo.xml
/usr/share/icons/hicolor/512x512/apps/io.github.berkaygediz.solidsheets.png
