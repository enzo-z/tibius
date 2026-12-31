"""Audio extraction through PyAV, which carries its own FFmpeg libraries."""

import wave
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import av

from tibius.errors import TibiusError
from tibius.recording import Excerpt

ENGINE = "pyav"
SAMPLE_RATE = 16000
_BYTES_PER_SAMPLE = 2
# Seeking lands on a packet before the target; the margin also lets lossy decoders settle.
_SEEK_MARGIN = 2.0
# Smaller differences between timestamps and decoded audio are rounding, not gaps.
_GAP_TOLERANCE = SAMPLE_RATE // 20
# How much of the end is read to find where the sound stops, in seconds.
_TAIL = 10.0
_END_TOLERANCE = 1.0


def read_duration(source: Path) -> float:
    """How far the sound of the recording really goes, in seconds.

    The duration in the file is not enough: it may be a guess from the bitrate, or be
    what the recording had before being cut short. The end of the file tells the truth
    and is quick to read; the whole file is only read when nothing is found there.
    """
    with _open_recording(source) as container:
        declared = (container.duration or 0) / av.time_base
    end = None
    if declared > _TAIL:
        end = _end_of_sound(source, since=declared - _TAIL)
    if end is None:
        end = _end_of_sound(source, since=0) or 0.0
    # the last instants may lack sound; there, trust what a player shows
    return declared if 0 <= declared - end < _END_TOLERANCE else end


def extract_excerpt(source: Path, excerpt: Excerpt, target: Path) -> None:
    """Write the excerpt as mono 16 kHz WAV, exactly as long as the excerpt."""
    total = (excerpt.end - excerpt.start) * SAMPLE_RATE
    written = 0
    heard = False
    with wave.open(str(target), "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(_BYTES_PER_SAMPLE)
        wav.setframerate(SAMPLE_RATE)
        for position, samples in _positioned_samples(source, excerpt.start):
            if position >= total:
                break
            if position > written:
                wav.writeframes(bytes((position - written) * _BYTES_PER_SAMPLE))
                written = position
            fresh = samples[(written - position) * _BYTES_PER_SAMPLE :]
            fresh = fresh[: (total - written) * _BYTES_PER_SAMPLE]
            heard = heard or bool(fresh)
            wav.writeframes(fresh)
            written += len(fresh) // _BYTES_PER_SAMPLE
        wav.writeframes(bytes((total - written) * _BYTES_PER_SAMPLE))
    if not heard:
        raise TibiusError(f"Não há áudio neste trecho da gravação {source}.")


@contextmanager
def _open_recording(source: Path) -> Iterator[av.container.InputContainer]:
    try:
        with av.open(str(source)) as container:
            if not container.streams.audio:
                raise TibiusError(f"A gravação não tem faixa de áudio: {source}")
            yield container
    except av.FFmpegError as error:
        raise TibiusError(
            f"Não foi possível ler a gravação {source}. O arquivo pode estar "
            f"corrompido ou não ser de áudio nem de vídeo. Detalhe: {error}"
        ) from error


def _end_of_sound(source: Path, since: float) -> float | None:
    """Where the last sound after `since` ends, or None if there is none."""
    with _open_recording(source) as container:
        stream = container.streams.audio[0]
        origin = (container.start_time or 0) / av.time_base
        if since > 0:
            container.seek(int((since + origin) * av.time_base))
        ends = [
            float((packet.pts + (packet.duration or 0)) * packet.time_base) - origin
            for packet in container.demux(stream)
            if packet.pts is not None
        ]
        return max(ends, default=None)


def _positioned_samples(source: Path, start: int) -> Iterator[tuple[int, bytes]]:
    """Yield decoded audio with its position, in samples, relative to `start`."""
    with _open_recording(source) as container:
        stream = container.streams.audio[0]
        origin = (container.start_time or 0) / av.time_base
        if start > _SEEK_MARGIN:
            container.seek(int((start - _SEEK_MARGIN + origin) * av.time_base))
        resampler = av.AudioResampler(format="s16", layout="mono", rate=SAMPLE_RATE)
        cursor = None
        for frame in container.decode(stream):
            if frame.pts is not None:
                stamp = float(frame.pts * frame.time_base) - origin - start
                position = round(stamp * SAMPLE_RATE)
                if cursor is None or abs(position - cursor) > _GAP_TOLERANCE:
                    cursor = position
            if cursor is None:
                continue  # where this audio belongs is not known yet
            for piece in resampler.resample(frame):
                size = piece.samples * _BYTES_PER_SAMPLE
                yield cursor, bytes(piece.planes[0])[:size]
                cursor += piece.samples
