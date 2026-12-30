# Constraints

Última revisão: 2026-12-30, por Enzo.

A régua de qualidade do projeto. Formato adaptado de `constraint-driven-development` (Addy Osmani, MIT). Cada linha imposta nomeia o comando que dá o veredito. Uma dimensão com número e sem comando é intenção, não régua.

## Piso (sempre imposto)

- Nenhum comentário de supressão novo: `# noqa`, `# type: ignore`, `# pragma: no cover`.
- Nenhum teste pulado ou apagado sem motivo na mensagem de commit: `pytest.mark.skip`, `pytest.mark.xfail`, arquivo de teste removido.
- Nenhum stub: `raise NotImplementedError` em código de produção.
- Nenhum segredo no código.
- Este arquivo e os demais caminhos protegidos não são alterados para fazer uma mudança passar.

Verificado por `uv run python scripts/guarda_piso.py`, que olha só o diff contra a branch padrão.

Única via para remover testes: um PR de poda, feito com a skill `prune-tests`, que lista cada teste removido com o motivo. Ele sai `so-humano`, e o CI só aceita a remoção depois que o Enzo aplica o label `poda-de-testes`.

## Imposto com número

| Dimensão | Regra | Verificado por | Roda em |
|---|---|---|---|
| Lint | Zero erros | `uv run ruff check .` | fim de ticket, CI |
| Formato | Sem diferenças | `uv run ruff format --check .` | fim de ticket, CI |
| Testes | Todos passam | `uv run pytest -m "not gpu"` | fim de ticket, CI |
| Piso | Zero violações | `uv run python scripts/guarda_piso.py` | fim de ticket, CI |

Os testes marcados `gpu` rodam só nesta máquina, pela skill de medição, quando ela existir.

## Medido, ainda não imposto (catraca)

Sem meta inventada: mede-se o valor de hoje e ele não pode piorar. Quando melhorar, atualiza-se a linha.

| Métrica | Hoje | Direção | Como medir |
|---|---|---|---|
| WER no conjunto golden | a medir | não pode subir | a definir no ticket de medição |
| Acerto de termos do léxico no golden | a medir | não pode cair | a definir no ticket de medição |
| Erro de atribuição de falante no golden | a medir | não pode subir | a definir no ticket de medição |
| Fator de tempo real (sessão de 1 h) | a medir | não pode piorar além do ruído | a definir no ticket de benchmark |

Tolerância da catraca: a variação entre duas execuções idênticas, medida no ticket de benchmark.

## Critério externo

O conjunto golden é corrigido de ouvido pelo Enzo. É o único juiz que o agente não escreveu. Ele mora em `tests/golden/` e é caminho protegido.

## Caminhos protegidos (só o Enzo altera)

- `CONSTRAINTS.md`
- `.claude/` (hooks, settings, skills)
- `.fabrica/nivel` e `.fabrica/config.json`
- `.github/`
- `scripts/guarda_piso.py`
- `tests/golden/`

Um PR que toca nesses caminhos nunca tem merge automático e sai com o label `so-humano`.

## Exceções

| ID | Regra | Caminho | Motivo | Dono | Expira |
|---|---|---|---|---|---|
| | | | | | |

## Nível de confiança da fábrica

Valor em `.fabrica/nivel`. Nível 1: a fábrica abre o PR e para; o Enzo faz o merge. Nível 2: merge automático quando CI e revisão estão limpos e o PR não é `so-humano`. A subida para o nível 2 é do Enzo, depois de cinco PRs da fábrica aceitos sem alteração.
