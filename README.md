# tibius

Transcreve sessões de RPG de mesa em português do Brasil, diz qual voz fez cada fala e escreve certo os nomes do mundo de jogo. O resultado é uma nota no vault do Obsidian.

Foi feito para uma campanha em Exandria, com sessões de várias horas e muitos termos que um transcritor comum erra: "Belkin" vira "Belkian", "Laxus Zentaryn" vira "Laxus Zentarin".

> [!NOTE]
> Projeto pessoal em desenvolvimento, feito para uma máquina só. O repositório é público para mostrar o progresso, não como produto pronto.

## Em que pé está

Já funciona:

- transcrever um trecho de uma gravação de áudio ou vídeo, com a GPU AMD via Vulkan ou só com a CPU;
- separar as vozes e mostrar em cada fala de qual voz ela é;
- corrigir os termos por um léxico, com um relatório de cada troca e das dúvidas;
- marcar a fala que se ouve mas não pôde ser transcrita, em vez de omiti-la;
- preparar as transcrições por uma página local e acompanhar a fila, que pausa e continua de onde parou.

Ainda falta ler e revisar o texto na página, dar nome às vozes e lembrá-las entre sessões, e publicar no vault real. Por enquanto a página guarda o resultado em `trabalho/transcricoes/`, e só o comando `tibius` monta a nota, numa cópia de teste do vault.

O plano completo está na [spec](https://github.com/enzo-z/tibius/issues/3), e o andamento, nas [issues](https://github.com/enzo-z/tibius/issues).

## Como funciona

```mermaid
flowchart LR
    A[Gravação] --> B[Extração do áudio]
    B --> C[Transcrição<br>whisper.cpp]
    B --> D[Separação das vozes<br>pyannote]
    C --> E[Correção<br>pelo léxico]
    D --> E
    E --> F[Nota no vault]
```

Cada etapa grava o que fez. Se algo falha no meio de uma sessão longa, a próxima execução aproveita o que já está pronto.

## Privacidade

O áudio e as assinaturas de voz nunca saem da máquina. O texto só poderá ir para o Claude, para sugerir qual personagem o Mestre interpretava, e isso poderá ser desligado. Nenhuma gravação ou transcrição real está neste repositório. O raciocínio está nos ADRs [0001](docs/adr/0001-texto-ao-claude-audio-local.md) e [0002](docs/adr/0002-golden-fora-do-git.md).

## Rodar

Desenvolvido e testado só no Windows 11, com uma AMD RX 7600. Precisa de [uv](https://docs.astral.sh/uv/) e de uma conta no Hugging Face.

1. Instale as dependências, com a separação das vozes:

   ```powershell
   uv sync --extra diarizacao
   ```

2. Aceite os termos do [modelo que separa as vozes](https://huggingface.co/pyannote/speaker-diarization-community-1), copie `.env.example` para `.env` e preencha `HF_TOKEN`.

3. Para usar a GPU, monte o motor uma vez, no Git Bash. O script pede o Visual Studio Build Tools 2022 e baixa cerca de 3,5 GB:

   ```bash
   scripts/build_whisper_cpp.sh
   ```

4. Abra a página, que aparece no navegador e só atende esta máquina. Para fechar, aperte `Ctrl+C` no terminal:

   ```powershell
   uv run --env-file .env tibius-pagina
   ```

   Ou transcreva um trecho direto pelo terminal:

   ```powershell
   uv run --env-file .env tibius gravacao.mp4 --inicio 00:10:00 --fim 00:12:00
   ```

Sem o passo 3, acrescente `--motor faster-whisper` a qualquer um dos dois para rodar só na CPU, bem mais devagar.

Para só conhecer as telas, com dados inventados e sem transcrever nada, basta o uv:

```powershell
uv run python tests/demo_page.py --cenario cheia --abrir
```

## Como é desenvolvido

Boa parte do código é escrita por agentes do Claude Code. A skill [`fabrica`](.claude/skills/fabrica/SKILL.md) pega um ticket, constrói com testes, revisa e abre um PR, e o merge é meu. A régua de qualidade está em [CONSTRAINTS.md](CONSTRAINTS.md), e o vocabulário do projeto, em [GLOSSARY.md](GLOSSARY.md).

Issues e PRs são só meus por enquanto.

## Licença

[MIT](LICENSE), exceto o material de terceiros listado em [THIRD_PARTY.md](THIRD_PARTY.md), que segue os termos de cada autor.

Projeto de fã, sem vínculo com a Critical Role ou a Wizards of the Coast. Exandria e Dungeons & Dragons pertencem aos seus donos.
