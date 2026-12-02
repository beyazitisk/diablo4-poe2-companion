<#
.SYNOPSIS
    Launch or test the Diablo IV Build Companion live overlay.
.EXAMPLES
    .\run-overlay.ps1                      # Live overlay for Diablo IV (hover item + press F2)
    .\run-overlay.ps1 -AnyWindow           # Test F2 hotkey against any window (e.g. screenshot in Photos)
    .\run-overlay.ps1 -Preview             # Show a live on-screen demo card without launching Diablo IV
    .\run-overlay.ps1 -Hotkey Alt+Q -Stage starter
#>
param(
    [string]$Hotkey = "F2",
    [string]$TriageHotkey = "F3",
    [string]$Build = "",
    [string]$Stage = "",
    [ValidateSet("winrt", "rapidocr")]
    [string]$Engine = "winrt",
    [ValidateSet("en", "tr")]
    [string]$Lang = "",
    [switch]$AnyWindow,
    [switch]$DebugCaptures,
    [switch]$OwnsDlc,
    [switch]$VoH,
    [switch]$LoH,
    [switch]$Preview,
    [string]$PreviewImage = ""
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
$Python = Join-Path $Root ".venv\Scripts\python.exe"

if (-not (Test-Path $Python)) {
    Write-Host "ERROR: Virtual environment not found at $Python" -ForegroundColor Red
    Write-Host "Create it with: py -3.12 -m venv .venv; .\.venv\Scripts\pip.exe install -e '.[onnx,dev]'" -ForegroundColor Yellow
    exit 1
}

$ArgsList = @("-m", "d4companion.overlay", "--hotkey", $Hotkey, "--triage-hotkey", $TriageHotkey, "--engine", $Engine)

if ($Build) {
    $ArgsList += @("--build", $Build)
}
if ($Stage) {
    $ArgsList += @("--stage", $Stage)
}
if ($AnyWindow) {
    $ArgsList += "--any-window"
}
if ($DebugCaptures) {
    $ArgsList += "--debug-captures"
}
if ($OwnsDlc) {
    $ArgsList += "--owns-dlc"
}
if ($VoH) {
    $ArgsList += "--voh"
}
if ($LoH) {
    $ArgsList += "--loh"
}
if ($Lang) {
    $ArgsList += @("--lang", $Lang)
}

if ($Preview -or $PreviewImage) {
    $Img = $PreviewImage
    if (-not $Img) {
        $Candidates = @(
            (Join-Path $Root "test-images\item-01 (1).png"),
            (Join-Path $Root "test-images\item-01 (3).png")
        )
        $Img = $Candidates | Where-Object { Test-Path $_ } | Select-Object -First 1
    }
    if (-not $Img -or -not (Test-Path $Img)) {
        Write-Host "ERROR: No preview image found. Pass -PreviewImage 'path\to\screenshot.png'." -ForegroundColor Red
        exit 1
    }
    Write-Host "Showing live overlay preview for: $Img" -ForegroundColor Cyan
    $ArgsList += @("--preview", $Img, "--hide-ms", "6000")
    & $Python @ArgsList
    exit $LASTEXITCODE
}

Write-Host "============================================================" -ForegroundColor DarkYellow
Write-Host "  Diablo IV Build Companion - Live Overlay" -ForegroundColor Yellow
Write-Host "============================================================" -ForegroundColor DarkYellow
Write-Host "  Hotkeys: $Hotkey (Scan) | $TriageHotkey (Auto-Scan) | F4 (Skills) | F5 (Paragon)"
Write-Host "  Engine : $Engine"
if ($AnyWindow) {
    Write-Host "  Focus  : ANY window (test mode enabled)" -ForegroundColor Cyan
} else {
    Write-Host "  Focus  : Diablo IV window only (use -AnyWindow to test outside game)"
}
Write-Host "  Tray   : Right-click the 'D4' icon near the Windows clock for"
Write-Host "           Build Switcher, Stages, Importer, Audit, Town Triage, or Quit."
Write-Host "============================================================" -ForegroundColor DarkYellow

& $Python @ArgsList
exit $LASTEXITCODE
