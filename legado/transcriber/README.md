# transcriber

Pipeline local de transcricao para videos e audios de RPG usando `ffmpeg` + `whisperx`, com suporte a:

- recorte por trecho (`--start` / `--end`)
- presets de qualidade/velocidade
- diarizacao de speakers
- correcao automatica de nomes e termos da campanha
- `initial_prompt` montado a partir dos dicionarios

O resultado final e salvo em `transcricoes/*.txt`.

## Como o projeto funciona

O fluxo principal esta em [transcriber.py](/c:/Users/Administrador/Projetos/transcriber/transcriber.py):

1. extrai o audio do video com `ffmpeg`
2. transcreve com `whisperx`
3. alinha timestamps de palavras
4. opcionalmente roda diarizacao por speaker com `pyannote`
5. aplica correcoes dos dicionarios
6. salva a transcricao em `transcricoes/<nome>.txt`

Se a diarizacao estiver ativa, a saida fica assim:

```txt
[00:01:12 -> 00:01:28]  SPEAKER_00: texto...
```

Sem diarizacao, a saida fica assim:

```txt
[00:01:12] texto...
```

## Estrutura

```txt
transcriber/
|- transcriber.py         # script principal
|- tr.ps1                 # atalho para rodar com a venv local
|- .env                   # HF_TOKEN para diarizacao
|- dicionarios/           # termos e nomes usados na correcao/prompt
\- transcricoes/          # arquivos .txt gerados
```

## Requisitos

- Windows + PowerShell
- `ffmpeg` disponivel no `PATH`
- ambiente virtual em `.venv`
- Python com dependencias do pipeline

Pacotes principais encontrados na venv atual:

- `whisperx==3.8.5`
- `faster-whisper==1.2.1`
- `pyannote.audio==4.0.4`
- `tokenizers==0.22.2`

Para diarizacao, o projeto espera um `HF_TOKEN` no arquivo `.env`:

```env
HF_TOKEN=seu_token_aqui
```

Se quiser rodar sem diarizacao, use `--no-diarize`.

## Comandos

### Atalho recomendado

O jeito mais pratico de rodar e pelo script [tr.ps1](/c:/Users/Administrador/Projetos/transcriber/tr.ps1), que chama automaticamente `.\.venv\Scripts\python.exe`.

```powershell
.\tr.ps1 .\meu_video.mp4
```

### Ajuda

```powershell
.\tr.ps1 --help
```

Ou direto pelo Python:

```powershell
.\.venv\Scripts\python.exe .\transcriber.py --help
```

### Exemplos mais comuns

Transcrever a sessao inteira usando o preset padrao de qualidade:

```powershell
.\tr.ps1 .\sessao01.mp4 --preset sessao
```

Transcrever um trecho com diarizacao:

```powershell
.\tr.ps1 .\sessao01.mp4 --preset trecho --start 00:10:00 --end 00:40:00
```

Gerar uma preview rapida sem diarizacao:

```powershell
.\tr.ps1 .\sessao01.mp4 --preset preview --start 00:05:00 --end 00:10:00
```

Escolher o modelo manualmente:

```powershell
.\tr.ps1 .\sessao01.mp4 --model medium --start 00:00:00 --end 01:00:00
```

Salvar com outro nome:

```powershell
.\tr.ps1 .\sessao01.mp4 --preset trecho --output Sessao-19-p1
```

Rodar sem diarizacao, mesmo fora do preset `preview`:

```powershell
.\tr.ps1 .\sessao01.mp4 --preset sessao --no-diarize
```

Desativar o `initial_prompt` dos dicionarios:

```powershell
.\tr.ps1 .\sessao01.mp4 --preset trecho --no-prompt
```

Ajustar quantidade esperada de speakers:

```powershell
.\tr.ps1 .\sessao01.mp4 --preset trecho --min-speakers 3 --max-speakers 8
```

## Presets

Os presets ficam definidos em [transcriber.py](/c:/Users/Administrador/Projetos/transcriber/transcriber.py):

- `preview`: modelo `tiny`, sem diarizacao, rapido para teste
- `trecho`: modelo `small`, com diarizacao, bom para cortes de 5 a 40 min
- `sessao`: modelo `large-v3`, com diarizacao, pensado para sessao completa

Se passar `--model`, ele sobrescreve o modelo do preset.

## Dicionarios

Os dicionarios ficam na pasta [dicionarios](/c:/Users/Administrador/Projetos/transcriber/dicionarios).

Arquivos principais:

- [dicionarios/__init__.py](/c:/Users/Administrador/Projetos/transcriber/dicionarios/__init__.py): carrega tudo e combina os modulos
- [dicionarios/dicionario_dnd.py](/c:/Users/Administrador/Projetos/transcriber/dicionarios/dicionario_dnd.py): termos gerais de D&D
- [dicionarios/dicionario_wildemount.py](/c:/Users/Administrador/Projetos/transcriber/dicionarios/dicionario_wildemount.py): termos de Exandria/Wildemount
- [dicionarios/dicionarios_campanha.py](/c:/Users/Administrador/Projetos/transcriber/dicionarios/dicionarios_campanha.py): nomes e correcoes especificos da campanha atual
- [dicionarios/dicionario_exemplo.py](/c:/Users/Administrador/Projetos/transcriber/dicionarios/dicionario_exemplo.py): modelo para criar um dicionario novo

Cada modulo pode ter:

- `DICIONARIO`: substituicoes aplicadas depois da transcricao
- `NOMES`: nomes enviados ao Whisper como `initial_prompt`

Prioridade de carregamento:

1. `dicionario_dnd`
2. `dicionario_wildemount`
3. outros `dicionario_*.py`
4. `dicionarios_campanha` por ultimo, sobrescrevendo conflitos

Se quiser adaptar para outra campanha, o caminho mais simples e copiar `dicionario_exemplo.py` para um novo arquivo dentro de `dicionarios/`.

## Arquivos de saida

Os `.txt` sao salvos em `transcricoes/`.

O nome do arquivo final segue esta regra:

- se usar `--output`, o nome sera o valor informado
- senao, usa o nome base do arquivo de entrada

Exemplo:

```powershell
.\tr.ps1 .\videos\Session-32.mp4 --output Session-32-PumatP1
```

gera:

```txt
transcricoes\Session-32-PumatP1.txt
```

## Observacoes uteis

- Na primeira execucao, o Whisper e o modelo de alinhamento podem baixar arquivos grandes.
- A diarizacao depende do token do Hugging Face.
- O projeto roda em CPU (`device="cpu"` e `compute_type="int8"`).
- Segmentos com confianca muito baixa podem virar `[inaudível]`.
- O script tenta filtrar alucinacoes com repeticao excessiva de palavras ou bigramas.
- Depois da diarizacao, ainda pode ser necessario renomear `SPEAKER_00`, `SPEAKER_01` etc. para os nomes reais.

## Retomada rapida

Se eu voltar nesse projeto depois e quiser rodar sem pensar muito:

```powershell
.\tr.ps1 .\arquivo.mp4 --preset trecho --start 00:00:00 --end 00:30:00 --output teste
```

Se funcionar, o resultado vai para `transcricoes\teste.txt`.
