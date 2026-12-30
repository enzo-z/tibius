#!/usr/bin/env python3
"""Hook Stop: uma execução da fábrica só termina limpa.

Só age quando o marcador .fabrica/em-execucao existe, então conversas normais não são afetadas.
Barra o encerramento (saída 2) enquanto houver trabalho não commitado ou o marcador não for removido.
O próprio Claude Code encerra o turno após oito bloqueios seguidos sem chamada de ferramenta.
"""

import json
import os
import subprocess
import sys


def main() -> int:
    try:
        json.load(sys.stdin)
    except ValueError:
        pass
    base = os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd()
    marcador = os.path.join(base, ".fabrica", "em-execucao")
    if not os.path.exists(marcador):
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
