"""
Transcritor de Sessoes de RPG
==============================
Transcricao com identificacao de falantes usando WhisperX.
Compativel com CPU (AMD, Intel) e GPU NVIDIA.

Uso:
    python transcrever.py audio.mp3
    python transcrever.py sessao1.mp3 sessao2.mp3
    python transcrever.py                          # modo interativo
"""

import os
import re
import sys
import time
import warnings
from pathlib import Path
from datetime import timedelta

warnings.filterwarnings("ignore")

# Carrega variaveis de ambiente do .env (sempre relativo a pasta do script)
_env_path = Path(__file__).parent / ".env"
try:
    from dotenv import load_dotenv
    load_dotenv(dotenv_path=_env_path)
except ImportError:
    pass

# ──────────────────────────────────────────────────────────────
# Carrega dicionarios da pasta dicionarios/ (opcionais)
# ──────────────────────────────────────────────────────────────

try:
    from dicionarios import DICIONARIO_TOTAL, NOMES_TOTAL, status as _dic_status
    _dicionarios_carregados = True
except ImportError:
    DICIONARIO_TOTAL, NOMES_TOTAL = {}, []
    _dicionarios_carregados = False
    _dic_status = lambda: "  pasta dicionarios/ nao encontrada"  

# ──────────────────────────────────────────────────────────────
# CONFIGURACOES
# Edite aqui ou use um arquivo .env com as variaveis.
# ──────────────────────────────────────────────────────────────

HF_TOKEN: str = os.getenv("HF_TOKEN", "")
MODELO: str = os.getenv("MODELO", "large-v3")
IDIOMA: str | None = os.getenv("IDIOMA", "pt") or None
THREADS: int = int(os.getenv("THREADS", "4"))
PASTA_SAIDA: str = os.getenv("PASTA_SAIDA", "transcricoes")
MIN_FALANTES: int = int(os.getenv("MIN_FALANTES", "5"))
MAX_FALANTES: int = int(os.getenv("MAX_FALANTES", "10"))

# ──────────────────────────────────────────────────────────────
# DICIONARIO PESSOAL DA CAMPANHA
# ──────────────────────────────────────────────────────────────

DICIONARIO: dict[str, str] = {
    # "Belkin":    "Belkian",
}

NOMES_CAMPANHA: list[str] = [
    # "Exandria", "Belkian",
]

# Mescla: dicionarios/ < pessoal (pessoal tem prioridade maxima)
DICIONARIO = {**DICIONARIO_TOTAL, **DICIONARIO}
NOMES_CAMPANHA = NOMES_TOTAL + NOMES_CAMPANHA

# ──────────────────────────────────────────────────────────────
# FUNCOES AUXILIARES
# ──────────────────────────────────────────────────────────────

def formatar_tempo(segundos: float) -> str:
    t = int(segundos)
    return f"{t // 3600:02d}:{(t % 3600) // 60:02d}:{t % 60:02d}"


def aplicar_dicionario(texto: str) -> str:
    for errado, certo in DICIONARIO.items():
        texto = re.sub(re.escape(errado), certo, texto, flags=re.IGNORECASE)
    return texto


def agrupar_por_falante(segmentos: list) -> list[dict]:
    """Agrupa falas consecutivas do mesmo falante em um bloco."""
    blocos = []
    for seg in segmentos:
        falante = seg.get("speaker", "DESCONHECIDO")
        texto = aplicar_dicionario(seg["text"].strip())
        if not texto:
            continue
        if blocos and blocos[-1]["falante"] == falante:
            blocos[-1]["texto"] += " " + texto
            blocos[-1]["fim"] = seg["end"]
        else:
            blocos.append({
                "falante": falante,
                "inicio": seg["start"],
                "fim": seg["end"],
                "texto": texto,
            })
    return blocos


def checar_token() -> None:
    if not HF_TOKEN:
        print("=" * 60)
        print("ERRO: Token do HuggingFace nao configurado.")
        print("")
        print("Opcao 1 (recomendado): copie .env.example para .env")
        print("  e preencha: HF_TOKEN=hf_seu_token_aqui")
        print("")
        print("Opcao 2: variavel de ambiente")
        print("  Windows: set HF_TOKEN=hf_seu_token")
        print("")
        print("Crie o token em: https://huggingface.co/settings/tokens")
        print("Aceite os termos em:")
        print("  https://huggingface.co/pyannote/speaker-diarization-3.1")
        print("  https://huggingface.co/pyannote/segmentation-3.0")
        print("=" * 60)
        sys.exit(1)


def imprimir_status() -> None:
    print(f"  Modelo:    {MODELO}")
    print(f"  Idioma:    {IDIOMA or 'deteccao automatica'}")
    print(f"  Threads:   {THREADS}")
    print(f"  Falantes:  {MIN_FALANTES}-{MAX_FALANTES}")
    print("  Dicionarios carregados:")
    print(_dic_status())


# ──────────────────────────────────────────────────────────────
# PIPELINE PRINCIPAL
# ──────────────────────────────────────────────────────────────

def transcrever(caminho_audio: Path) -> None:
    import whisperx

    saida = Path(PASTA_SAIDA)
    saida.mkdir(exist_ok=True)
    arquivo_saida = saida / f"{caminho_audio.stem}.txt"
    tamanho_mb = caminho_audio.stat().st_size / (1024 ** 2)

    print(f"\n{'='*60}")
    print(f"Arquivo: {caminho_audio.name}  ({tamanho_mb:.0f} MB)")
    print(f"{'='*60}")

    inicio_total = time.time()

    # 1. Transcricao
    print("\n[1/3] Transcrevendo...")
    print(f"   Carregando modelo '{MODELO}'...")
    print(f"   (Na primeira vez faz download de ~3GB, aguarde)")
    prompt = ", ".join(dict.fromkeys(NOMES_CAMPANHA)) if NOMES_CAMPANHA else None
    modelo = whisperx.load_model(
        MODELO,
        device="cpu",
        compute_type="int8",
        language=IDIOMA,
        threads=THREADS,
        asr_options={
            "beam_size": 3,
            "initial_prompt": prompt,
        },
    )
    print("   Modelo carregado! Lendo audio...")
    audio = whisperx.load_audio(str(caminho_audio))
    duracao = len(audio) / 16000
    print(f"   Audio lido. Duracao: {formatar_tempo(duracao)}")
    print("   Transcrevendo... (aguarde)")
    resultado = modelo.transcribe(
        audio,
        language=IDIOMA,
        batch_size=8,
    )
    print(f"   Transcricao concluida! ({len(resultado['segments'])} segmentos)")
    del modelo

    # 2. Alinhamento
    print("\n[2/3] Alinhando timestamps...")
    print("   Carregando modelo de alinhamento...")
    modelo_align, metadata = whisperx.load_align_model(
        language_code=IDIOMA or resultado.get("language", "pt"),
        device="cpu",
    )
    print("   Alinhando segmentos...")
    resultado = whisperx.align(
        resultado["segments"],
        modelo_align,
        metadata,
        audio,
        device="cpu",
        return_char_alignments=False,
    )
    print("   Alinhamento concluido!")
    del modelo_align

    # 3. Diarizacao
    print(f"\n[3/3] Identificando falantes ({MIN_FALANTES}-{MAX_FALANTES})...")
    print("   Carregando modelo de diarizacao...")
    from whisperx.diarize import DiarizationPipeline
    diarize = DiarizationPipeline(token=HF_TOKEN, device="cpu")
    print("   Analisando vozes... (aguarde)")
    segmentos_diar = diarize(audio, min_speakers=MIN_FALANTES, max_speakers=MAX_FALANTES)
    print("   Atribuindo falas aos falantes...")
    resultado = whisperx.assign_word_speakers(segmentos_diar, resultado)

    # Salvar
    blocos = agrupar_por_falante(resultado["segments"])
    falantes = sorted({b["falante"] for b in blocos})
    tempo_total = time.time() - inicio_total

    with open(arquivo_saida, "w", encoding="utf-8") as f:
        f.write(f"Transcricao: {caminho_audio.name}\n")
        f.write(f"Gerado em:   {time.strftime('%d/%m/%Y %H:%M')}\n")
        f.write(f"Duracao:     {formatar_tempo(duracao)}\n")
        f.write(f"Falantes:    {len(falantes)} detectados ({', '.join(falantes)})\n")
        f.write(f"Tempo:       {formatar_tempo(tempo_total)} ({duracao / tempo_total:.1f}x tempo real)\n")
        f.write("\n")
        f.write("DICA: Use Ctrl+H para renomear SPEAKER_00, SPEAKER_01... pelos nomes dos jogadores.\n")
        f.write("=" * 60 + "\n\n")
        for bloco in blocos:
            ts = f"[{formatar_tempo(bloco['inicio'])} -> {formatar_tempo(bloco['fim'])}]"
            f.write(f"{ts}  {bloco['falante']}: {bloco['texto']}\n")

    print(f"\nSalvo em: {arquivo_saida}")
    print(f"Falantes: {len(falantes)} ({', '.join(falantes)})")
    print(f"Tempo:    {formatar_tempo(tempo_total)} ({duracao / tempo_total:.1f}x tempo real)")


# ──────────────────────────────────────────────────────────────
# ENTRADA
# ──────────────────────────────────────────────────────────────

EXTENSOES_SUPORTADAS = {".mp3", ".wav", ".m4a", ".ogg", ".flac", ".mp4", ".mkv"}


def main() -> None:
    checar_token()

    print("=" * 60)
    print("  Transcritor de Sessoes de RPG")
    print("=" * 60)
    imprimir_status()

    if len(sys.argv) > 1:
        caminhos_raw = sys.argv[1:]
    else:
        print("\nDica: arraste MP3s direto para este script!\n")
        entrada = input("Cole o caminho dos MP3 (separe com ; para varios):\n> ").strip()
        caminhos_raw = [p.strip().strip('"') for p in entrada.split(";") if p.strip()]

    arquivos: list[Path] = []
    for raw in caminhos_raw:
        p = Path(raw)
        if not p.exists():
            print(f"Nao encontrado: {p}")
        elif p.suffix.lower() not in EXTENSOES_SUPORTADAS:
            print(f"Formato nao suportado: {p.suffix}  ({p.name})")
        else:
            arquivos.append(p)

    if not arquivos:
        print("\nNenhum arquivo valido. Encerrando.")
        input("\nPressione Enter para sair...")
        sys.exit(1)

    print(f"\n{len(arquivos)} arquivo(s) na fila.\n")
    for i, arquivo in enumerate(arquivos, 1):
        print(f"--- Arquivo {i}/{len(arquivos)} ---")
        transcrever(arquivo)

    print(f"\nTudo pronto! Transcricoes salvas em '{PASTA_SAIDA}/'")
    input("\nPressione Enter para sair...")


if __name__ == "__main__":
    main()
