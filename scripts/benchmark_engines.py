"""Compare the speech engines on the same excerpt, as the command runs them.

    uv run python scripts/benchmark_engines.py GRAVACAO --inicio 00:10:00 --fim 00:20:00

The engines take turns, so that whatever else the machine is doing falls on all of them.
Only numbers are printed, never what was said, and the extracted audio is deleted.
"""

import argparse
import hashlib
import re
import statistics
import subprocess
import sys
import tempfile
import threading
import time
from collections import Counter, defaultdict
from dataclasses import dataclass
from itertools import groupby, pairwise
from pathlib import Path

from tibius import audio
from tibius.cli import ENGINES, PROJECT, build_transcriber
from tibius.engines import Segment, Transcriber
from tibius.errors import TibiusError
from tibius.recording import Excerpt, Recording

WORDS_IN_PHRASE = 6
GPU_COUNTERS = r"""
$counters = '\GPU Process Memory(*)\Dedicated Usage',
    '\GPU Process Memory(*)\Shared Usage',
    '\GPU Adapter Memory(*)\Dedicated Usage'
while ($true) {
    $own = (Get-Process whisper-cli -ErrorAction SilentlyContinue).Id
    $samples = (Get-Counter $counters -ErrorAction SilentlyContinue).CounterSamples
    foreach ($sample in $samples) {
        $adapter = $sample.Path -like '*gpu adapter memory*'
        if ($adapter -or ($own -and $sample.InstanceName -like "pid_${own}_*")) {
            $kind = if ($adapter) { 'adapter' }
                elseif ($sample.Path -like '*dedicated*') { 'dedicated' }
                else { 'shared' }
            "$kind $([long]$sample.CookedValue)"
        }
    }
}
"""


@dataclass
class Result:
    seconds: float
    segments: list[Segment]

    def describe(self) -> str:
        said = [segment for segment in self.segments if segment.text]
        words = re.findall(r"\w+", " ".join(s.text for s in said).lower())
        phrases = Counter(
            tuple(words[i : i + WORDS_IN_PHRASE])
            for i in range(len(words) - WORDS_IN_PHRASE + 1)
        )
        neighbours = pairwise(said)
        longest = max(
            (len(list(run)) for _, run in groupby(s.text for s in said)), default=0
        )
        spoken = sum(segment.end - segment.start for segment in said)
        return (
            f"falas={len(said)} palavras={len(words)} segundos_com_texto={spoken:.0f} "
            f"inaudiveis={len(self.segments) - len(said)} "
            f"falas_repetidas_em_seguida={sum(a.text == b.text for a, b in neighbours)} "
            f"maior_sequencia_igual={longest} "
            f"frases_de_{WORDS_IN_PHRASE}_palavras_repetidas="
            f"{sum(count - 1 for count in phrases.values())} "
            f"texto={self.fingerprint()}"
        )

    def fingerprint(self) -> str:
        """Equal for two runs only if they gave the same text at the same times."""
        return hashlib.sha256(repr(self.segments).encode("utf-8")).hexdigest()[:10]


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(errors="replace")
    options = _parse(argv)
    engines = {name: build_transcriber(name) for name in options.motores}
    try:
        source = Recording.locate(options.gravacao)
        excerpt = Excerpt.parse(
            options.inicio, options.fim, audio.read_duration(source.path)
        )
        folder = PROJECT / "trabalho" / "benchmark"
        folder.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=folder) as work:
            wav = Path(work) / "audio.wav"
            audio.extract_excerpt(source.path, excerpt, wav)
            failures = _compare(engines, wav, excerpt, options.rodadas)
            if options.memoria:
                failures += _measure_memory(engines, wav)
    except TibiusError as error:
        print(error, file=sys.stderr)
        return 1
    return 1 if failures else 0


def _compare(
    engines: dict[str, Transcriber], wav: Path, excerpt: Excerpt, rounds: int
) -> int:
    length = excerpt.end - excerpt.start
    print(f"trecho={length}s rodadas={rounds} motores={','.join(engines)}")
    results: dict[str, list[Result]] = defaultdict(list)
    failures: Counter[str] = Counter()
    for turn in range(1, rounds + 1):
        for name, engine in engines.items():
            try:
                began = time.perf_counter()
                segments = engine.transcribe(wav)
                result = Result(time.perf_counter() - began, segments)
            except TibiusError as error:
                failures[name] += 1
                print(f"{turn} {name} ERRO {error}", flush=True)
                continue
            print(
                f"{turn} {name} tempo={result.seconds:.1f}s {result.describe()}",
                flush=True,
            )
            if any(segment.text for segment in segments):
                results[name].append(result)
            else:
                # its time stays out of the summary: the work was not done
                failures[name] += 1
                print(f"{turn} {name} ERRO nenhum texto", flush=True)
    for name, engine in engines.items():
        times = [result.seconds for result in results[name]]
        counts = f"execuções={len(times)} erros={failures[name]}"
        if not times:
            print(f"RESUMO {name} {engine.model}: {counts} sem tempo medido")
            continue
        median = statistics.median(times)
        print(
            f"RESUMO {name} {engine.model}: {counts} "
            f"textos_diferentes={len({r.fingerprint() for r in results[name]})} "
            f"mediana={median:.1f}s faixa={min(times):.1f}-{max(times):.1f}s "
            f"variação={(max(times) - min(times)) / median:.1%} "
            f"fator={median / length:.3f} "
            f"minutos_por_hora={median / length * 60:.1f}"
        )
    return sum(failures.values())


def _measure_memory(engines: dict[str, Transcriber], wav: Path) -> int:
    """One more run of whisper.cpp, out of the comparison: watching it costs time.

    Returns the number of failures.
    """
    engine = engines.get("whisper.cpp")
    if engine is None:
        return 0
    peaks: dict[str, int] = defaultdict(int)
    before: list[int] = []
    watching = threading.Event()
    with subprocess.Popen(
        ["powershell", "-NoProfile", "-Command", GPU_COUNTERS],
        stdout=subprocess.PIPE,
        text=True,
    ) as watcher:

        def collect() -> None:
            for line in watcher.stdout:
                kind, value = line.split()
                if kind == "adapter" and "dedicated" not in peaks:
                    before.append(int(value))
                peaks[kind] = max(peaks[kind], int(value))
                watching.set()
            watching.set()  # it ended by itself, so there is nothing to wait for

        reader = threading.Thread(target=collect)
        reader.start()
        try:
            watching.wait(timeout=30)
            engine.transcribe(wav)
        finally:
            watcher.kill()
            reader.join()
    if not before or not peaks.get("dedicated") or "shared" not in peaks:
        print(f"MEMÓRIA {engine.model}: ERRO o uso da placa de vídeo não foi medido")
        return 1
    megabytes = {kind: peak // 2**20 for kind, peak in peaks.items()}
    print(
        f"MEMÓRIA {engine.model}: "
        f"pico_do_motor={megabytes['dedicated']}MB "
        f"pico_fora_da_placa={megabytes['shared']}MB "
        f"placa_antes={max(before) // 2**20}MB "
        f"pico_da_placa={megabytes['adapter']}MB"
    )
    return 0


def _parse(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Compara os motores de transcrição.")
    parser.add_argument("gravacao", type=Path, help="arquivo de áudio ou vídeo")
    parser.add_argument("--inicio", required=True, help="HH:MM:SS ou MM:SS")
    parser.add_argument("--fim", required=True, help="HH:MM:SS ou MM:SS")
    parser.add_argument("--rodadas", type=int, default=5)
    parser.add_argument("--motores", nargs="+", choices=ENGINES, default=ENGINES)
    parser.add_argument(
        "--memoria", action="store_true", help="mede também a memória da placa de vídeo"
    )
    return parser.parse_args(argv)


if __name__ == "__main__":
    sys.exit(main())
