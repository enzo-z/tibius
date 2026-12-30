# tr.ps1 — atalho para o transcriber
# Uso: .\tr.ps1 video.mp4 [--preset preview|trecho|sessao] [--start HH:MM:SS] [--end HH:MM:SS]
# Preset padrao: sessao

$scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
& "$scriptDir\.venv\Scripts\python.exe" "$scriptDir\transcriber.py" @args
