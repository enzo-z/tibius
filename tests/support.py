"""Synthetic recordings and the engine double shared by the tests."""

import wave
from pathlib import Path

import av
import numpy as np

from tibius.engines import Segment

RATE = 44100


def make_recording(
    path: Path,
    *,
    seconds: int,
    beeps: list[tuple[float, float]],
    codec: str,
    video: bool = False,
    options: dict[str, str] | None = None,
    codec_options: dict[str, str] | None = None,
) -> Path:
    """Write a stereo recording that is silent except for a tone in each interval."""
    time = np.arange(seconds * RATE) / RATE
    loud = np.zeros(time.size, dtype=bool)
    for start, end in beeps:
        loud |= (time >= start) & (time < end)
    mono = np.where(loud, 0.5 * np.sin(2 * np.pi * 1000 * time), 0)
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
    """Stands in for the speech engine: every tone it hears becomes a segment."""

    name = "motor-de-teste"

    def __init__(
        self,
        model: str = "modelo-a",
        failure: BaseException | None = None,
        says: str = "fala número",
    ):
        self.model = model
        self.says = says
        self.failure = failure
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
            Segment(float(start) / 100, float(end) / 100, f"{self.says} {position}")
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
