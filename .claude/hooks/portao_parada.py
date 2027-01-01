#!/usr/bin/env python3
"""Hook Stop: lembra a fábrica de terminar limpa, uma vez por parada.

Só age quando o marcador .fabrica/em-execucao existe, e só na sessão cujo id está escrito nele.
Um marcador vazio, ou uma entrada sem id, não diz de quem é a execução: nesse caso barra todas.
Barra o encerramento (saída 2) enquanto houver trabalho não commitado ou o marcador não for removido.
Depois do lembrete, a parada seguinte passa (stop_hook_active), para não prender a fábrica que só
espera um subagente. O custo: ela pode parar de verdade depois de um só lembrete.
"""

import json
import os
import subprocess
import sys


def main() -> int:
    try:
        dados = json.load(sys.stdin)
    except ValueError:
        dados = None
    if not isinstance(dados, dict):
        dados = {}
    if dados.get("stop_hook_active") is True:
        return 0
    sessao = dados.get("session_id")
    base = os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd()
    marcador = os.path.join(base, ".fabrica", "em-execucao")
    if not os.path.exists(marcador):
        return 0
    try:
        with open(marcador, encoding="utf-8") as f:
            dona = f.read().strip()
    except (OSError, ValueError):
        dona = ""
    if dona and sessao and sessao != dona:
        return 0
    try:
        sujo = subprocess.run(
            ["git", "status", "--porcelain"],
            cwd=base,
            capture_output=True,
            check=False,
            text=True,
            timeout=30,
        ).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        sujo = ""
    linhas = [l for l in sujo.splitlines() if not l.endswith(".fabrica/em-execucao")]
    if linhas:
        print(
            "A execução da fábrica ainda está ativa e há mudanças sem commit:\n"
            + "\n".join(linhas[:15])
            + "\nFaça commit na branch do ticket ou estacione o ticket, depois siga o passo 10 da skill fabrica.",
            file=sys.stderr,
        )
        return 2
    print(
        "A execução da fábrica ainda está marcada como ativa. Conclua o passo 10 da skill fabrica: "
        "entregue ou estacione o ticket atual, escreva o relato final e remova .fabrica/em-execucao.",
        file=sys.stderr,
    )
    return 2


if __name__ == "__main__":
    sys.exit(main())
