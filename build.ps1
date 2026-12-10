param([string]$Python = "python")
$ErrorActionPreference = "Stop"
Push-Location $PSScriptRoot
try {
    & $Python -m PyInstaller --clean --noconfirm --onedir --windowed --name DeutschTrainer --add-data "data:data" main.py
    if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed" }
    $bundle = "dist/DeutschTrainer"
    Copy-Item -LiteralPath "CREDITS.md","README.md" -Destination $bundle
    Copy-Item -LiteralPath "wordhoard" -Destination $bundle -Recurse -Force
    New-Item -ItemType Directory -Path "$bundle/data" -Force | Out-Null
    Copy-Item -LiteralPath "data/NOUN_SOURCES.md","data/german_prepositions_LICENSE.txt" -Destination "$bundle/data"
    & $Python tests/packaged_smoke.py "$bundle/DeutschTrainer.exe"
    if ($LASTEXITCODE -ne 0) { throw "Packaged executable smoke test failed" }
    Compress-Archive -Path $bundle -DestinationPath "dist/DeutschTrainer-windows-x64.zip" -Force
} finally { Pop-Location }
