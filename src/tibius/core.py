"""The interface of the core: everything the page or a command can ask for."""

import hashlib
import os
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from tibius import audio
from tibius.checkpoints import Checkpoints, Origin
from tibius.engines import Diarizer, Segment, Transcriber, Turn
from tibius.errors import TibiusError
from tibius.files import digest, replacing
from tibius.note import note_name, render_note
from tibius.publisher import Publisher
from tibius.recording import Excerpt, Recording
from tibius.side_by_side import run_side_by_side
from tibius.voices import RULE, Speech, join_voices

EXTRACTION = "extraction"
TRANSCRIPTION = "transcription"
DIARIZATION = "diarization"
JUNCTION = "junction"
ASSEMBLY = "assembly"
PUBLICATION = "publication"


@dataclass(frozen=True)
class Job:
    """An excerpt to transcribe and the folder that holds its checkpoints.

    `participants` is how many people were in the session, if known.
    """

    recording: Recording
    excerpt: Excerpt
    folder: Path
    participants: int | None = None

    @property
    def audio(self) -> Path:
        return self.folder / "audio.wav"

    @property
    def checkpoints(self) -> Checkpoints:
        return Checkpoints(self.folder, self.recording, self.excerpt)


@contextmanager
def _explaining_voices() -> Iterator[None]:
    """Engines fail in ways of their own; the user gets a message he can read."""
    try:
        yield
    except TibiusError:
        raise
    except Exception as error:
        raise TibiusError(
            "A separação das vozes falhou. O que já foi transcrito fica guardado e será "
            "aproveitado quando você rodar de novo. "
            f"Detalhe: {type(error).__name__}: {error}"
        ) from error


class Core:
    def __init__(
        self,
        work_dir: Path,
        publisher: Publisher,
        transcriber: Transcriber,
        diarizer: Diarizer,
    ):
        publisher.check_work_folder(work_dir)
        self._work_dir = work_dir
        self._publisher = publisher
        self._transcriber = transcriber
        self._diarizer = diarizer

    def prepare(
        self,
        recording: Path,
        start: str,
        end: str,
        participants: int | None = None,
    ) -> Job:
        """Check the request and describe the work, without processing anything.

        The same recording and excerpt always give the same job, so preparing again is
        how an interrupted one is resumed. Another number of participants only redoes
        the voices.
        """
        if participants is not None and participants < 1:
            raise TibiusError("O número de participantes precisa ser 1 ou mais.")
        source = Recording.locate(recording)
        excerpt = Excerpt.parse(start, end, audio.read_duration(source.path))
        identity = f"{os.path.normcase(source.path)}|{excerpt.start}|{excerpt.end}"
        suffix = hashlib.sha256(identity.encode("utf-8")).hexdigest()[:12]
        folder = self._work_dir / f"{source.path.stem[:40]}-{suffix}"
        return Job(source, excerpt, folder, participants)

    def run(self, job: Job) -> None:
        """Do the stages that are still missing, up to the text of the note."""
        self._publisher.check_work_folder(job.folder)
        job.folder.mkdir(parents=True, exist_ok=True)
        if not job.checkpoints.load(DIARIZATION, self._diarization_origin(job)):
            with _explaining_voices():
                self._diarizer.check()
        self._extract(job)
        self._recognize(job)
        self._join(job)
        self._assemble(job)

    def publish(self, job: Job) -> Path:
        """Write the note of a finished job to the vault and return its path."""
        self._publisher.check_work_folder(job.folder)
        checkpoints = job.checkpoints
        note = checkpoints.load(ASSEMBLY, self._joint_origin(job, after=JUNCTION))
        if note is None:
            raise TibiusError(
                "Este trecho ainda não foi transcrito. Transcreva antes de publicar."
            )
        last = checkpoints.load_outdated(PUBLICATION) or {}
        path, content = self._publisher.publish(
            note["name"], note["text"], last_published=last.get("sha256")
        )
        origin = self._joint_origin(job, after=ASSEMBLY)
        checkpoints.save(PUBLICATION, origin, {"path": str(path), "sha256": content})
        return path

    def _origin(self, after: str) -> Origin:
        return Origin(self._transcriber.name, self._transcriber.model, after)

    def _joint_origin(self, job: Job, after: str | tuple[str, ...]) -> Origin:
        """Of the stages that depend on both the text and the voices."""
        diarization = {
            "engine": self._diarizer.name,
            "model": self._diarizer.model,
            **self._diarization_settings(job),
        }
        return Origin(
            self._transcriber.name,
            self._transcriber.model,
            after,
            settings={"diarization": diarization, "voice_rule": dict(RULE)},
        )

    def _diarization_origin(self, job: Job) -> Origin:
        return Origin(
            self._diarizer.name,
            self._diarizer.model,
            after=EXTRACTION,
            settings=self._diarization_settings(job),
        )

    def _diarization_settings(self, job: Job) -> dict[str, Any]:
        own = self._diarizer.settings(job.participants)
        return {"participants": job.participants, **own}

    def _extract(self, job: Job) -> None:
        origin = Origin(audio.ENGINE)
        done = job.checkpoints.load(EXTRACTION, origin)
        if done and done["sha256"] == digest(job.audio):
            return
        with replacing(job.audio) as partial:
            audio.extract_excerpt(job.recording.path, job.excerpt, partial)
        job.checkpoints.save(EXTRACTION, origin, {"sha256": digest(job.audio)})

    def _recognize(self, job: Job) -> None:
        """Transcription and diarization: neither needs the other, so they overlap."""
        origin = self._diarization_origin(job)
        if job.checkpoints.load(DIARIZATION, origin):
            self._transcribe(job)
            return

        def diarize() -> list[Turn]:
            with _explaining_voices():
                return self._diarizer.diarize(job.audio, job.participants)

        def keep(turns: list[Turn]) -> None:
            offset = job.excerpt.start
            moved = [Turn(t.start + offset, t.end + offset, t.voice) for t in turns]
            output = {"turns": [asdict(turn) for turn in moved]}
            job.checkpoints.save(DIARIZATION, origin, output)

        try:
            run_side_by_side(lambda: self._transcribe(job), diarize, keep)
        except ExceptionGroup as both:
            text, voices = both.exceptions
            raise TibiusError(
                "A transcrição e a separação das vozes falharam.\n"
                f"Transcrição: {text}\nVozes: {voices}"
            ) from both

    def _transcribe(self, job: Job) -> None:
        origin = self._origin(after=EXTRACTION)
        if job.checkpoints.load(TRANSCRIPTION, origin):
            return
        offset = job.excerpt.start
        segments = [
            Segment(heard.start + offset, heard.end + offset, heard.text)
            for heard in self._transcriber.transcribe(job.audio)
        ]
        output = {"segments": [asdict(segment) for segment in segments]}
        job.checkpoints.save(TRANSCRIPTION, origin, output)

    def _join(self, job: Job) -> None:
        origin = self._joint_origin(job, after=(TRANSCRIPTION, DIARIZATION))
        if job.checkpoints.load(JUNCTION, origin):
            return
        # both were just checked or done
        transcription = job.checkpoints.load_outdated(TRANSCRIPTION)
        diarization = job.checkpoints.load_outdated(DIARIZATION)
        speeches = join_voices(
            [Segment(**segment) for segment in transcription["segments"]],
            [Turn(**turn) for turn in diarization["turns"]],
        )
        output = {"speeches": [asdict(speech) for speech in speeches]}
        job.checkpoints.save(JUNCTION, origin, output)

    def _assemble(self, job: Job) -> None:
        origin = self._joint_origin(job, after=JUNCTION)
        if job.checkpoints.load(ASSEMBLY, origin):
            return
        junction = job.checkpoints.load_outdated(JUNCTION)
        speeches = [Speech(**speech) for speech in junction["speeches"]]
        output = {
            "name": note_name(job.recording, job.excerpt),
            "text": render_note(
                job.recording, job.excerpt, self._transcriber, speeches
            ),
        }
        job.checkpoints.save(ASSEMBLY, origin, output)
