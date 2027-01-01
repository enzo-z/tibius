"""Opens the page with fake engines and invented data, to look at it in the browser.

    uv run python tests/demo_page.py --cenario cheia --porta 8765

Everything is in a temporary folder, which is erased when it ends with Ctrl+C.
"""

import argparse
import shutil
import tempfile
import time
import wave
from contextlib import closing
from pathlib import Path

from support import ToneDiarizer, ToneTranscriber

from tibius.choosing import ask_windows
from tibius.core import Core
from tibius.errors import TibiusError
from tibius.job_queue import DONE, FAILED, Queue
from tibius.page import Page
from tibius.page_command import serve
from tibius.participants import Participants
from tibius.publisher import Publisher
from tibius.session import Session

PEOPLE = ("Aurora", "Benício", "Cecília", "Davi", "Maximiliano Albuquerque de Andrade")
LONG = (
    "Campanha de Exandria - gravação completa da mesa com som ambiente e comentários "
    "finais - Session-41_p1_versao_definitiva_sem_cortes_e_com_nome_muito_comprido.wav"
)


class SlowTranscriber(ToneTranscriber):
    """Takes a while, and fails or ends at once as the name of the recording says."""

    def __init__(self, seconds: float):
        super().__init__()
        self.seconds = seconds

    def transcribe(self, audio: Path):
        folder = audio.parent.name
        if "falha" in folder:
            raise TibiusError(
                "A placa de vídeo não tem memória livre para o modelo. Feche o jogo ou "
                "outros programas que usem a placa e tente de novo. Detalhe: "
                "C:\\ferramentas\\whisper.cpp\\whisper-cli.exe <b>código 3221225477</b>"
            )
        if "pronta" not in folder:
            time.sleep(self.seconds)
        return super().transcribe(audio)


def record(path: Path, minutes: int = 1) -> Path:
    with wave.open(str(path), "wb") as wav:
        wav.setparams((1, 2, 8000, 0, "NONE", ""))
        tone = b"".join(
            (9000 * (-1) ** n).to_bytes(2, "little", signed=True) for n in range(8000)
        )
        for _ in range(minutes * 30):
            wav.writeframes(tone + bytes(16000))
    return path


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--cenario",
        choices=("primeiro-uso", "vazia", "cheia"),
        default="cheia",
        help="sem nada, só com os participantes ou com itens em todos os estados",
    )
    parser.add_argument(
        "--segundos", type=float, default=60, help="quanto demora cada transcrição"
    )
    parser.add_argument(
        "--janela",
        choices=("simulada", "windows"),
        default="simulada",
        help="a simulada devolve na hora três gravações inventadas",
    )
    parser.add_argument("--porta", type=int, default=0)
    parser.add_argument("--abrir", action="store_true", help="abre o navegador")
    options = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="tibius-demo-") as folder:
        run(options, Path(folder))


def run(options: argparse.Namespace, folder: Path) -> None:
    fixture = Path(__file__).parent / "fixtures" / "vault"
    vault = shutil.copytree(fixture, folder / "vault")
    (folder / "outro vault").mkdir()
    archive = folder / "acervo"
    archive.mkdir()
    offered = [record(archive / f"Session-52_p{part}.wav", 3) for part in (1, 2)]
    offered.append(record(archive / LONG))

    def ask() -> list[Path]:
        time.sleep(1.5)
        return offered

    core = Core(
        folder / "trabalho",
        Publisher(vault, folder / "outro vault"),
        SlowTranscriber(options.segundos),
        ToneDiarizer(),
    )
    participants = Participants(core.work_dir)
    if options.cenario != "primeiro-uso":
        for name in PEOPLE:
            participants.add(name)
    with closing(Queue(core)) as queue:
        if options.cenario == "cheia":
            fill(core, queue, archive)
        window = ask_windows if options.janela == "windows" else ask
        page = Page(core, queue, participants, window, options.porta)
        with closing(page):
            serve(page, browser=options.abrir)


def fill(core: Core, queue: Queue, archive: Path) -> None:
    def add(
        number: int, *names: str, guests: tuple[str, ...] = (), claude=True
    ) -> None:
        session = Session(number, PEOPLE[:4], PEOPLE[4:], guests)
        files = [record(archive / name) for name in names]
        jobs = [core.prepare(file, participants=session.participants) for file in files]
        queue.add(jobs, session, claude)

    for number in (34, 35, 36):
        add(number, f"Sessao_{number}-pronta.wav")
    add(38, "Session-38_p1-falha.wav", "Session-38_p2-falha.wav")
    queue.pause()
    add(39, "Session-39-sumiu.wav")
    (archive / "Session-39-sumiu.wav").unlink()
    queue.resume()
    while not all(item.state in (DONE, FAILED) for item in queue.items):
        time.sleep(0.1)
    add(37, "Session-37_p1-pronta.wav", "Session-37_p2.wav", "Session-37_p3.wav")
    add(41, LONG, guests=("Téo", "Wolfeschlegelsteinhausenbergerdorff"), claude=False)
    for number in range(42, 52):
        add(number, f"Exandria - Sessão {number}.wav")


if __name__ == "__main__":
    # The engines go to another process, which has to find them in a module by name.
    import demo_page

    demo_page.main()
