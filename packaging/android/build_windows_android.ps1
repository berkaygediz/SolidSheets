param(
    [string]$KitRoot = "",
    [string]$Version = "",
    [int]$VersionCode = 0,
    [string]$Abi = "arm64-v8a",
    [string]$OutApk = "",
    [switch]$Install,
    [switch]$Launch
)

$ErrorActionPreference = "Stop"
$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
if (-not $Version) {
    $PyprojectPath = Join-Path $RepoRoot "pyproject.toml"
    $VersionMatch = Select-String -Path $PyprojectPath -Pattern '^\s*version\s*=\s*"([^"]+)"' | Select-Object -First 1
    if (-not $VersionMatch) {
        throw "Could not read project version from $PyprojectPath."
    }
    $Version = $VersionMatch.Matches[0].Groups[1].Value
}
if ($VersionCode -le 0) {
    if ($Version -notmatch '^(\d+)\.(\d+)\.(\d+)(?:\.(\d+))?$') {
        throw "Unsupported version format: $Version"
    }
    $BuildPart = 0
    if ($Matches.ContainsKey(4)) {
        $BuildPart = [int]$Matches[4]
    }
    $VersionCode = ([int]$Matches[1] * 1000000) + ([int]$Matches[2] * 10000) + ([int]$Matches[3] * 100) + $BuildPart
}
$SrcRoot = Join-Path $RepoRoot "src"
$BuildDir = Join-Path $RepoRoot "build\pyside_android_native"

if (-not $KitRoot) {
    $Candidates = @(
        $env:PYSIDE6_ANDROID_NATIVE_ROOT,
        (Join-Path (Split-Path $RepoRoot -Parent) "PySide6-Android-Native"),
        (Join-Path $HOME "source\repos\PySide6-Android-Native")
    ) | Where-Object { $_ -and (Test-Path (Join-Path $_ "windows\build_apk.py")) }
    if ($Candidates) {
        $KitRoot = ($Candidates | Select-Object -First 1)
    }
}

if (-not $KitRoot) {
    throw "PySide6-Android-Native kit not found. Set PYSIDE6_ANDROID_NATIVE_ROOT or pass -KitRoot <path>."
}

if (-not $OutApk) {
    $OutApk = Join-Path $RepoRoot "dist\SolidSheets-$Version-android-$Abi-debug.apk"
}

$BuildScript = Join-Path $KitRoot "windows\build_apk.py"
if (-not (Test-Path $BuildScript)) {
    throw "PySide6-Android-Native build_apk.py not found at: $BuildScript"
}

$ArgsList = @(
    $BuildScript,
    "--project-root", $SrcRoot,
    "--build-dir", $BuildDir,
    "--package-name", "io.github.berkaygediz.solidsheets",
    "--app-name", "SolidSheets",
    "--lib-name", "solidsheets",
    "--activity-class", "SolidSheetsActivity",
    "--package-dir", "solidsheets",
    "--extra-site-package", "openpyxl",
    "--extra-site-package", "et_xmlfile",
    "--extra-site-package", "xlrd",
    "--extra-site-package", "pyqtgraph",
    "--extra-site-package", "colorama",
    "--android-wheel", "https://files.pythonhosted.org/packages/e9/38/f7abab5f5a48866da203ab54b8426da301446899eb43068c2fb00d7321c6/numpy-2.6.0rc1-cp314-cp314-android_24_arm64_v8a.whl",
    "--entry", "solidsheets.app:main",
    "--version", $Version,
    "--version-code", "$VersionCode",
    "--abi", $Abi,
    "--icon", (Join-Path $RepoRoot "assets\icons\solidsheets.png"),
    "--manifest", (Join-Path $RepoRoot "packaging\android\AndroidManifest.xml"),
    "--out", $OutApk
)
if ($Install) { $ArgsList += "--install" }
if ($Launch) { $ArgsList += "--launch" }

$env:PYTHONUNBUFFERED = "1"
$VenvPython = Join-Path $RepoRoot ".venv\Scripts\python.exe"
if (Test-Path $VenvPython) {
    & $VenvPython @ArgsList
} else {
    & uv run python @ArgsList
}
$rc = $LASTEXITCODE
exit $rc
