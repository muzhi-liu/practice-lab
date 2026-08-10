# Create a Start Menu + Desktop shortcut that launches Practice Lab.
# Run once from the repository root:  .\scripts\make_shortcut.ps1
$ErrorActionPreference = "Stop"
$repo = Split-Path -Parent $PSScriptRoot
$python = Join-Path $repo ".venv\Scripts\pythonw.exe"   # pythonw = no console window
if (-not (Test-Path $python)) { $python = Join-Path $repo ".venv\Scripts\python.exe" }
if (-not (Test-Path $python)) { throw "Run .\scripts\setup.ps1 first (no .venv found)." }

$shell = New-Object -ComObject WScript.Shell
foreach ($dir in @([Environment]::GetFolderPath("Desktop"),
                   (Join-Path $env:APPDATA "Microsoft\Windows\Start Menu\Programs"))) {
    $lnk = $shell.CreateShortcut((Join-Path $dir "Practice Lab.lnk"))
    $lnk.TargetPath = $python
    $lnk.Arguments = "-m practice_lab.cli start"
    $lnk.WorkingDirectory = $repo
    $lnk.Description = "Open the Practice Lab local dashboard"
    $lnk.Save()
    Write-Host "Created shortcut: $(Join-Path $dir 'Practice Lab.lnk')"
}
Write-Host "Double-click 'Practice Lab' to launch the dashboard."
