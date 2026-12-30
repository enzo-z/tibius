# tibius

Ferramenta local para transcrever sessões de RPG de mesa (campanha em Exandria) em pt-BR, com vários falantes, vocabulário de fantasia e saída organizada no vault do Obsidian. Usuário único: o Enzo, nesta máquina (Windows 11 nativo).

## Onde está cada coisa

- **O que construir e por quê:** a spec e os tickets vivem no GitHub Issues. Contexto de origem em `docs/BRIEFING.md`.
- **Régua de qualidade:** `CONSTRAINTS.md`. Leia antes de escrever código. A régua só muda por decisão do Enzo.
- **Vocabulário do domínio e decisões de arquitetura:** `GLOSSARY.md` e `docs/adr/` (criados sob demanda).
- **Como a fábrica autônoma trabalha:** skill `fabrica` em `.claude/skills/fabrica/`.
- **Como escrever testes que protegem comportamento:** `docs/agents/referencias/writing-good-tests.md`.
- **Como validar uma medição de desempenho:** `docs/agents/referencias/benchmark-checklist.md` (leia o arquivo; ele não é invocável como skill).
- **Configuração do ambiente e sequência de partida:** `docs/ROTEIRO-DE-PARTIDA.md`.

## Ambiente

- Windows 11 nativo. O pipeline de áudio roda aqui, porque a GPU (AMD RX 7600) só é usada via Vulkan no Windows.
- Python 3.12 gerenciado com `uv`. Dependências em `pyproject.toml`.
- Comandos de checagem: os da coluna "Verificado por" em `CONSTRAINTS.md`.

## Regras que valem sempre

- Áudios e assinaturas de voz são privados e nunca saem desta máquina. O texto das transcrições só pode ir para o Claude, pela assinatura do Enzo e sem custo adicional. Ver `docs/adr/0001-texto-ao-claude-audio-local.md`.
- O vault real (caminho em `.fabrica/config.json`) é somente leitura durante o desenvolvimento. Testes escrevem numa cópia em `tests/fixtures/vault/`.
- Segredos (`HF_TOKEN` e afins) vêm de variável de ambiente; o repo guarda só `.env.example`.
- Código em inglês, mensagens ao usuário em português.
- Afirmação de "passou" vem acompanhada do comando rodado e da saída, na mesma mensagem.

## Agent skills

### Issue tracker

Specs e tickets vivem no GitHub Issues de `enzo-z/tibius`, via `gh`. Ver `docs/agents/issue-tracker.md`.

### Triage labels

Os cinco papéis canônicos, com os nomes padrão. Ver `docs/agents/triage-labels.md`.

### Domain docs

Contexto único: `GLOSSARY.md` e `docs/adr/` na raiz. Ver `docs/agents/domain.md`.
