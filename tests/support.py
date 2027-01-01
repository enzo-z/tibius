"""Synthetic recordings and the engine double shared by the tests."""

import ctypes
import os
import subprocess
import sys
import time
import wave
from collections.abc import Callable
from pathlib import Path
from typing import Any

import av
import numpy as np

from tibius import processes
from tibius.engines import Segment, Turn

RATE = 44100


def make_recording(
    path: Path,
    *,
    seconds: int,
    beeps: list[tuple[float, ...]],
    codec: str,
    video: bool = False,
    options: dict[str, str] | None = None,
    codec_options: dict[str, str] | None = None,
) -> Path:
    """Write a stereo recording that is silent except for a tone in each interval.

    A third number in the interval is the pitch of the tone, which is 1000 Hz without it.
    """
    time = np.arange(seconds * RATE) / RATE
    mono = np.zeros(time.size)
    for start, end, *pitch in beeps:
        loud = (time >= start) & (time < end)
        mono[loud] = 0.5 * np.sin(2 * np.pi * (pitch or [1000])[0] * time[loud])
    stereo = np.repeat((mono * 32767).astype(np.int16), 2)

    with av.open(str(path), "w", options=options or {}) as container:
        if video:
            # one keyframe only: seeking by video alone would land at the beginning
            picture = container.add_stream("mpeg4", rate=5)
            picture.cctx.width, picture.cctx.height = 64, 64
            picture.cctx.gop_size = seconds * 5
            picture.cctx.pix_fmt = "yuv420p"
        rate = 48000 if codec == "libopus" else RATE
        sound = container.add_stream(codec, rate=rate, options=codec_options)
        sound.cctx.layout = "stereo"
        for second in range(seconds):
            if video:
                for _ in range(5):
                    image = av.VideoFrame.from_ndarray(
                        np.zeros((64, 64, 3), dtype=np.uint8), format="rgb24"
                    )
                    container.mux(picture.encode(image))
            block = stereo[second * RATE * 2 : (second + 1) * RATE * 2]
            frame = av.AudioFrame.from_ndarray(
                block.reshape(1, -1), format="s16", layout="stereo"
            )
            frame.sample_rate = RATE
            frame.pts = second * RATE
            container.mux(sound.encode(frame))
        if video:
            container.mux(picture.encode(None))
        container.mux(sound.encode(None))
    return path


def copy_packets(
    source: Path,
    target: Path,
    *,
    kind: str | None = None,
    drop: tuple[float, float] = (0, 0),
) -> Path:
    """Copy without re-encoding, leaving out the sound of an interval in seconds.

    `kind` chooses the only stream to keep, `audio` or `video`.
    """
    with av.open(str(source)) as original, av.open(str(target), "w") as container:
        copies = {
            stream.index: container.add_stream_from_template(stream)
            for stream in original.streams
            if kind in (None, stream.type)
        }
        for packet in original.demux(*(original.streams[index] for index in copies)):
            if packet.dts is None:
                continue
            moment = packet.pts * packet.time_base
            if packet.stream.type == "audio" and drop[0] <= moment < drop[1]:
                continue
            packet.stream = copies[packet.stream.index]
            container.mux(packet)
    return target


def cut_file(source: Path, target: Path, *, second: float, extra: int = 0) -> Path:
    """Copy the file only up to the sound of that second, as a copy cut short does.

    `extra` bytes of the next packet are kept, as when the cut falls inside it.
    """
    size = _byte_of(source, second) + extra
    target.write_bytes(source.read_bytes()[:size])
    return target


def add_zeros(source: Path, target: Path, *, count: int, second: float | None = None):
    """Copy the file with a run of zeros before the sound of that second, or at the end.

    Interrupted writes and copies of damaged disks leave files like these.
    """
    data = source.read_bytes()
    size = len(data) if second is None else _byte_of(source, second)
    target.write_bytes(data[:size] + bytes(count) + data[size:])
    return target


def _byte_of(source: Path, second: float) -> int:
    """Where in the file the sound of that second starts, counting from the start."""
    with av.open(str(source)) as original:
        origin = (original.start_time or 0) / av.time_base
        return next(
            packet.pos
            for packet in original.demux(original.streams.audio[0])
            if packet.pts * packet.time_base - origin >= second
        )


class ToneTranscriber:
    """Stands in for the speech engine: every tone it hears becomes a segment.

    Like the real ones, it gives a segment without text for speech it detects but
    cannot make out: the tones whose position is in `inaudible`.
    """

    name = "motor-de-teste"

    def __init__(
        self,
        model: str = "modelo-a",
        failure: BaseException | None = None,
        says: str = "fala número",
        inaudible: tuple[int, ...] = (),
    ):
        self.model = model
        self.says = says
        self.failure = failure
        self.inaudible = inaudible
        self.calls = 0

    def transcribe(self, audio: Path) -> list[Segment]:
        self.calls += 1
        if self.failure:
            raise self.failure
        with wave.open(str(audio), "rb") as wav:
            rate = wav.getframerate()
            samples = np.frombuffer(wav.readframes(wav.getnframes()), dtype=np.int16)
        window = rate // 100
        blocks = np.abs(samples[: samples.size // window * window].astype(np.int32))
        loud = blocks.reshape(-1, window).max(axis=1) > 3000
        edges = np.flatnonzero(np.diff(np.concatenate(([0], loud, [0]))))
        return [
            Segment(
                float(start) / 100,
                float(end) / 100,
                "" if position in self.inaudible else f"{self.says} {position}",
            )
            for position, (start, end) in enumerate(edges.reshape(-1, 2), start=1)
        ]


class ScriptedTranscriber:
    """Stands in for the speech engine: always hears these lines, one per second."""

    name = "motor-de-roteiro"
    model = "roteiro"

    def __init__(self, *lines: str):
        self.lines = lines
        self.calls = 0

    def transcribe(self, audio: Path) -> list[Segment]:
        self.calls += 1
        return [
            Segment(float(second), second + 0.9, line)
            for second, line in enumerate(self.lines)
        ]


class ToneDiarizer:
    """Stands in for the diarization engine: tones of the same pitch are the same voice.

    Like the real one, it names the voices in an order that is not the one in which they
    speak, and gives no turn where it recognizes no voice: the pitches in `unknown`.
    """

    name = "diarizador-de-teste"

    def __init__(
        self,
        model: str = "vozes-a",
        failure: BaseException | None = None,
        unknown: tuple[int, ...] = (),
        unavailable: BaseException | None = None,
        max_voices: int = 9,
        hold: Path | None = None,
    ):
        self.model = model
        self.failure = failure
        self.unavailable = unavailable
        self.max_voices = max_voices
        self.unknown = unknown
        self.hold = hold  # while this file exists, the engine does not finish
        self.participants: list[int | None] = []  # what each call was told

    def settings(self, participants: int | None) -> dict[str, Any]:
        return {"max_voices": self.max_voices}

    def check(self) -> None:
        if self.unavailable:
            raise self.unavailable

    def diarize(self, audio: Path, participants: int | None) -> list[Turn]:
        self.participants.append(participants)
        while self.hold and self.hold.exists():
            time.sleep(0.01)
        if self.failure:
            raise self.failure
        tones = [
            (tone.start, tone.end, _pitch(audio, tone.start, tone.end))
            for tone in ToneTranscriber().transcribe(audio)
        ]
        pitches = sorted({pitch for _, _, pitch in tones})
        return [
            Turn(start, end, f"SPEAKER_{pitches.index(pitch):02}")
            for start, end, pitch in tones
            if pitch not in self.unknown
        ]


def _pitch(audio: Path, start: float, end: float) -> int:
    """The pitch of the tone in the interval, to the nearest 100 Hz."""
    with wave.open(str(audio), "rb") as wav:
        rate = wav.getframerate()
        wav.setpos(round(start * rate))
        frames = wav.readframes(round((end - start) * rate))
    samples = np.frombuffer(frames, dtype=np.int16)
    strongest = np.abs(np.fft.rfft(samples)).argmax()
    return round(strongest * rate / samples.size / 100) * 100


class ObservedTranscriber(ToneTranscriber):
    """A tone engine that leaves on disk what it did, since it runs in another process.

    `log` gets a line when each transcription starts and ends. While the file `hold`
    exists, the engine does not finish: it launches a program of its own, as whisper.cpp
    does, and writes in the log the process of the engine and that of the program.
    """

    def __init__(self, log: Path, hold: Path, failure: BaseException | None = None):
        super().__init__(failure=failure)
        self.log = log
        self.hold = hold

    def transcribe(self, audio: Path) -> list[Segment]:
        name = audio.parent.name.rsplit("-", 1)[0]
        self._write(f"início {name}")
        print("carregando o modelo", flush=True)  # as native libraries do
        if self.hold.exists():
            program = subprocess.Popen(
                [sys.executable, "-c", _ENDLESS_PROGRAM],
                stdout=subprocess.PIPE,
                text=True,
            )
            self._write(f"processos {os.getpid()} {program.stdout.readline().strip()}")
        while self.hold.exists():
            time.sleep(0.01)
        segments = super().transcribe(audio)
        self._write(f"fim {name}")
        return segments

    def _write(self, line: str) -> None:
        with open(self.log, "a", encoding="utf-8") as log:
            log.write(line + "\n")


_ENDLESS_PROGRAM = """
import os, time
model = b"x" * (500 << 20)  # as large as a model, which takes a while to be let go
print(os.getpid(), flush=True)
time.sleep(600)
"""


class DyingTranscriber(ToneTranscriber):
    """An engine whose native code brings its whole process down."""

    def transcribe(self, audio: Path) -> list[Segment]:
        os._exit(3)


class WindowsDouble:
    """The real kernel32, which remembers the groups that are open.

    While `stuck`, no process seems to end, as when a driver holds one.
    """

    def __init__(self):
        self._real = processes._kernel32
        self.open_groups = set()
        self.stuck = False

    def __getattr__(self, name):
        return getattr(self._real, name)

    def CreateJobObjectW(self, *arguments):
        group = self._real.CreateJobObjectW(*arguments)
        self.open_groups.add(group)
        return group

    def CloseHandle(self, handle):
        self.open_groups.discard(handle.value)
        return self._real.CloseHandle(handle)

    def WaitForSingleObject(self, *arguments):
        timed_out = 0x102
        return timed_out if self.stuck else self._real.WaitForSingleObject(*arguments)


def wait_until(happened: Callable[[], object], seconds: float = 30) -> None:
    """The time limit only matters when something is broken."""
    limit = time.monotonic() + seconds
    while not happened():
        assert time.monotonic() < limit, "o esperado não aconteceu a tempo"
        time.sleep(0.01)


def is_running(process_id: int) -> bool:
    kernel32 = ctypes.WinDLL("kernel32")
    kernel32.OpenProcess.restype = ctypes.c_void_p
    synchronize = 0x00100000
    handle = kernel32.OpenProcess(synchronize, False, process_id)
    if not handle:
        return False
    handle = ctypes.c_void_p(handle)
    try:
        return kernel32.WaitForSingleObject(handle, 0) != 0
    finally:
        kernel32.CloseHandle(handle)
