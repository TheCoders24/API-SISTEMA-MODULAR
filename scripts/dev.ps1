# Servidor de desarrollo sin ruido de WatchFiles.
# Se delega en scripts/dev.py: PowerShell 5.1 expande los globs de
# --reload-exclude aunque se usen comillas simples.
#
#   .\scripts\dev.ps1
#
$ErrorActionPreference = "Stop"
& "$PSScriptRoot\..\.venv\Scripts\python.exe" "$PSScriptRoot\dev.py"
