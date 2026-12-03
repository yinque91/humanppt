param([Parameter(Mandatory=$true)][string]$OfficeFolder)
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
if (!(Test-Path -LiteralPath (Join-Path $OfficeFolder "program/soffice.exe"))) { throw "Pass the extracted LibreOffice root." }
python -m venv .build-env
& ./.build-env/Scripts/python.exe -m pip install -r requirements.txt
if ($LASTEXITCODE) { throw "Dependency installation failed" }
& ./.build-env/Scripts/python.exe -m PyInstaller --noconfirm --windowed --onedir --name HumanPPT --collect-data pptx --collect-all pypdfium2_raw app.py
if ($LASTEXITCODE) { throw "Packaging failed" }
Copy-Item assets dist/HumanPPT/assets -Recurse -Force
robocopy $OfficeFolder dist/HumanPPT/office /E /XF libreoffice.msi /R:1 /W:1 /NFL /NDL
if ($LASTEXITCODE -ge 8) { throw "Office copy failed" }
Write-Host "dist/HumanPPT/HumanPPT.exe"

