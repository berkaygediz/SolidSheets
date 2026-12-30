; SolidSheets Windows Installer (NSIS 3+, zlib/libpng license)
; Build the PyInstaller one-folder bundle first via:
;   python -m PyInstaller --noconfirm --clean packaging/solidsheets.spec
; Non-Store artifacts are unsigned; no code-signing command is configured.
; CI passes /DMyAppVersion=X.Y.Z, /DBundleDir=... and /DOutDir=... at build time.

Unicode True
!include "MUI2.nsh"
!include "x64.nsh"
!include "FileFunc.nsh"

!ifndef MyAppVersion
  !define MyAppVersion "2.5.0"
!endif
!define MyAppName "SolidSheets"
!define MyAppPublisher "Berkay Gediz"
!define MyAppExeName "SolidSheets.exe"
!define MyAppProgId "SolidSheets.Workbook.1"
!define MyAppUrl "https://github.com/berkaygediz/SolidSheets"
!define MyAppSupportUrl "https://github.com/berkaygediz/SolidSheets/issues"
!define MyAppUninstallKey "Software\Microsoft\Windows\CurrentVersion\Uninstall\SolidSheets"
!define RepoRoot "..\.."
!ifndef BundleDir
  !define BundleDir "..\..\dist\SolidSheets"
!endif
!ifndef OutDir
  !define OutDir "..\..\dist"
!endif

Name "${MyAppName} ${MyAppVersion}"
OutFile "${OutDir}\SolidSheets-Setup-${MyAppVersion}.exe"
InstallDir "$LOCALAPPDATA\Programs\${MyAppName}"
InstallDirRegKey HKCU "${MyAppUninstallKey}" "InstallLocation"
RequestExecutionLevel user
SetCompressor /SOLID lzma
ShowInstDetails show
ShowUninstDetails show

VIProductVersion "${MyAppVersion}.0"
VIAddVersionKey "ProductName" "${MyAppName}"
VIAddVersionKey "CompanyName" "${MyAppPublisher}"
VIAddVersionKey "LegalCopyright" "Copyright 2026 Berkay Gediz and SolidSheets contributors"
VIAddVersionKey "FileDescription" "Desktop and mobile spreadsheet editor."
VIAddVersionKey "FileVersion" "${MyAppVersion}.0"
VIAddVersionKey "ProductVersion" "${MyAppVersion}"

!define MUI_ABORTWARNING
!define MUI_ICON "${RepoRoot}\assets\icons\solidsheets.ico"
!define MUI_UNICON "${RepoRoot}\assets\icons\solidsheets.ico"
!define MUI_FINISHPAGE_RUN "$INSTDIR\${MyAppExeName}"
!define MUI_FINISHPAGE_RUN_TEXT "Launch ${MyAppName}"

!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_LICENSE "${RepoRoot}\LICENSE"
!define MUI_PAGE_HEADER_TEXT "Third-Party Notices"
!define MUI_PAGE_HEADER_SUBTEXT "Review SolidSheets notice information before installing."
!define MUI_LICENSEPAGE_TEXT_TOP "Press Page Down to review the rest of NOTICE."
!define MUI_LICENSEPAGE_TEXT_BOTTOM "Click Next to continue."
!define MUI_LICENSEPAGE_BUTTON "&Next >"
!insertmacro MUI_PAGE_LICENSE "${RepoRoot}\NOTICE"
!insertmacro MUI_PAGE_COMPONENTS
!insertmacro MUI_PAGE_DIRECTORY
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_PAGE_FINISH

!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES

!insertmacro MUI_LANGUAGE "English"
!insertmacro MUI_LANGUAGE "Turkish"

Function .onInit
  ${IfNot} ${RunningX64}
    MessageBox MB_ICONSTOP|MB_OK "SolidSheets requires 64-bit Windows (x64)."
    Abort
  ${EndIf}
FunctionEnd

Section "SolidSheets (required)" SecCore
  SectionIn RO
  SetOutPath "$INSTDIR"
  File /r "${BundleDir}\*.*"

  CreateDirectory "$SMPROGRAMS\${MyAppName}"
  CreateShortCut "$SMPROGRAMS\${MyAppName}\${MyAppName}.lnk" "$INSTDIR\${MyAppExeName}"
  CreateShortCut "$SMPROGRAMS\${MyAppName}\Uninstall ${MyAppName}.lnk" "$INSTDIR\Uninstall.exe"

  WriteUninstaller "$INSTDIR\Uninstall.exe"

  WriteRegStr HKCU "${MyAppUninstallKey}" "DisplayName" "${MyAppName} ${MyAppVersion}"
  WriteRegStr HKCU "${MyAppUninstallKey}" "DisplayVersion" "${MyAppVersion}"
  WriteRegStr HKCU "${MyAppUninstallKey}" "Publisher" "${MyAppPublisher}"
  WriteRegStr HKCU "${MyAppUninstallKey}" "DisplayIcon" "$INSTDIR\${MyAppExeName},0"
  WriteRegStr HKCU "${MyAppUninstallKey}" "InstallLocation" "$INSTDIR"
  WriteRegStr HKCU "${MyAppUninstallKey}" "UninstallString" '"$INSTDIR\Uninstall.exe"'
  WriteRegStr HKCU "${MyAppUninstallKey}" "URLInfoAbout" "${MyAppUrl}"
  WriteRegStr HKCU "${MyAppUninstallKey}" "HelpLink" "${MyAppSupportUrl}"
  WriteRegDWORD HKCU "${MyAppUninstallKey}" "NoModify" 1
  WriteRegDWORD HKCU "${MyAppUninstallKey}" "NoRepair" 1

  ${GetSize} "$INSTDIR" "/S=0K" $0 $1 $2
  IntFmt $0 "0x%08X" $0
  WriteRegDWORD HKCU "${MyAppUninstallKey}" "EstimatedSize" "$0"
SectionEnd

Section "Create a desktop shortcut" SecDesktop
  CreateShortCut "$DESKTOP\${MyAppName}.lnk" "$INSTDIR\${MyAppExeName}"
SectionEnd

Section "Associate spreadsheets (.xlsx, .xls, .ods, .csv, .tsv, .ssfs)" SecAssocSheets
  WriteRegStr HKCU "Software\Classes\${MyAppProgId}" "" "SolidSheets Workbook"
  WriteRegStr HKCU "Software\Classes\${MyAppProgId}\DefaultIcon" "" "$INSTDIR\${MyAppExeName},0"
  WriteRegStr HKCU "Software\Classes\${MyAppProgId}\shell\open\command" "" '"$INSTDIR\${MyAppExeName}" "%1"'

  WriteRegStr HKCU "Software\Classes\.xlsx\OpenWithProgids" "${MyAppProgId}" ""
  WriteRegStr HKCU "Software\Classes\.xls\OpenWithProgids" "${MyAppProgId}" ""
  WriteRegStr HKCU "Software\Classes\.ods\OpenWithProgids" "${MyAppProgId}" ""
  WriteRegStr HKCU "Software\Classes\.csv\OpenWithProgids" "${MyAppProgId}" ""
  WriteRegStr HKCU "Software\Classes\.tsv\OpenWithProgids" "${MyAppProgId}" ""
  WriteRegStr HKCU "Software\Classes\.ssfs\OpenWithProgids" "${MyAppProgId}" ""

  System::Call 'shell32::SHChangeNotify(i 0x08000000, i 0, p 0, p 0)'
SectionEnd

Section /o "Register the meshranium:// protocol handler" SecMeshranium
  WriteRegStr HKCU "Software\Classes\meshranium" "" "URL:Meshranium Protocol"
  WriteRegStr HKCU "Software\Classes\meshranium" "URL Protocol" ""
  WriteRegStr HKCU "Software\Classes\meshranium\shell\open\command" "" '"$INSTDIR\${MyAppExeName}" "%1"'
SectionEnd

Section "Uninstall"
  Delete "$DESKTOP\${MyAppName}.lnk"
  RMDir /r "$SMPROGRAMS\${MyAppName}"

  DeleteRegKey HKCU "Software\Classes\${MyAppProgId}"
  DeleteRegValue HKCU "Software\Classes\.xlsx\OpenWithProgids" "${MyAppProgId}"
  DeleteRegValue HKCU "Software\Classes\.xls\OpenWithProgids" "${MyAppProgId}"
  DeleteRegValue HKCU "Software\Classes\.ods\OpenWithProgids" "${MyAppProgId}"
  DeleteRegValue HKCU "Software\Classes\.csv\OpenWithProgids" "${MyAppProgId}"
  DeleteRegValue HKCU "Software\Classes\.tsv\OpenWithProgids" "${MyAppProgId}"
  DeleteRegValue HKCU "Software\Classes\.ssfs\OpenWithProgids" "${MyAppProgId}"
  DeleteRegKey HKCU "Software\Classes\meshranium"
  DeleteRegKey HKCU "${MyAppUninstallKey}"

  RMDir /r "$INSTDIR"
  System::Call 'shell32::SHChangeNotify(i 0x08000000, i 0, p 0, p 0)'
SectionEnd
