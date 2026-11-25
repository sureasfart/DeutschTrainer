param([string]$Python = "python")
$ErrorActionPreference = "Stop"
Push-Location $PSScriptRoot
try {
    & $Python -m PyInstaller --clean --noconfirm --onedir --windowed --name DeutschTrainer-Web --add-data "web:web" --add-data "data:data" web_app.py
    if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed" }
    $bundle = "dist/DeutschTrainer-Web"
    Copy-Item -LiteralPath "CREDITS.md","README.md" -Destination $bundle
    New-Item -ItemType Directory -Path "$bundle/data" -Force | Out-Null
    Copy-Item -LiteralPath "data/NOUN_SOURCES.md","data/german_prepositions_LICENSE.txt" -Destination "$bundle/data"
    & $Python tests/smoke.py "$bundle/DeutschTrainer-Web.exe"
    if ($LASTEXITCODE -ne 0) { throw "Packaged executable smoke test failed" }
    Compress-Archive -Path $bundle -DestinationPath "dist/DeutschTrainer-Web-windows-x64.zip" -Force
} finally { Pop-Location }
