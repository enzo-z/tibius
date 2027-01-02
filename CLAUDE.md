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

## Cópia local em dia

Manter a `main` local atualizada é trabalho do agente, não do Enzo. Rode `git fetch origin` no começo da sessão, antes de criar uma branch, e sempre que um PR aparecer como integrado. Se a `main` local estiver atrás de `origin/main`, atualize sem perguntar e avise em uma linha:

- A `main` costuma estar aberta na pasta principal, a primeira de `git worktree list`. Estando em outra worktree, atualize lá também: `git -C <pasta principal> merge --ff-only origin/main`. Não use `git pull`: o Git desta máquina faz rebase no pull e recusa com qualquer arquivo alterado.
- Se a pasta principal estiver em outra branch, deixe-a como está e use `git fetch origin main:main`.
- Se o Git recusar, por mudança local ou histórico divergente, pare e conte ao Enzo o que impediu. Nada de `stash`, `reset`, `rebase` ou merge sem `--ff-only` para forçar.

Isso vale só para a `main`. Uma branch de trabalho só recebe a `main` quando a tarefa pedir.

## Agent skills

### Issue tracker

Specs e tickets vivem no GitHub Issues de `enzo-z/tibius`, via `gh`. Ver `docs/agents/issue-tracker.md`.

### Triage labels

Os cinco papéis canônicos, com os nomes padrão. Ver `docs/agents/triage-labels.md`.

### Domain docs

Contexto único: `GLOSSARY.md` e `docs/adr/` na raiz. Ver `docs/agents/domain.md`.
