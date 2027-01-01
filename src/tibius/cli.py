"""Development command: transcribes an excerpt and publishes it to a test vault."""

import argparse
import os
import sys
from collections.abc import Sequence
from pathlib import Path

from tibius.core import CORRECTION, Core
from tibius.engines import Transcriber
from tibius.errors import TibiusError
from tibius.faster_whisper_engine import FasterWhisperTranscriber
from tibius.lexicon import Divergence
from tibius.publisher import Publisher, read_forbidden_vault
from tibius.pyannote_engine import PyannoteDiarizer
from tibius.whisper_cpp_engine import WhisperCppTranscriber

PROJECT = Path(__file__).resolve().parents[2]
CONFIG = PROJECT / ".fabrica" / "config.json"
# The default comes first. It was chosen by measuring: scripts/benchmark_engines.py.
ENGINES = ("whisper.cpp", "faster-whisper")


def main(argv: list[str] | None = None, config: Path = CONFIG) -> int:
    for stream in (sys.stdout, sys.stderr):
        # the Windows console may not have every character of a file name
        stream.reconfigure(errors="replace")
    options = _parse(argv)
    try:
        core = Core(
            work_dir=options.trabalho,
            publisher=Publisher(options.vault, read_forbidden_vault(config)),
            transcriber=build_transcriber(options.motor, options.modelo),
            diarizer=PyannoteDiarizer(),
        )
        job = core.prepare(
            options.gravacao, options.inicio, options.fim, options.participantes
        )
        print("Transcrevendo o trecho. Isso pode demorar.", flush=True)
        core.run(job)
        report = core.correction_report(job)
        print(
            f"Termos corrigidos: {len(report.replacements)}. "
            f"Em dúvida: {len(report.doubts)}. "
            f"Relatório em {job.folder / f'{CORRECTION}.json'}"
        )
        print(f"Nota publicada em {core.publish(job)}")
        _print_divergences(core.read_lexicon().divergences)
    except TibiusError as error:
        print(error, file=sys.stderr)
        return 1
    except OSError as error:
        print(f"Falha ao ler ou gravar um arquivo: {error}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print(
            "Interrompido. Rode o mesmo comando para continuar de onde parou.",
            file=sys.stderr,
        )
        return 130
    return 0


def _print_divergences(divergences: Sequence[Divergence]) -> None:
    if not divergences:
        return
    print(
        f"Divergências de grafia entre as fontes: {len(divergences)}. "
        "Para decidir, veja docs/lexico-conflitos.md."
    )
    for divergence in divergences:
        writings = " e ".join(
            f'"{writing.text}" ({", ".join(writing.sources)})'
            for writing in divergence.writings
        )
        for_now = (
            f'Vale "{divergence.in_use}".'
            if divergence.in_use
            else "Cada nome fica como foi dito."
        )
        print(f"  {writings}. {for_now}")


def build_transcriber(engine: str, model: str | None = None) -> Transcriber:
    """The engine by its name in ENGINES, with its own default model if none is given."""
    chosen = {"model": model} if model else {}
    if engine == "faster-whisper":
        return FasterWhisperTranscriber(**chosen)
    if engine != "whisper.cpp":
        raise TibiusError(
            f'Motor de transcrição desconhecido: "{engine}". Use um destes: '
            f"{', '.join(ENGINES)}."
        )
    folder = os.environ.get("TIBIUS_WHISPER_CPP")
    return WhisperCppTranscriber(
        Path(folder) if folder else PROJECT / "trabalho" / "ferramentas/whisper.cpp",
        **chosen,
    )


def _parse(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="tibius",
        description="Transcreve um trecho e publica a nota na cópia de teste do vault.",
    )
    parser.add_argument("gravacao", type=Path, help="arquivo de áudio ou vídeo")
    parser.add_argument("--inicio", required=True, help="HH:MM:SS ou MM:SS")
    parser.add_argument("--fim", required=True, help="HH:MM:SS ou MM:SS")
    parser.add_argument(
        "--motor",
        choices=ENGINES,
        default=ENGINES[0],
        help="motor de transcrição (padrão: %(default)s)",
    )
    parser.add_argument(
        "--modelo", help="modelo do Whisper (padrão: large-v3, no formato do motor)"
    )
    parser.add_argument(
        "--vault",
        type=Path,
        default=PROJECT / "tests" / "fixtures" / "vault",
        help="cópia de teste do vault",
    )
    parser.add_argument(
        "--trabalho",
        type=Path,
        default=PROJECT / "trabalho" / "transcricoes",
        help="pasta dos checkpoints",
    )
    parser.add_argument(
        "--participantes",
        type=int,
        help="quantas pessoas estavam na sessão, para orientar a separação das vozes",
    )
    return parser.parse_args(argv)
