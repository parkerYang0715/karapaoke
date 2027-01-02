<#
.SYNOPSIS
    Package Karapaoke into a Windows executable (.exe) using uv + PyInstaller.

.DESCRIPTION
    Builds KaraokePlayer.exe from karaoke.py, ktv/, and ktv_settings.py.
    Uses uv to manage the Python environment and dependencies (pyproject.toml /
    uv.lock, including the 'build' dependency group for PyInstaller), and
    optionally bundles local VLC binaries so target PCs don't need VLC installed.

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

.PARAMETER SkipTools
    Do not copy local JS runtimes (deno/node/bun) or ffmpeg into dist\tools\.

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
    [switch]$Clean,
    [switch]$SkipTools
)

$ErrorActionPreference = "Stop"

$ProjectDir = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $ProjectDir

$AppName = "KaraokePlayer"
$EntryScript = Join-Path $ProjectDir "karaoke.py"

Write-Host "========================================" -ForegroundColor Cyan
Write-Host "  Karapaoke Windows .exe Builder (uv)" -ForegroundColor Cyan
Write-Host "========================================" -ForegroundColor Cyan

# 1. Locate uv
if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
    Write-Error "uv not found on PATH. Install it first: winget install -e --id astral-sh.uv"
    exit 1
}

$UvVer = & uv --version
Write-Host "[1/5] $UvVer" -ForegroundColor Green

# 2. Sync environment & build dependency group (includes PyInstaller)
Write-Host "[2/5] Syncing uv environment (uv sync --group build)..." -ForegroundColor Yellow
& uv sync --group build
if ($LASTEXITCODE -ne 0) {
    Write-Error "uv sync failed."
    exit 1
}

$PyInfo = & uv run python -c "import sys, struct; print(sys.version.split()[0], str(struct.calcsize('P')*8) + '-bit', '-', sys.executable)"
if ($LASTEXITCODE -ne 0) {
    Write-Error "Failed to execute Python via uv."
    exit 1
}
Write-Host "      Python: $PyInfo" -ForegroundColor Green

$PyBits = & uv run python -c "import struct; print(struct.calcsize('P')*8)"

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
    "run", "--group", "build", "pyinstaller",
    "--noconfirm",
    "--name", $AppName,
    "--collect-all", "yt_dlp",
    "--collect-submodules", "ktv",
    "--collect-data", "pykakasi",
    "--collect-data", "pypinyin",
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

# 5. Run PyInstaller via uv
Write-Host "[5/5] Running PyInstaller via uv..." -ForegroundColor Yellow
& uv @PyInstallerArgs
if ($LASTEXITCODE -ne 0) {
    Write-Error "PyInstaller build failed."
    exit 1
}

Write-Host ""
Write-Host "Build succeeded!" -ForegroundColor Green

# Copy local assets/ beside the built executable if present
$OutBaseDir = if ($OneDir) {
    Join-Path $ProjectDir "dist\$AppName"
} else {
    Join-Path $ProjectDir "dist"
}

$AssetsSrc = Join-Path $ProjectDir "assets"
if (Test-Path $AssetsSrc) {
    $AssetsDst = Join-Path $OutBaseDir "assets"
    Copy-Item -Recurse -Force $AssetsSrc $AssetsDst
    Write-Host "Copied assets : $AssetsDst" -ForegroundColor DarkGray
}

# Bundle available JS runtimes (deno / node / bun) + ffmpeg into tools/
# so yt-dlp can solve YouTube JS challenges and merge 720p MP4 on any PC.
if (-not $SkipTools) {
    $ToolsDst = Join-Path $OutBaseDir "tools"
    $BundledJs = @()
    foreach ($tool in @("deno", "node", "bun", "ffmpeg")) {
        $cmd = Get-Command $tool -ErrorAction SilentlyContinue
        if ($cmd -and (Test-Path $cmd.Source)) {
            if (-not (Test-Path $ToolsDst)) {
                New-Item -ItemType Directory -Force -Path $ToolsDst | Out-Null
            }
            Copy-Item -Force $cmd.Source (Join-Path $ToolsDst "$tool.exe")
            if ($tool -ne "ffmpeg") {
                $BundledJs += $tool
            }
            Write-Host "Bundled tool  : $tool.exe ($($cmd.Source))" -ForegroundColor DarkGray
        }
    }
    if ($BundledJs.Count -eq 0) {
        Write-Warning "No JS runtime (deno/node/bun) found on this PC. YouTube JS extraction may hit 403 on target PCs. Install Deno: winget install -e --id DenoLand.Deno"
    }
}

if ($OneDir) {
    $OutExe = Join-Path $ProjectDir "dist\$AppName\$AppName.exe"
    Write-Host "Output folder : $(Join-Path $ProjectDir "dist\$AppName")" -ForegroundColor Cyan
    Write-Host "Executable    : $OutExe" -ForegroundColor Cyan
} else {
    $OutExe = Join-Path $ProjectDir "dist\$AppName.exe"
    Write-Host "Executable    : $OutExe" -ForegroundColor Cyan
}
Write-Host "Note: karaoke_data.json will be saved next to the .exe automatically." -ForegroundColor DarkGray
