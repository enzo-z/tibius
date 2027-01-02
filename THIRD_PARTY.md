# Material de terceiros

## Arquivos copiados sem alteração

| Arquivo neste repo | Origem | Commit | Licença |
|---|---|---|---|
| `.claude/skills/verification-before-completion/SKILL.md` | obra/superpowers, `skills/verification-before-completion/SKILL.md` | 522986d | MIT (`licencas/superpowers-LICENSE`) |
| `docs/agents/referencias/writing-good-tests.md` | obra/superpowers, `skills/test-driven-development/writing-good-tests.md` | 522986d | MIT (`licencas/superpowers-LICENSE`) |
| `docs/agents/referencias/benchmark-checklist.md` | cursor/plugins, `pstack/skills/benchmark-checklist/SKILL.md` | af458a9 | MIT (`licencas/pstack-LICENSE`) |
| `.claude/skills/blast-radius/SKILL.md` | brianzzs/bzhstack, `skills/blast-radius/SKILL.md` | b66672c | Sem arquivo de licença. Uso autorizado pelo autor (ver abaixo) |
| `.claude/skills/prune-tests/SKILL.md` | brianzzs/bzhstack, `skills/prune-tests/SKILL.md` | b66672c | Sem arquivo de licença. Uso autorizado pelo autor (ver abaixo) |

### Autorização do bzhstack

O repositório bzhstack não tinha arquivo de licença no commit b66672c. O autor, Brian, autorizou a instalação por mensagem ao Enzo em 2026-12-30, dizendo que o código é aberto e que esqueceu de anexar a licença. Em 2027-01-01, com base nessa mensagem, o Enzo decidiu manter as duas skills no repositório ao torná-lo público. A licença MIT deste projeto não as cobre: os direitos são do Brian, e quem quiser reutilizá-las deve consultar o repositório dele. Quando a licença entrar lá, copie-a para `licencas/` e atualize a tabela. Guarde a mensagem.

## Arquivos copiados com cortes

| Arquivo neste repo | Origem | Commit | O que mudou | Licença |
|---|---|---|---|---|
| `.claude/skills/revisar-tela/lista-vercel.md` | vercel-labs/web-interface-guidelines, `command.md` | 434b7f9 | Ficaram 53 das 90 regras, com o texto original; cabeçalho próprio | MIT (`licencas/web-interface-guidelines-LICENSE`) |

## Ideias adaptadas, com texto próprio

| Onde | De onde veio a ideia | Licença da origem |
|---|---|---|
| `.claude/skills/fabrica/SKILL.md`: um ticket por vez com TDD e revisão; tarefas, gatilhos e freios | mattpocock/skills (`implement`, `software-factory`), commit 558baad | MIT |
| `.claude/skills/fabrica/SKILL.md`: decidir e registrar, quatro paradas, laço de correção com teto, modelo por papel | obra/superpowers (`subagent-driven-development`), commit 522986d | MIT |
| `.claude/skills/fabrica/SKILL.md`: parar com o PR pronto; prefixo em comentários do agente | t3dotgg/tstack (`full-stop`, `leaving-pr-comments`), commit b4260d8 | MIT |
| `.claude/skills/fabrica/SKILL.md`: não travar no humano em trabalho reversível | cursor/plugins pstack (`principle-never-block-on-the-human`), commit af458a9 | MIT |
| `CONSTRAINTS.md` e `scripts/guarda_piso.py`: formato, catraca e guarda do piso | addyosmani/agent-skills (`constraint-driven-development`), commit abeb209 | MIT |
| Nível de confiança conquistado após cinco entregas limpas; limite de itens esperando o dono | EveryInc/compound-engineering-plugin (`afg`), commit 0352f7c | MIT |

## Instalado como plugin, fora deste repo

- `mattpocock-skills` (mattpocock/skills, MIT), pelo marketplace oficial do Claude Code.
