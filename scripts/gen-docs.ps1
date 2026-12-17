$ErrorActionPreference = "Stop"
$python = if (Test-Path ".\venv\Scripts\python.exe") { ".\venv\Scripts\python.exe" } else { "python" }
& $python scripts/gen_docs.py
