# Briefing do projeto tibius

Ponto de partida para a entrevista de design (`/grill-with-docs`). Reúne o que já foi dito e levantado até 2026-12-30, para que nada precise ser explicado de novo. O que está aqui é contexto; a spec oficial sai do `/to-spec`.

## Objetivo

Transcrever dezenas de sessões de RPG de mesa, cada uma com horas de duração, com várias pessoas falando em português do Brasil e muitos termos do mundo de Exandria. O resultado tem de sair com os termos corretos, com cada fala atribuída a quem falou, e organizado dentro do vault do Obsidian da campanha.

## Quem usa

Só o Enzo, nesta máquina. No máximo um amigo jogador que também é desenvolvedor, mais tarde. Não há instalador nem empacotamento no escopo.

## O que "pronto" significa para o usuário

- Transcrever uma sessão inteira com uma ação simples.
- Transcrever só um trecho, por minutagem de início e fim.
- Termos de Exandria (personagens, lugares, facções, itens, conceitos) saem escritos corretamente.
- É fácil dizer quem é cada voz ("Falante 1: eu", "Falante 2: Klaus/Atlas"), de preferência numa interface mínima, e essa associação é lembrada nas sessões seguintes.
- A transcrição final vai para o lugar certo do vault.
- Quando houver escolha de layout ou de tela, o Enzo quer ver opções antes de decidir.

## Decisões já tomadas

- Tudo roda localmente. Áudio e transcrições não saem da máquina.
- Windows 11 nativo. O WSL fica fora, porque a GPU só é aproveitada via Vulkan no Windows.
- Nada inicia com o Windows nem fica residente. O Enzo joga neste PC.
- Python 3.12 com `uv`.
- Arquivos longos são o caso principal: cada etapa grava checkpoint e pode ser retomada.

## Hipóteses técnicas a confirmar por medição

Vêm de pesquisa, não de teste nesta máquina. Os tempos são estimativas até o ticket de benchmark.

- Motor de transcrição: whisper.cpp com Vulkan na GPU, com faster-whisper em CPU (int8) como alternativa.
- Modelo: large-v3 para sessões; large-v3-turbo só para áudio curto, por repetir mais em áudio longo.
- Diarização: pyannote, pipeline community-1, em CPU. Exige token do Hugging Face e aceite dos termos do modelo.
- Detecção de fala sempre ligada e sem condicionar no texto anterior em arquivos longos, para evitar repetição.
- Transcrição na GPU e diarização na CPU podem rodar ao mesmo tempo.

## Máquina

- CPU AMD Ryzen 7 5800XT (8 núcleos, 16 threads), 32 GB de RAM.
- GPU AMD Radeon RX 7600, 8 GB. Sem CUDA.

## O que já existe

O projeto novo se chama tibius. Ele herda o nome do protótipo mais antigo, que aqui é sempre chamado de `tibius-main` para não confundir. Dois códigos anteriores, ambos WhisperX em CPU, copiados para `legado\`:

| | `Projetos\transcriber` (junho/2026) | `Projetos\tibius-main` (maio/2026) |
|---|---|---|
| Recorte por minutagem | sim (`--start`, `--end`) | não |
| Dicionário da campanha | sim | não |
| Dicionário D&D | 27 KB | 32 KB |
| Dicionário Wildemount | 10 KB | 16 KB |

Achados da leitura desses códigos:

- Os dicionários divergiram. O mais antigo tem os de D&D e Wildemount maiores. Precisam ser unidos antes de servir de base.
- No `tibius-main`, todos os nomes dos dicionários vão juntos como prompt inicial do Whisper. O prompt tem um teto de cerca de 224 tokens, então quase tudo deve estar sendo descartado. Hipótese a verificar: é por isso que nomes saem errados mesmo com dicionário grande.
- No `tibius-main`, a correção troca texto sem respeitar fronteira de palavra, então uma entrada curta pode alterar o meio de outra palavra. Não foi conferido se o `transcriber.py` herdou isso.
- Há transcrições antigas em `legado\transcriber\transcricoes\` (por exemplo `Session-37_p1.txt`). Servem de rascunho para o conjunto golden.

## O vault

Caminho real: `C:\Users\Administrador\Desktop\DndExandria`. Estrutura na raiz: `Assets`, `Characters`, `Languages`, `Lore`, `Maps`, `Sessions`, `Temp`.

As sessões são agrupadas por arco, com a faixa de sessões no nome da pasta:

- `Sessions/Past-Sessions/1 Trostenwald_1-6`, `2 Alfield_7-14`, `3 Zadash_15-34`
- `Sessions/4 Berleben_35-40`
- `Sessions/5 Festival da Colheita`

Personagens em `Characters/`: Atlas, Belkian, Kairo Darktide, Magnus Obendorff, Odo Zentarin.

## Fontes do léxico, em ordem de prioridade

1. O vault (o que é específico desta campanha).
2. A wiki de Exandria na internet.
3. Os livros de Exandria que o Enzo possui.
4. Os dicionários dos dois códigos anteriores.

## Ideias de desenho já discutidas (a validar na entrevista)

- Léxico como dados (forma canônica, variantes ouvidas, categoria, fonte), não como código.
- Léxico usado em três pontos: prompt inicial com os nomes do arco da sessão; correção determinística por lista fechada; passada de LLM só para casos ambíguos, com relatório de cada troca.
- Assinatura de voz salva por campanha, para sugerir o nome do falante nas sessões seguintes.
- Interface como página web local, aberta por atalho: fila, recorte, nomeação de falantes com trechos de áudio, revisão das correções.
- Nota de sessão com frontmatter e wikilinks automáticos para `Characters` e `Lore`. A ferramenta só cria arquivos novos no vault.

## Perguntas em aberto para a entrevista

- Onde ficam os áudios das sessões e em que formatos?
- Onde ficam os livros (a pasta "Biblioteca do calibre" existe no perfil) e em que formato?
- Quantos falantes por sessão, e quem são, com o personagem de cada um?
- Como deve ser a nota final no vault: uma nota por sessão, por parte, ou transcrição bruta separada de um resumo?
- Quais trechos entram no conjunto golden?
- A passada de LLM para casos ambíguos pode usar o Claude, dado que o texto transcrito sairia da máquina, ou tem de ser local?
- Qual é a ação simples preferida: comando, soltar numa pasta, ou botão na página?

## Trabalho que já se sabe que existe

Tickets que não dependem da entrevista:

1. **Validar o ambiente da fábrica**: hooks disparam no Windows, CI roda, labels existem.
2. **Fatia de ponta a ponta**: um trecho de 2 minutos vai da ingestão até uma nota na cópia de teste do vault, com cada etapa na versão mais simples possível.
3. **Benchmark real**: Vulkan contra CPU nesta máquina, validado pelo `benchmark-checklist`. Decide o motor e preenche a catraca de tempo.
4. **Unir os dicionários** das duas linhagens num léxico em dados.
5. **Conjunto golden**: rascunhos gerados pela ferramenta, corrigidos de ouvido pelo Enzo (precisa dele).
6. **Skills de domínio**, criadas quando os comandos que elas chamam existirem: medir a qualidade no golden, atualizar o léxico a partir do vault, transcrever uma sessão.
7. **Poda de testes**, de tempos em tempos: um ticket só para a skill `prune-tests`, revisado e liberado pelo Enzo com o label `poda-de-testes`.
8. **Experimento com o `afg`** (Compound Engineering) em modo de ensaio e perfil cauteloso, para decidir se ele substitui a skill `fabrica`.
