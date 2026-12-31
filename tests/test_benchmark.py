"""The benchmark must not present as a measurement something that was not measured."""

import re
import time

import benchmark_engines
import pytest
from support import ToneTranscriber

from tibius.errors import TibiusError


class SilentAtFirst(ToneTranscriber):
    """Slow and without any text in the first round, then fast and right."""

    def transcribe(self, audio):
        if self.calls == 0:
            time.sleep(1)
            self.inaudible = (1, 2)
        else:
            self.inaudible = ()
        return super().transcribe(audio)


@pytest.fixture
def benchmark(recording, tmp_path, monkeypatch, capsys):
    """Run it on 15 s with these engines; give the exit code and what was printed."""
    monkeypatch.setattr(benchmark_engines, "PROJECT", tmp_path)

    def run(engines, *arguments):
        monkeypatch.setattr(benchmark_engines, "build_transcriber", engines.get)
        code = benchmark_engines.main(
            [
                *(str(recording), "--inicio", "00:00:30", "--fim", "00:00:45"),
                *("--motores", *engines, *arguments),
            ]
        )
        return code, capsys.readouterr().out

    return run


def summary(printed, engine):
    [line] = [x for x in printed.splitlines() if x.startswith(f"RESUMO {engine} ")]
    return line


def test_an_engine_that_always_fails_still_gets_a_summary(benchmark):
    code, printed = benchmark(
        {
            "whisper.cpp": ToneTranscriber(failure=TibiusError("quebrou")),
            "faster-whisper": ToneTranscriber(),
        },
        *("--rodadas", "2"),
    )

    assert code == 1
    assert "execuções=0 erros=2" in summary(printed, "whisper.cpp")
    assert "mediana" not in summary(printed, "whisper.cpp")
    assert "execuções=2 erros=0" in summary(printed, "faster-whisper")
    assert "mediana" in summary(printed, "faster-whisper")


def test_the_time_of_a_round_without_text_is_not_counted(benchmark):
    code, printed = benchmark({"whisper.cpp": SilentAtFirst()}, "--rodadas", "3")

    assert code == 1
    line = summary(printed, "whisper.cpp")
    assert "execuções=2 erros=1 textos_diferentes=1" in line
    slowest = re.search(r"faixa=[\d.]+-([\d.]+)s", line)
    assert float(slowest[1]) < 1


def test_memory_that_was_not_seen_is_an_error_and_not_zero(benchmark, monkeypatch):
    monkeypatch.setattr(
        benchmark_engines, "GPU_COUNTERS", '[Console]::Out.Write("adapter 9`n")'
    )

    code, printed = benchmark(
        {"whisper.cpp": ToneTranscriber()}, "--rodadas", "1", "--memoria"
    )

    assert code == 1
    [line] = [x for x in printed.splitlines() if x.startswith("MEMÓRIA")]
    assert "ERRO" in line
    assert "MB" not in line


def test_memory_that_was_seen_is_given_in_megabytes(benchmark, monkeypatch):
    samples = "adapter 7340032`ndedicated 2097152`nshared 0`nadapter 9437184`n"
    monkeypatch.setattr(
        benchmark_engines, "GPU_COUNTERS", f'[Console]::Out.Write("{samples}")'
    )

    code, printed = benchmark(
        {"whisper.cpp": ToneTranscriber()}, "--rodadas", "1", "--memoria"
    )

    assert code == 0
    assert (
        "pico_do_motor=2MB pico_fora_da_placa=0MB placa_antes=7MB pico_da_placa=9MB"
        in printed
    )
