# Install Library on Windows: its own Python environment and a Start menu shortcut, so you can search for "Library".
#   .\install-windows.ps1            install (or update after a git pull)
#   .\install-windows.ps1 -Remove    remove the shortcut (the index in %LOCALAPPDATA%\Library-app is kept)
param([switch]$Remove)
$ErrorActionPreference = "Stop"
$here = $PSScriptRoot
$lnk = Join-Path ([Environment]::GetFolderPath("Programs")) "Library.lnk"

if ($Remove) {
    Remove-Item $lnk -ErrorAction SilentlyContinue
    Write-Host "Removed the shortcut. To forget the index too, delete $env:LOCALAPPDATA\Library-app"
    return
}

$py = Join-Path $here ".venv\Scripts\python.exe"
if (-not (Test-Path $py)) {
    Write-Host "Making a Python environment for Library..."
    python -m venv (Join-Path $here ".venv")
}
& $py -m pip install --quiet --disable-pip-version-check pyside6 pymupdf
if ($LASTEXITCODE) { throw "Could not install PySide6 and PyMuPDF" }

$s = (New-Object -ComObject WScript.Shell).CreateShortcut($lnk)
$s.TargetPath = Join-Path $here ".venv\Scripts\pythonw.exe"
$s.Arguments = "-m library"
$s.WorkingDirectory = $here
$s.IconLocation = (Join-Path $here "library\icon.ico") + ",0"
$s.Description = "Every document you have, on one set of shelves"
$s.Save()
Write-Host "Installed. Search the Start menu for Library."
