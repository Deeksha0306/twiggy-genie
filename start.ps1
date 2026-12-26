$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
if (!(Test-Path .venv\Scripts\python.exe)) { py -3.12 -m venv .venv }
$python = '.\.venv\Scripts\python.exe'
& $python -m pip install -r requirements.txt
if ($LASTEXITCODE) { throw 'Dependency install failed' }
if (!(Test-Path data\twiggy_genie_v1\intents.json)) {
    & $python seed.py
    if ($LASTEXITCODE) { throw 'Dataset download failed' }
}
$env:PORT='8000'
& $python -m uvicorn server:app --port 8000
