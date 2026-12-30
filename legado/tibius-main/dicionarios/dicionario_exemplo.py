"""
dicionario_exemplo.py
======================
Copie este arquivo com o nome da sua campanha, ex:
    dicionario_faerun.py
    dicionario_eberron.py
    dicionario_minhacampanha.py

Ele sera carregado automaticamente pelo sistema.

DICIONARIO  — correcoes aplicadas APOS a transcricao (busca e substitui).
              Use para nomes que o Whisper consistentemente escreve errado.

NOMES       — passados ao Whisper ANTES de transcrever.
              Use para nomes incomuns que voce quer que ele reconheca bem.
"""

# ──────────────────────────────────────────────────────────────
# DICIONARIO DE CORRECOES
# "como o Whisper escreve" -> "como deve ficar"
# A busca nao diferencia maiusculas de minusculas.
# ──────────────────────────────────────────────────────────────

DICIONARIO: dict[str, str] = {
    # Nomes de personagens jogadores
    # "Theron":   "Therron",
    # "Izadora":  "Isadora",

    # Nomes de NPCs importantes
    # "Aldric":   "Aldrik",
    # "Serafim":  "Seraphim",

    # Lugares
    # "Pedra Negra": "Pedranegra",
    # "Porto Real":  "Porto Ryal",

    # Termos especificos da campanha
    # "Ordem da Chama": "Ordem da Flama",
    # "Cristal Vivo":   "Cristal Vyvus",

    # Feiticos / habilidades customizadas
    # "Chama Sagrada":  "Chama Sacra",
}


# ──────────────────────────────────────────────────────────────
# NOMES PARA O PROMPT INICIAL
# Liste os nomes mais incomuns ou dificeis da sua campanha.
# Nao precisa repetir nomes simples (ex: "Ana", "Carlos").
# ──────────────────────────────────────────────────────────────

NOMES: list[str] = [
    # Personagens
    # "Therron", "Isadora", "Aldrik", "Seraphim",

    # Lugares
    # "Pedranegra", "Porto Ryal",

    # Organizacoes, deidades, itens
    # "Ordem da Flama", "Cristal Vyvus",
]
