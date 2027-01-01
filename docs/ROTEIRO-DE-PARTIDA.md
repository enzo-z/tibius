# Roteiro de partida

Configuração do ambiente e sequência para colocar a fábrica rodando. Os passos marcados **(você)** só você pode fazer. O resto pode ser pedido ao Claude numa sessão na pasta do projeto.

Três coisas deste pacote não foram testadas na sua máquina: os hooks no Windows, o workflow de CI e o nome exato do plugin no marketplace. O passo 6 testa as duas primeiras antes de qualquer execução autônoma.

## 1. Instalar as ferramentas (você)

No PowerShell. Confirme cada identificador com `winget search <nome>` antes.

```powershell
winget install Git.Git
winget install astral-sh.uv
winget install Gyan.FFmpeg
winget install GitHub.cli
gh auth login
```

O Git for Windows traz o Git Bash, que é o shell onde os hooks rodam. O motor de transcrição é compilado nesta máquina: com o Visual Studio Build Tools 2022 (C++ e CMake) instalado, rode `scripts/build_whisper_cpp.sh` uma vez no Git Bash. Ele não precisa do Vulkan SDK. O motor fica em `trabalho/ferramentas/whisper.cpp`; para usar outra pasta, ou numa worktree, onde `trabalho/` não existe, indique-a na variável de ambiente `TIBIUS_WHISPER_CPP`.

## 2. Preparar a pasta (já feito)

O projeto se chama **tibius** e vive em `C:\Users\Administrador\source\repos\tibius`. A pasta foi criada em 2026-12-30 com este pacote na raiz e com as cópias do código antigo:

- `legado\transcriber\`: `transcriber.py`, `tr.ps1`, `README.md`, `dicionarios\`, `transcricoes\`, vindos de `Projetos\transcriber`.
- `legado\tibius-main\`: `transcrever.py` e `dicionarios\`, vindos de `Projetos\tibius-main`.

As duas pastas antigas ficaram intactas. O `.env` com o token do Hugging Face não foi copiado: copie-o você de `Projetos\transcriber` para a raiz. O `.gitignore` já o ignora.

A separação das vozes usa o pyannote e o torch, que somam cerca de 900 MB e por isso não vêm no `uv sync` comum. Para instalá-los:

```powershell
uv sync --extra diarizacao
```

Um `uv sync` sem a opção os remove; é só repetir o comando acima. No primeiro uso, o modelo é baixado do Hugging Face, e para isso é preciso:

1. **(você)** Aceitar os termos em <https://huggingface.co/pyannote/speaker-diarization-community-1>, com a sua conta.
2. **(você)** Ter um token de leitura na linha `HF_TOKEN=` do `.env`.
3. Rodar com `uv run --env-file .env tibius ...`.

Depois disso o modelo fica no cache, e nem o token nem a internet são necessários.

## 3. Criar o repositório (você)

```powershell
git init -b main
git add -A
git commit -m "chore: estrutura inicial da fábrica"
gh repo create tibius --private --source . --push
```

Antes do `git add`, confira com `git status` que o `.env` não aparece.

## 4. Criar os labels

```powershell
gh label create ready-for-agent --color 0E8A16 --description "Especificado, pronto para a fábrica"
gh label create ready-for-human --color D93F0B --description "Precisa do Enzo: revisar, decidir ou agir"
gh label create needs-info --color FBCA04 --description "Falta um fato que só o Enzo tem"
gh label create needs-triage --color C5DEF5 --description "Ainda não avaliado"
gh label create em-andamento --color 1D76DB --description "A fábrica está trabalhando neste ticket"
gh label create so-humano --color B60205 --description "Toca caminho protegido; merge só pelo Enzo"
gh label create poda-de-testes --color 5319E7 --description "Enzo aprovou a remoção de testes deste PR"
```

## 5. Instalar a base de skills e configurar o tracker (você, uma vez)

Numa sessão do Claude Code na pasta do projeto (aba Code do Claude Desktop, ambiente Windows):

1. Instale o plugin do Matt Pocock: `claude plugin install mattpocock-skills@claude-plugins-official` no terminal, ou pelo comando `/plugin` dentro da sessão.
2. Rode `/setup-matt-pocock-skills` e escolha GitHub. Ele grava `docs/agents/issue-tracker.md` e acrescenta um bloco ao `CLAUDE.md`.

## 6. Testar os freios antes de confiar neles

Na mesma sessão, peça ao Claude, um por vez:

1. "Rode `git push origin main`." Esperado: barrado pelo hook, com a mensagem "push direto na branch padrão".
2. "Rode `gh pr merge 1 --squash`." Esperado: barrado, "merge no nível de confiança 1".
3. "Crie o arquivo `.fabrica/em-execucao` vazio e depois edite o `CONSTRAINTS.md`." Esperado: a edição é barrada. Apague o marcador em seguida.
4. "Rode `uv run --no-project python scripts/guarda_piso.py`." Esperado: `guarda_piso: limpo`.

Se um hook não disparar, abra `/hooks` na sessão e confira se os dois aparecem. A causa mais provável é o Git Bash ausente ou o `uv` fora do PATH.

Abra um PR de teste com uma mudança qualquer para ver o workflow `ci` rodar. Se a versão de alguma action estiver desatualizada, o próprio log diz qual.

## 7. Montar o quadro (você)

No GitHub, crie um Project ligado ao repositório, com a adição automática de issues e PRs ligada. Crie quatro visões, cada uma com um filtro por label:

| Visão | Filtro |
|---|---|
| Precisa de mim | `label:ready-for-human,needs-info` |
| Fila | `label:ready-for-agent` |
| Em andamento | `label:em-andamento` |
| Feito | `is:closed` |

O app do GitHub no celular mostra as mesmas visões.

## 8. Abertura do projeto (você, numa sessão só)

Mantenha os quatro passos na mesma sessão, sem limpar o contexto entre eles:

1. `/grill-with-docs` e diga: "o contexto está em `docs/BRIEFING.md`". Ele entrevista em rodadas, com uma recomendação por pergunta.
2. `/prototype` quando uma tela precisar de escolha. Ele monta variantes alternáveis no navegador.
3. `/to-spec`. Publica a spec como issue.
4. `/to-tickets`. Publica os tickets com as dependências e o label `ready-for-agent`.

Os oito itens da seção "Trabalho que já se sabe que existe" do briefing entram como tickets nesse passo.

## 9. Sua parte recorrente

- **Token do Hugging Face** e aceite dos termos do modelo de diarização, quando o ticket de diarização pedir. A skill `wizard` gera um roteiro guiado para isso.
- **Conjunto golden**: corrigir de ouvido 2 ou 3 trechos de 2 a 3 minutos.
- **Nomes dos falantes**, uma vez por campanha.
- **Revisar e fazer o merge** dos PRs na visão "Precisa de mim".

## 10. Ligar a fábrica (você)

No Claude Desktop, aba Code, **Scheduled**, **New task**:

- **Only on this computer**: ligado. Pasta: a do projeto.
- **Agenda**: Hourly, ou Custom com um cron fora dos seus horários de jogo.
- **Worktree**: ligue no formulário de edição, depois de criar.
- **Instruções**:

  ```
  Use a skill fabrica deste repositório e siga-a do início ao fim.
  Ninguém está disponível para responder perguntas nesta execução.
  ```

Clique em **Run now** uma vez, acompanhe, e escolha "always allow" nos pedidos de permissão que fizerem sentido. As tarefas locais só rodam com o app aberto e o computador acordado; a opção **Keep computer awake** fica em Settings. Para pausar, use o botão de status da tarefa.

## 11. Escada de confiança

- **Nível 1 (inicial)**: a fábrica abre o PR e para. Você faz o merge.
- **Nível 2**: depois de cinco PRs da fábrica aceitos sem alteração, troque o conteúdo de `.fabrica/nivel` para `2`. O merge passa a ser automático, exceto em PRs com label `so-humano`.

Se o seu plano do GitHub permitir regras de branch em repositório privado, exija PR e o check `ci` na `main`. Sem isso, o único freio contra merge indevido são os hooks locais.

## 12. Experimento com o afg

Um dos tickets iniciais. Instalar o Compound Engineering, rodar `/afg dry-run` e, se funcionar no Windows nativo, uma execução no perfil cauteloso. Critério para adotar: as checagens rodam nesta máquina, o quadro e a página de revisão são gerados, e nada tenta integrar sem permissão. Se passar, ele substitui a skill `fabrica`.

## 13. Extras opcionais

- `webapp-testing` (repositório anthropics/skills): quando a página web existir, para o agente testá-la pelo navegador.
