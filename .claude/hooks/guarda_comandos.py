#!/usr/bin/env python3
"""Hook PreToolUse: barra comandos e escritas que a fábrica não pode fazer.

Lê o JSON do hook no stdin. Sai com 2 e o motivo no stderr para barrar, 0 para deixar passar.
Sem dependências. Falha aberta só quando a entrada não é um JSON de hook reconhecível.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys


def raiz() -> str:
    return os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd()


def carregar_config(base: str) -> dict:
    try:
        with open(os.path.join(base, ".fabrica", "config.json"), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def nivel(base: str) -> int:
    try:
        with open(os.path.join(base, ".fabrica", "nivel"), encoding="utf-8") as f:
            return int(f.read().strip())
    except (OSError, ValueError):
        return 1


def normalizar(caminho: str) -> str:
    c = caminho.replace("\\", "/")
    m = re.match(r"^/([A-Za-z])/(.*)$", c)  # forma do Git Bash: /c/Users/...
    if m:
        c = f"{m.group(1)}:/{m.group(2)}"
    c = re.sub(r"/+", "/", c).rstrip("/")
    return c.lower()


def absoluto(caminho: str) -> bool:
    c = caminho.replace("\\", "/")
    return bool(re.match(r"^([A-Za-z]:/|/)", c))


def dentro(caminho: str, pasta: str) -> bool:
    c, p = normalizar(caminho), normalizar(pasta).rstrip("/")
    return c == p or c.startswith(p + "/")


PROTEGIDOS = (
    "CONSTRAINTS.md",
    ".claude",
    ".github",
    ".fabrica/nivel",
    ".fabrica/config.json",
    "scripts/guarda_piso.py",
    "tests/golden",
)

ESCRITA_SHELL = re.compile(
    r"(>{1,2}|\brm\b|\bmv\b|\bcp\b|\bdel\b|\btee\b|\bsed\s+-i|\bRemove-Item\b|\bSet-Content\b"
    r"|\bOut-File\b|\bMove-Item\b|\bCopy-Item\b|\bNew-Item\b|\bmkdir\b|\btouch\b)",
    re.IGNORECASE,
)

# Aliases curtos só contam em posição de comando, para não casar com palavras soltas em caminhos.
ESCRITA_POWERSHELL = re.compile(
    r"\b(?:Add|Clear)-Content\b|\b(?:Clear|Rename|Set)-Item\b|\b(?:Set|New|Remove|Clear)-ItemProperty\b"
    r"|\bTee-Object\b|\bExport-\w+|\b(?:Expand|Compress)-Archive\b|\bStart-Transcript\b|\bSet-Acl\b"
    r"|\s-OutFile\b|\b(?:robocopy|xcopy)\b"
    r"|(?:^|[;|&\n({=])\s*(?:ri|rd|rmdir|erase|sc|ac|clc|cli|ni|md|mi|move|copy|cpi|ren|rni|si|sp)(?=\s|$)"
    r"|::(?:Write|Append|Create|Delete|Move|Copy|Replace|Open(?:Write)?\b|Set)\w*"
    r"|\.(?:Delete|MoveTo|CopyTo|Create\w*)\(|\bStreamWriter\b",
    re.IGNORECASE,
)


def normalizar_powershell(comando: str) -> str:
    """Reduz o comando do PowerShell à forma que as regras escritas para o Bash reconhecem."""
    c = re.sub(r"`\r?\n", " ", comando)
    # Executáveis não diferenciam maiúsculas e podem vir com .exe, aspas ou caminho completo.
    c = re.sub(
        r"\"[^\"\n]*[\\/](git|gh)(?:\.exe)?\"|'[^'\n]*[\\/](git|gh)(?:\.exe)?'",
        lambda m: (m.group(1) or m.group(2)).lower(),
        c,
        flags=re.IGNORECASE,
    )
    c = re.sub(
        r"([\"']?)\b(git|gh)(?:\.exe)?\1(?=\s)",
        lambda m: m.group(2).lower(),
        c,
        flags=re.IGNORECASE,
    )
    # Descartar ou juntar fluxos não escreve em arquivo.
    return re.sub(r"[\d*]?>{1,2}\s*(?:\$null\b|&\d)", " ", c, flags=re.IGNORECASE)


def checar_powershell(comando: str, base: str, cfg: dict) -> str | None:
    return checar_bash(
        normalizar_powershell(comando), base, cfg, (ESCRITA_SHELL, ESCRITA_POWERSHELL)
    )


def branch_atual(base: str) -> str:
    try:
        r = subprocess.run(
            ["git", "rev-parse", "--abbrev-ref", "HEAD"],
            cwd=base,
            capture_output=True,
            check=False,
            text=True,
            timeout=10,
        )
    except (OSError, subprocess.SubprocessError):
        return ""
    return r.stdout.strip() if r.returncode == 0 else ""


def push_na_padrao(comando: str, base: str, padrao: str) -> bool:
    """Verdadeiro quando algum `git push` do comando pode atualizar a branch padrão."""
    for trecho in re.split(r"[;&|\n()]+", comando):
        m = re.search(r"\bgit\b(?:\s+-\S+(?:\s+\S+)?)*?\s+push\b(.*)", trecho)
        if not m:
            continue
        palavras = [w.strip("\"'") for w in m.group(1).split()]
        palavras = [w for w in palavras if w and not re.match(r"^\d*[<>]", w)]
        opcoes = [w for w in palavras if w.startswith("-")]
        posicionais = [w for w in palavras if not w.startswith("-")]
        if any(o in ("--all", "--mirror") for o in opcoes):
            return True
        refs = posicionais[1:]
        na_padrao = branch_atual(base) == padrao
        if not refs:
            if na_padrao:
                return True
            continue
        for ref in refs:
            destino = ref.split(":")[-1].lstrip("+").removeprefix("refs/heads/")
            if destino == padrao or (destino in ("HEAD", "@") and na_padrao):
                return True
    return False


def checar_bash(
    comando: str,
    base: str,
    cfg: dict,
    escritas: tuple[re.Pattern[str], ...] = (ESCRITA_SHELL,),
) -> str | None:
    regras = [
        (
            r"\bgit\s+push\b[^\n;&|]*(\s--force(?!-with-lease)\b|\s-f\b)",
            "push forçado sem --force-with-lease",
        ),
        (r"\bgit\s+reset\s+--hard\b", "git reset --hard"),
        (r"\bgit\s+clean\s+-[a-zA-Z]*f", "git clean -f"),
        (r"\bgit\s+branch\s+-D\b", "git branch -D"),
        (
            r"\bgit\s+(checkout|restore)\s+\.(\s|$)",
            "descartar todas as mudanças locais",
        ),
        (r"\bgit\s+worktree\s+remove\b[^\n;&|]*--force", "remover worktree à força"),
        (r"--no-verify\b", "pular verificações com --no-verify"),
        (r"\bgh\s+pr\s+merge\b[^\n;&|]*--admin\b", "merge com --admin"),
        (r"\bgh\s+repo\s+delete\b", "apagar o repositório"),
    ]
    if push_na_padrao(comando, base, cfg.get("branch_padrao", "main")):
        return (
            "Barrado: push direto na branch padrão. Trabalhe numa branch ticket/<n>-<slug> "
            "e abra um PR."
        )
    for padrao_re, motivo in regras:
        if re.search(padrao_re, comando):
            return f"Barrado: {motivo}. Se for mesmo necessário, estacione o ticket para o Enzo."
    if re.search(r"\bgh\s+pr\s+merge\b", comando) and nivel(base) < 2:
        return (
            "Barrado: merge no nível de confiança 1. Marque o PR como ready-for-human; "
            "quem faz o merge é o Enzo."
        )
    if "poda-de-testes" in comando and os.path.exists(
        os.path.join(base, ".fabrica", "em-execucao")
    ):
        return (
            "Barrado: o label poda-de-testes libera a remoção de testes no CI. "
            "Só o Enzo o aplica, depois de ler o PR de poda."
        )
    vault = cfg.get("vault_real")
    if vault:
        nome = os.path.basename(normalizar(vault))
        if (
            nome
            and nome.lower() in comando.lower()
            and any(e.search(comando) for e in escritas)
        ):
            return (
                "Barrado: comando de escrita que menciona o vault real. "
                "Durante o desenvolvimento escreva só em tests/fixtures/vault/."
            )
    return None


def checar_escrita(caminho: str, base: str, cfg: dict) -> str | None:
    if not caminho:
        return None
    alvo = caminho if absoluto(caminho) else os.path.join(base, caminho)
    vault = cfg.get("vault_real")
    if vault and dentro(alvo, vault):
        return "Barrado: escrita no vault real. Use tests/fixtures/vault/."
    if os.path.exists(os.path.join(base, ".fabrica", "em-execucao")):
        for p in PROTEGIDOS:
            if dentro(alvo, os.path.join(base, p)):
                return (
                    f"Barrado: {p} é caminho protegido durante uma execução da fábrica. "
                    "Abra um ticket ready-for-human com a mudança proposta."
                )
    return None


def main() -> int:
    try:
        dados = json.load(sys.stdin)
    except ValueError:
        return 0
    base = raiz()
    cfg = carregar_config(base)
    ferramenta = dados.get("tool_name", "")
    entrada = dados.get("tool_input") or {}
    motivo = None
    if ferramenta == "Bash":
        motivo = checar_bash(str(entrada.get("command", "")), base, cfg)
    elif ferramenta == "PowerShell":
        motivo = checar_powershell(str(entrada.get("command", "")), base, cfg)
    elif ferramenta in ("Write", "Edit", "NotebookEdit"):
        motivo = checar_escrita(
            str(entrada.get("file_path") or entrada.get("notebook_path") or ""),
            base,
            cfg,
        )
    if motivo:
        print(motivo, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
