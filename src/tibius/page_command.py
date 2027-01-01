"""The command that opens the page where transcriptions are prepared and followed."""

import argparse
import signal
import sys
import threading
import webbrowser
from contextlib import closing
from pathlib import Path

from tibius.cli import CONFIG, ENGINES, PROJECT, build_transcriber
from tibius.core import Core
from tibius.errors import TibiusError
from tibius.job_queue import Queue
from tibius.page import Page
from tibius.participants import Participants
from tibius.publisher import Publisher, read_forbidden_vault
from tibius.pyannote_engine import PyannoteDiarizer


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
        participants = Participants(core.work_dir)
        with (
            closing(Queue(core)) as queue,
            closing(Page(core, queue, participants, port=options.porta)) as page,
        ):
            serve(page, browser=not options.sem_navegador)
    except TibiusError as error:
        print(error, file=sys.stderr)
        return 1
    return 0


def serve(page: Page, browser: bool) -> None:
    """Keep the page open until the console is interrupted."""
    interrupted = threading.Event()
    for name in (signal.SIGINT, signal.SIGBREAK):
        signal.signal(name, lambda *_: interrupted.set())
    print(f"Página aberta em {page.url}", flush=True)
    print("Para fechar a ferramenta, aperte Ctrl+C aqui.", flush=True)
    if browser:
        webbrowser.open(page.url)
    while not interrupted.wait(0.5):  # a wait without end would not see the signal
        pass
    print("Fechando. A fila continua de onde parou quando você abrir de novo.")


def _parse(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="tibius-pagina",
        description="Abre a página para preparar e acompanhar transcrições.",
    )
    parser.add_argument(
        "--porta", type=int, default=0, help="porta da página (padrão: uma livre)"
    )
    parser.add_argument(
        "--sem-navegador", action="store_true", help="só mostra o endereço da página"
    )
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
        help="pasta da fila, dos participantes e dos checkpoints",
    )
    return parser.parse_args(argv)
