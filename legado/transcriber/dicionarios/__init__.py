import importlib
import pkgutil
from pathlib import Path

DICIONARIO_TOTAL: dict[str, str] = {}
NOMES_TOTAL: list[str] = []

# Nomes por fonte, em ordem de prioridade crescente (campanha = última = maior)
# Chave: nome do módulo; valor: lista NOMES daquele módulo
NOMES_POR_FONTE: dict[str, list[str]] = {}

_pasta = Path(__file__).parent
_carregados: list[str] = []
_erros: list[str] = []

# Ordem de carregamento: primeiro → menor prioridade, último → maior prioridade
# dicionarios_campanha é sempre o último: sobrescreve tudo
_ORDEM_BASE = ["dicionario_dnd", "dicionario_wildemount"]
_CAMPANHA = "dicionarios_campanha"


def _carregar_modulo(nome: str) -> None:
    try:
        mod = importlib.import_module(f"dicionarios.{nome}")
        dic = getattr(mod, "DICIONARIO", {})
        nomes = getattr(mod, "NOMES", [])
        DICIONARIO_TOTAL.update(dic)
        NOMES_TOTAL.extend(nomes)
        NOMES_POR_FONTE[nome] = list(nomes)
        _carregados.append(f"{nome} ({len(dic)} termos, {len(nomes)} nomes)")
    except Exception as e:
        _erros.append(f"{nome}: {e}")


_ja_carregados = set(_ORDEM_BASE) | {_CAMPANHA}

for _nome in _ORDEM_BASE:
    if (_pasta / f"{_nome}.py").exists():
        _carregar_modulo(_nome)

for _info in sorted(pkgutil.iter_modules([str(_pasta)]), key=lambda x: x.name):
    if _info.name.startswith("dicionario_") and _info.name not in _ja_carregados:
        _carregar_modulo(_info.name)

# Campanha sempre por último — maior prioridade
if (_pasta / f"{_CAMPANHA}.py").exists():
    _carregar_modulo(_CAMPANHA)

NOMES_TOTAL = list(dict.fromkeys(NOMES_TOTAL))


def status() -> str:
    linhas = [f"  {d}" for d in _carregados]
    if _erros:
        linhas += [f"  ERRO ao carregar: {e}" for e in _erros]
    linhas.append(f"  Total: {len(DICIONARIO_TOTAL)} termos | {len(NOMES_TOTAL)} nomes no prompt")
    return "\n".join(linhas)
