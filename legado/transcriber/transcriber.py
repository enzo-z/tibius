#!/usr/bin/env python3
"""
Transcriber - pipeline local de transcrição + diarização para vídeos de RPG
Usage: python transcriber.py <video> [--start HH:MM:SS] [--end HH:MM:SS] [--model MODEL] [--output NOME]
"""

import argparse
import os
import re
import subprocess
import sys
import tempfile
import warnings
from pathlib import Path

# Suprime warnings verbosos do torchcodec/pyannote que nao afetam o funcionamento
warnings.filterwarnings("ignore", module=r"pyannote\.audio\.core\.io")
warnings.filterwarnings("ignore", message=r"std\(\): degrees of freedom")

import dicionarios

CORRECTIONS: dict[str, str] = dicionarios.DICIONARIO_TOTAL

# Prioridade de fontes: campanha > wildemount > dnd > demais
_FONTE_PRIORIDADE = ["dicionarios_campanha", "dicionario_wildemount", "dicionario_dnd"]

TOKEN_BUDGET = 180


def _count_tokens(text: str) -> int:
    """Conta tokens via tokenizer do faster-whisper; fallback: palavras × 1.3."""
    try:
        # O tokenizer do Whisper é um BPE multilingual cacheado pelo HF após o
        # primeiro download. Procura qualquer tokenizer.json de whisper no cache.
        import os
        from pathlib import Path as _Path
        import tokenizers as _tok_lib

        hf_home = _Path(os.environ.get("HF_HOME", _Path.home() / ".cache" / "huggingface"))
        candidates = sorted(hf_home.glob("**/tokenizer.json"))
        vocab_path = next((p for p in candidates if "whisper" in str(p).lower()), None)
        if vocab_path is None:
            raise FileNotFoundError
        tok = _tok_lib.Tokenizer.from_file(str(vocab_path))
        return len(tok.encode(text).ids)
    except Exception:
        return int(len(text.split()) * 1.3)


def build_initial_prompt(budget: int = TOKEN_BUDGET) -> str | None:
    """
    Monta o initial_prompt por orçamento de tokens, respeitando prioridade de fonte.
    Retorna None se não houver nomes disponíveis.
    """
    fontes = dicionarios.NOMES_POR_FONTE

    # Ordena: fontes prioritárias primeiro, demais na sequência original
    outras = [k for k in fontes if k not in _FONTE_PRIORIDADE]
    ordem = _FONTE_PRIORIDADE + outras

    selecionados: list[str] = []
    contagem_por_fonte: dict[str, int] = {}
    vistos: set[str] = set()

    for fonte in ordem:
        nomes = fontes.get(fonte, [])
        adicionados = 0
        ignorados: list[str] = []
        budget_esgotado = False
        for nome in nomes:
            if nome in vistos:
                continue
            candidato = ", ".join(selecionados + [nome])
            if _count_tokens(candidato) > budget:
                budget_esgotado = True
                ignorados.append(nome)
                # continua iterando para coletar todos os ignorados desta fonte
                continue
            if budget_esgotado:
                # budget já estourou nesta fonte — todos os restantes são ignorados
                ignorados.append(nome)
                continue
            selecionados.append(nome)
            vistos.add(nome)
            adicionados += 1
        if adicionados:
            contagem_por_fonte[fonte] = adicionados
        if ignorados:
            amostra = ignorados[:4]
            reticencias = f" ({len(ignorados) - 4} mais...)" if len(ignorados) > 4 else ""
            print(
                f"[AVISO] {fonte} excede o budget sozinho ({budget} tokens).\n"
                f"        Nomes ignorados: {', '.join(amostra)}{reticencias}\n"
                f"        Considere aumentar TOKEN_BUDGET ou reduzir NOMES em {fonte}.py"
            )

    if not selecionados:
        return None

    prompt = ", ".join(selecionados)
    tokens_usados = _count_tokens(prompt)

    linhas_log = [f"[whisper] initial_prompt: {len(selecionados)} nomes / ~{tokens_usados} tokens (budget={budget})"]
    for fonte in ordem:
        n = contagem_por_fonte.get(fonte, 0)
        if n:
            linhas_log.append(f"          {fonte}: {n} nomes")
    print("\n".join(linhas_log))

    return prompt


def load_hf_token(env_path: str = ".env") -> str | None:
    token = os.environ.get("HF_TOKEN")
    env_file = Path(env_path)
    if env_file.exists():
        for line in env_file.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line.startswith("#") or "=" not in line:
                continue
            key, _, value = line.partition("=")
            if key.strip() == "HF_TOKEN":
                token = value.strip().strip('"').strip("'")
    return token


def parse_seconds(t: str) -> float:
    parts = list(map(float, t.split(":")))
    if len(parts) == 3:
        return parts[0] * 3600 + parts[1] * 60 + parts[2]
    if len(parts) == 2:
        return parts[0] * 60 + parts[1]
    return parts[0]


def extract_audio(video: str, wav: str, start: str | None, end: str | None) -> None:
    cmd = ["ffmpeg", "-y"]
    if start:
        cmd += ["-ss", start]
    cmd += ["-i", video]
    if end:
        if start:
            duration = parse_seconds(end) - parse_seconds(start)
            cmd += ["-t", str(duration)]
        else:
            cmd += ["-to", end]
    cmd += ["-vn", "-acodec", "pcm_s16le", "-ar", "16000", "-ac", "1", wav]
    result = subprocess.run(cmd, capture_output=True)
    if result.returncode != 0:
        print(result.stderr.decode(errors="replace"), file=sys.stderr)
        raise RuntimeError("ffmpeg falhou ao extrair audio")


def transcribe(wav: str, model_size: str, use_prompt: bool = True) -> dict:
    import whisperx

    print(f"[whisper] Carregando modelo {model_size} (CPU / int8)...")
    if use_prompt:
        initial_prompt = build_initial_prompt()
    else:
        initial_prompt = None
        print("[whisper] initial_prompt desativado (--no-prompt)")

    model = whisperx.load_model(
        model_size,
        device="cpu",
        compute_type="int8",
        language="pt",
        threads=4,
        asr_options={"initial_prompt": initial_prompt, "beam_size": 3},
    )
    audio = whisperx.load_audio(wav)
    print("[whisper] Transcrevendo...")
    result = model.transcribe(audio, batch_size=8, language="pt")
    print(f"[whisper] {len(result['segments'])} segmentos transcritos")
    del model  # libera RAM antes do alinhamento

    # Alinhamento de palavras — melhora timestamps antes de atribuir speakers
    # Na primeira execucao baixa ~1.5 GB do modelo de alinhamento para pt
    print("[whisper] Alinhando timestamps de palavras...")
    align_model, metadata = whisperx.load_align_model(language_code="pt", device="cpu")
    result = whisperx.align(
        result["segments"], align_model, metadata, audio,
        device="cpu", return_char_alignments=False,
    )
    del align_model  # libera RAM antes da diarizacao
    return {"segments": result["segments"], "audio": audio}


def diarize(audio, hf_token: str, min_speakers: int, max_speakers: int):
    from whisperx.diarize import DiarizationPipeline

    print(f"[pyannote] Diarizando (min={min_speakers}, max={max_speakers} speakers)...")
    pipeline = DiarizationPipeline(token=hf_token, device="cpu")
    return pipeline(audio, min_speakers=min_speakers, max_speakers=max_speakers)


def apply_corrections(text: str) -> str:
    for wrong, right in CORRECTIONS.items():
        text = re.sub(re.escape(wrong), right, text, flags=re.IGNORECASE)
    return text


def is_hallucination(text: str, word_threshold: float = 0.35, bigram_threshold: float = 0.5) -> bool:
    from collections import Counter

    # Normaliza pontuação para comparação (não altera o texto original)
    words = re.sub(r"[^\w\s]", "", text.lower()).split()
    if len(words) < 4:
        return False

    # Repetição de palavra única
    most_common_count = Counter(words).most_common(1)[0][1]
    if most_common_count / len(words) > word_threshold:
        return True

    # Repetição de bigrama (cobre "Sopro da Maré, Trono Esculpido" em loop)
    if len(words) >= 6:
        bigrams = [(words[i], words[i + 1]) for i in range(len(words) - 1)]
        most_common_bigram_count = Counter(bigrams).most_common(1)[0][1]
        if most_common_bigram_count / len(bigrams) > bigram_threshold:
            return True

    return False


LOW_CONFIDENCE_THRESHOLD = -1.0


def is_low_confidence(seg: dict) -> bool:
    logprob = seg.get("avg_logprob")
    return logprob is not None and logprob < LOW_CONFIDENCE_THRESHOLD


def merge_speaker_segments(segments: list[dict]) -> list[dict]:
    """Agrupa segmentos consecutivos do mesmo speaker em um bloco."""
    blocks: list[dict] = []
    for seg in segments:
        speaker = seg.get("speaker", "UNKNOWN")
        raw = seg["text"].strip()
        if not raw or is_hallucination(raw):
            continue
        if is_low_confidence(seg):
            text = "[inaudível]"
        else:
            text = apply_corrections(raw)
        if blocks and blocks[-1]["speaker"] == speaker:
            blocks[-1]["text"] += " " + text
            blocks[-1]["end"] = seg["end"]
        else:
            blocks.append({"speaker": speaker, "start": seg["start"], "end": seg["end"], "text": text})
    return blocks


def fmt_time(seconds: float) -> str:
    total = int(seconds)
    h, rem = divmod(total, 3600)
    m, s = divmod(rem, 60)
    return f"{h:02d}:{m:02d}:{s:02d}"


PRESETS = {
    # Ideal para testar o pipeline ou dar uma espiada rapida no conteudo.
    # Qualidade baixa, sem diarizacao, resultado em segundos.
    "preview": {"model": "tiny",     "diarize": False},

    # Para cortes curtos a medios (5–40 min). Boa qualidade, diarizacao ativa.
    # CPU: ~2-4 min por minuto de audio.
    "trecho":  {"model": "small",    "diarize": True},

    # Para sessoes completas (1h+). Melhor qualidade disponivel.
    # CPU: ~3-5 min por minuto de audio — deixar rodando em segundo plano.
    "sessao":  {"model": "large-v3", "diarize": True},
}


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Transcricao + diarizacao de videos de RPG",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
presets disponiveis:
  preview  modelo tiny,     sem diarizacao  — rapido, so para testar
  trecho   modelo small,    com diarizacao  — cortes de 5 a 40 min
  sessao   modelo large-v3, com diarizacao  — sessao completa (1h+), lento

exemplos:
  transcriber.py sessao01.mp4 --preset sessao
  transcriber.py sessao01.mp4 --preset trecho --start 00:10:00 --end 00:40:00
  transcriber.py sessao01.mp4 --preset preview --start 00:05:00 --end 00:10:00
  transcriber.py sessao01.mp4 --model medium --start 00:00:00 --end 01:00:00
        """,
    )
    parser.add_argument("video", help="Caminho para o video ou audio de entrada")
    parser.add_argument("--start", metavar="HH:MM:SS", help="Inicio do trecho a processar")
    parser.add_argument("--end", metavar="HH:MM:SS", help="Fim do trecho a processar")
    parser.add_argument(
        "--preset",
        choices=PRESETS.keys(),
        metavar="PRESET",
        help="preview | trecho | sessao  (atalho para model + diarizacao)",
    )
    parser.add_argument(
        "--model",
        metavar="MODEL",
        help="Sobrescreve o modelo do preset: tiny, base, small, medium, large-v3",
    )
    parser.add_argument("--output", metavar="NOME", help="Nome base do arquivo de saida (sem extensao)")
    parser.add_argument("--no-diarize", action="store_true", help="Pular diarizacao (sobrescreve preset)")
    parser.add_argument("--no-prompt", action="store_true", help="Desativar initial_prompt do Whisper")
    parser.add_argument("--min-speakers", type=int, default=3, metavar="N", help="Minimo de speakers esperados (default: 3)")
    parser.add_argument("--max-speakers", type=int, default=10, metavar="N", help="Maximo de speakers esperados (default: 10)")
    args = parser.parse_args()

    # Resolve preset → valores concretos, com override por flags explícitas
    preset = PRESETS.get(args.preset or "sessao")
    model = args.model or preset["model"]
    should_diarize = preset["diarize"] and not args.no_diarize

    print("[dicionarios] Carregados:\n" + dicionarios.status())

    video_path = Path(args.video)
    if not video_path.exists():
        print(f"Erro: arquivo nao encontrado: {video_path}", file=sys.stderr)
        sys.exit(1)

    hf_token = load_hf_token()
    if hf_token:
        os.environ["HF_TOKEN"] = hf_token
        os.environ["HUGGING_FACE_HUB_TOKEN"] = hf_token  # compat com versoes antigas
    if not hf_token and should_diarize:
        print(
            "Erro: HF_TOKEN nao encontrado. Crie um .env com HF_TOKEN=... ou use --no-diarize.",
            file=sys.stderr,
        )
        sys.exit(1)

    output_dir = Path("transcricoes")
    output_dir.mkdir(exist_ok=True)
    output_name = args.output or video_path.stem
    output_path = output_dir / f"{output_name}.txt"

    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
        wav_path = tmp.name

    try:
        print(f"[ffmpeg] Extraindo audio de '{video_path}'...")
        extract_audio(str(video_path), wav_path, args.start, args.end)

        transcribe_result = transcribe(wav_path, model, use_prompt=not args.no_prompt)

        if not should_diarize:
            lines = []
            for s in transcribe_result["segments"]:
                raw = s["text"].strip()
                if not raw or is_hallucination(raw):
                    continue
                text = "[inaudível]" if is_low_confidence(s) else apply_corrections(raw)
                lines.append(f"[{fmt_time(s['start'])}] {text}")
        else:
            import whisperx
            diarize_segments = diarize(
                transcribe_result["audio"], hf_token,
                min_speakers=args.min_speakers,
                max_speakers=args.max_speakers,
            )
            result = whisperx.assign_word_speakers(diarize_segments, transcribe_result)
            blocks = merge_speaker_segments(result["segments"])
            lines = [
                f"[{fmt_time(b['start'])} → {fmt_time(b['end'])}]  {b['speaker']}: {b['text']}"
                for b in blocks
            ]

        output_path.write_text("\n".join(lines), encoding="utf-8")
        print(f"\nTranscricao salva em: {output_path}")
        print("Renomeie SPEAKER_00, SPEAKER_01 ... para os nomes reais dos jogadores.")

    finally:
        Path(wav_path).unlink(missing_ok=True)


if __name__ == "__main__":
    main()
