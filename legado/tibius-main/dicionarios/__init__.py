"""
dicionarios/
============
Auto-descobre e mescla todos os arquivos dicionario_*.py desta pasta.

Para adicionar um dicionario novo:
  1. Crie um arquivo dicionario_suacampanha.py nesta pasta
  2. Defina DICIONARIO (dict) e NOMES (list) nele
  3. Pronto — sera carregado automaticamente na proxima execucao

Ordem de prioridade (ultimo tem prioridade):
  dicionario_dnd < dicionario_wildemount < dicionario_* (alfabetico) < dicionario_campanha
"""

import importlib
import pkgutil
from pathlib import Path

DICIONARIO_TOTAL: dict[str, str] = {}
NOMES_TOTAL: list[str] = []

_pasta = Path(__file__).parent
_carregados: list[str] = []
_erros: list[str] = []

# Prioridade explicita: dnd primeiro, wildemount por cima, resto por cima
_ORDEM_PRIORIDADE = ["dicionario_dnd", "dicionario_wildemount"]

def _carregar_modulo(nome: str) -> None:
    try:
        mod = importlib.import_module(f"dicionarios.{nome}")
        dic = getattr(mod, "DICIONARIO", {})
        nomes = getattr(mod, "NOMES", [])
        DICIONARIO_TOTAL.update(dic)
        NOMES_TOTAL.extend(nomes)
        _carregados.append(f"{nome} ({len(dic)} termos, {len(nomes)} nomes)")
    except Exception as e:
        _erros.append(f"{nome}: {e}")

# Carrega na ordem de prioridade primeiro
for _nome_prioritario in _ORDEM_PRIORIDADE:
    if (_pasta / f"{_nome_prioritario}.py").exists():
        _carregar_modulo(_nome_prioritario)

# Carrega os demais em ordem alfabetica (exceto os ja carregados)
for _info in sorted(pkgutil.iter_modules([str(_pasta)]), key=lambda x: x.name):
    if _info.name.startswith("dicionario_") and _info.name not in _ORDEM_PRIORIDADE:
        _carregar_modulo(_info.name)

# Remove duplicatas mantendo ordem e ultima ocorrencia como valida
NOMES_TOTAL = list(dict.fromkeys(NOMES_TOTAL))


def status() -> str:
    """Retorna um resumo dos dicionarios carregados."""
    linhas = [f"  {d}" for d in _carregados]
    if _erros:
        linhas += [f"  ERRO ao carregar: {e}" for e in _erros]
    linhas.append(f"  Total: {len(DICIONARIO_TOTAL)} termos | {len(NOMES_TOTAL)} nomes no prompt")
    return "\n".join(linhas)
