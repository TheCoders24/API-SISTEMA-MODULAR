# Servidor de desarrollo sin ruido de WatchFiles.
# uvicorn permite excluir patrones; `fastapi dev` no expone --reload-exclude
# y watchfiles termino espiando .git, .venv y __pycache__ (miles de eventos
# por cada commit). Ejecutar desde la raiz del proyecto:
#
#   .\scripts\dev.ps1
#
$ErrorActionPreference = "Stop"

& "$PSScriptRoot\..\.venv\Scripts\uvicorn.exe" `
    main:app `
    --reload `
    --reload-exclude ".git/*" `
    --reload-exclude ".venv/*" `
    --reload-exclude "**/__pycache__/*" `
    --reload-exclude "docs/*" `
    --host 127.0.0.1 `
    --port 8000
