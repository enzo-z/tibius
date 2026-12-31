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


def read_duration(source: Path) -> float:
    """Length of the recording in seconds, as a player shows it."""
    with _open_recording(source) as container:
        if container.duration is not None:
            return container.duration / av.time_base
        # interrupted captures do not record it: look for where the sound ends
        ends = [
            float((packet.pts + (packet.duration or 0)) * packet.time_base)
            for packet in container.demux(container.streams.audio[0])
            if packet.pts is not None
        ]
        return max(ends, default=0.0) - (container.start_time or 0) / av.time_base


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
