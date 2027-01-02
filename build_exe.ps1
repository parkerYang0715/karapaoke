<#
.SYNOPSIS
    Package Karapaoke into a Windows executable (.exe) using PyInstaller.

.DESCRIPTION
    Builds KaraokePlayer.exe from karaoke.py, ktv/, and ktv_settings.py.
    Automatically checks Python, installs requirements + PyInstaller if missing,
    and optionally bundles local VLC binaries so target PCs don't need VLC installed.

.PARAMETER OneDir
    Build a folder distribution (dist\KaraokePlayer\KaraokePlayer.exe) instead of a
    single-file executable. Launches faster, especially when combined with -BundleVlc.

.PARAMETER BundleVlc
    Include local VLC DLLs (libvlc.dll, libvlccore.dll) and plugins/ in the build so
    the packaged app can run on Windows PCs without VLC pre-installed.

.PARAMETER Console
    Keep a console window open for debugging errors (default: windowed / no console).

.PARAMETER Clean
    Remove previous build/, dist/, and *.spec artifacts before packaging.

.EXAMPLE
    .\build_exe.ps1
    Build single-file dist\KaraokePlayer.exe (uses VLC installed on target Windows PC).

.EXAMPLE
    .\build_exe.ps1 -BundleVlc -OneDir
    Build portable dist\KaraokePlayer\ folder with VLC bundled inside.
#>

[CmdletBinding()]
param(
    [switch]$OneDir,
    [switch]$BundleVlc,
    [switch]$Console,
    [switch]$Clean
)

$ErrorActionPreference = "Stop"

$ProjectDir = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $ProjectDir

$AppName = "KaraokePlayer"
$EntryScript = Join-Path $ProjectDir "karaoke.py"

Write-Host "========================================" -ForegroundColor Cyan
Write-Host "  Karapaoke Windows .exe Builder" -ForegroundColor Cyan
Write-Host "========================================" -ForegroundColor Cyan

# 1. Locate Python
$PythonCmd = $null
$PythonArgs = @()

if (Get-Command py -ErrorAction SilentlyContinue) {
    $PythonCmd = "py"
    $PythonArgs = @("-3")
} elseif (Get-Command python -ErrorAction SilentlyContinue) {
    $PythonCmd = "python"
} else {
    Write-Error "Python 3.10+ not found on PATH. Install it first: winget install -e --id Python.Python.3.12"
    exit 1
}

function Invoke-Python {
    param([string[]]$Arguments)
    & $PythonCmd @($PythonArgs + $Arguments)
}

$PyInfo = Invoke-Python @("-c", "import sys, struct; print(sys.version.split()[0], str(struct.calcsize('P')*8) + '-bit', '-', sys.executable)")
if ($LASTEXITCODE -ne 0) {
    Write-Error "Failed to execute Python ($PythonCmd)."
    exit 1
}
Write-Host "[1/5] Python: $PyInfo" -ForegroundColor Green

$PyBits = Invoke-Python @("-c", "import struct; print(struct.calcsize('P')*8)")

# 2. Install / verify dependencies & PyInstaller
Write-Host "[2/5] Installing/checking dependencies (requirements.txt + pyinstaller)..." -ForegroundColor Yellow
Invoke-Python @("-m", "pip", "install", "--upgrade", "pip") | Out-Null
Invoke-Python @("-m", "pip", "install", "-r", "requirements.txt", "pyinstaller")
if ($LASTEXITCODE -ne 0) {
    Write-Error "Failed to install Python dependencies or PyInstaller."
    exit 1
}

# 3. Clean previous build artifacts if requested
if ($Clean) {
    Write-Host "[3/5] Cleaning previous build/, dist/, and spec files..." -ForegroundColor Yellow
    Remove-Item -Recurse -Force -ErrorAction SilentlyContinue (Join-Path $ProjectDir "build")
    Remove-Item -Recurse -Force -ErrorAction SilentlyContinue (Join-Path $ProjectDir "dist")
    Remove-Item -Force -ErrorAction SilentlyContinue (Join-Path $ProjectDir "$AppName.spec")
} else {
    Write-Host "[3/5] Keeping existing cache (use -Clean for a fresh rebuild)." -ForegroundColor DarkGray
}

# 4. Assemble PyInstaller arguments
$PyInstallerArgs = @(
    "-m", "PyInstaller",
    "--noconfirm",
    "--name", $AppName,
    "--collect-all", "yt_dlp",
    "--collect-submodules", "ktv",
    "--hidden-import", "vlc",
    "--hidden-import", "ktv_settings",
    "--hidden-import", "tkinter"
)

if ($OneDir) {
    $PyInstallerArgs += "--onedir"
} else {
    $PyInstallerArgs += "--onefile"
}

if ($Console) {
    $PyInstallerArgs += "--console"
} else {
    $PyInstallerArgs += "--windowed"
}

# Optional: bundle VLC runtime
$VlcDir = $null
if ($BundleVlc) {
    $Candidates = @()
    if ($PyBits -eq "64") {
        $Candidates += (Join-Path $env:ProgramFiles "VideoLAN\VLC")
        $Candidates += (Join-Path ${env:ProgramFiles(x86)} "VideoLAN\VLC")
    } else {
        $Candidates += (Join-Path ${env:ProgramFiles(x86)} "VideoLAN\VLC")
        $Candidates += (Join-Path $env:ProgramFiles "VideoLAN\VLC")
    }

    foreach ($c in $Candidates) {
        if ($c -and (Test-Path (Join-Path $c "libvlc.dll"))) {
            $VlcDir = $c
            break
        }
    }

    if (-not $VlcDir) {
        Write-Error "Requested -BundleVlc, but libvlc.dll was not found. Install $PyBits-bit VLC first."
        exit 1
    }

    Write-Host "[4/5] Bundling VLC runtime from: $VlcDir" -ForegroundColor Cyan
    $PyInstallerArgs += @("--add-binary", "$VlcDir\libvlc.dll;vlc")
    if (Test-Path (Join-Path $VlcDir "libvlccore.dll")) {
        $PyInstallerArgs += @("--add-binary", "$VlcDir\libvlccore.dll;vlc")
    }
    if (Test-Path (Join-Path $VlcDir "plugins")) {
        $PyInstallerArgs += @("--add-data", "$VlcDir\plugins;vlc\plugins")
    }
} else {
    Write-Host "[4/5] Building without bundled VLC (target PC needs $PyBits-bit VLC installed)." -ForegroundColor DarkGray
}

$PyInstallerArgs += $EntryScript

# 5. Run PyInstaller
Write-Host "[5/5] Running PyInstaller..." -ForegroundColor Yellow
Invoke-Python $PyInstallerArgs
if ($LASTEXITCODE -ne 0) {
    Write-Error "PyInstaller build failed."
    exit 1
}

Write-Host ""
Write-Host "Build succeeded!" -ForegroundColor Green
if ($OneDir) {
    $OutExe = Join-Path $ProjectDir "dist\$AppName\$AppName.exe"
    Write-Host "Output folder : $(Join-Path $ProjectDir "dist\$AppName")" -ForegroundColor Cyan
    Write-Host "Executable    : $OutExe" -ForegroundColor Cyan
} else {
    $OutExe = Join-Path $ProjectDir "dist\$AppName.exe"
    Write-Host "Executable    : $OutExe" -ForegroundColor Cyan
}
Write-Host "Note: karaoke_data.json will be saved next to the .exe automatically." -ForegroundColor DarkGray
