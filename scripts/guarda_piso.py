#!/usr/bin/env python3
"""Guarda do piso: procura, só no diff, as manobras que rebaixam a régua.

Contrato adaptado de floor-guard (constraint-driven-development, Addy Osmani, MIT).
Saídas: 0 limpo, 1 violação, 2 a guarda não conseguiu rodar. Um 2 nunca vale como 0.

Uso: python scripts/guarda_piso.py [--base <ref>] [--poda]   (base padrão: origin/main, depois main)

--poda vale para um PR de poda de testes (skill prune-tests) aprovado pelo Enzo com o label
poda-de-testes: libera só a remoção de testes e de asserções. As demais regras continuam.
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys

PROTEGIDOS = (
    "CONSTRAINTS.md",
    ".claude/",
    ".github/",
    ".fabrica/nivel",
    ".fabrica/config.json",
    "scripts/guarda_piso.py",
    "tests/golden/",
)

SUPRESSOES = [
    (re.compile(r"#\s*noqa\b"), "supressão de lint (# noqa)"),
    (re.compile(r"#\s*type:\s*ignore\b"), "supressão de tipos (# type: ignore)"),
    (re.compile(r"#\s*pragma:\s*no cover\b"), "código tirado da cobertura"),
    (
        re.compile(r"pytest\.mark\.(skip|skipif|xfail)\b"),
        "teste pulado ou marcado para falhar",
    ),
    (re.compile(r"@unittest\.skip"), "teste pulado"),
    (re.compile(r"pytest\.skip\("), "teste pulado em tempo de execução"),
]
STUB = re.compile(r"raise\s+NotImplementedError\b")


def git(*args: str) -> str | None:
    try:
        r = subprocess.run(
            # sem quotepath=false, o git põe entre aspas e codifica nomes com acento
            ["git", "-c", "core.quotepath=false", *args],
            capture_output=True,
            check=False,
            encoding="utf-8",
            errors="replace",
            timeout=60,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return r.stdout if r.returncode == 0 else None


def eh_teste(caminho: str) -> bool:
    nome = caminho.rsplit("/", 1)[-1]
    return (
        caminho.startswith("tests/")
        or nome.startswith("test_")
        or nome.endswith("_test.py")
    )


def protegido(caminho: str) -> bool:
    return any(caminho == p or caminho.startswith(p) for p in PROTEGIDOS)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base")
    ap.add_argument("--poda", action="store_true")
    args = ap.parse_args()

    if git("rev-parse", "--is-inside-work-tree") is None:
        print("guarda_piso: não é um repositório git", file=sys.stderr)
        return 2
    candidatos = [args.base] if args.base else ["origin/main", "main"]
    base = None
    for ref in candidatos:
        mb = git("merge-base", ref, "HEAD")
        if mb:
            base = mb.strip()
            break
    if not base:
        print(f"guarda_piso: sem merge-base com {candidatos}", file=sys.stderr)
        return 2

    nomes = git("diff", "--name-status", "--no-renames", base)
    corpo = git("diff", "--unified=0", "--no-renames", base)
    if nomes is None or corpo is None:
        print("guarda_piso: git diff falhou", file=sys.stderr)
        return 2

    violacoes: list[str] = []

    for linha in nomes.splitlines():
        if not linha.strip():
            continue
        status, caminho = linha.split("\t", 1)
        if protegido(caminho):
            violacoes.append(f"{caminho}: caminho protegido alterado ({status})")
        if status == "D" and eh_teste(caminho) and not args.poda:
            violacoes.append(f"{caminho}: arquivo de teste apagado")

    arquivo = ""
    numero = 0
    asserts: dict[str, int] = {}
    for linha in corpo.splitlines():
        if linha.startswith("+++ "):
            # o git põe um tab depois de nomes com espaço
            arquivo = linha[6:].removesuffix("\t") if linha.startswith("+++ b/") else ""
            continue
        if linha.startswith("--- "):
            continue
        m = re.match(r"@@ -\d+(?:,\d+)? \+(\d+)", linha)
        if m:
            numero = int(m.group(1))
            continue
        if not arquivo.endswith(".py"):
            continue
        if linha.startswith("+"):
            texto = linha[1:]
            for padrao, motivo in SUPRESSOES:
                if padrao.search(texto):
                    violacoes.append(f"{arquivo}:{numero}: {motivo}")
            if STUB.search(texto) and not eh_teste(arquivo):
                violacoes.append(f"{arquivo}:{numero}: stub (NotImplementedError)")
            if eh_teste(arquivo) and re.match(r"\s*assert\b", texto):
                asserts[arquivo] = asserts.get(arquivo, 0) + 1
            numero += 1
        elif (
            linha.startswith("-")
            and eh_teste(arquivo)
            and re.match(r"\s*assert\b", linha[1:])
        ):
            asserts[arquivo] = asserts.get(arquivo, 0) - 1

    for arq, saldo in sorted(asserts.items()):
        if saldo < 0 and not args.poda:
            violacoes.append(f"{arq}: {-saldo} asserção(ões) a menos do que antes")

    if violacoes:
        print("guarda_piso: a régua foi rebaixada neste diff:")
        for v in violacoes:
            print(f"  - {v}")
        return 1
    print("guarda_piso: limpo")
    return 0


if __name__ == "__main__":
    sys.exit(main())
