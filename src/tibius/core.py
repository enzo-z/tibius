"""The interface of the core: everything the page or a command can ask for."""

import hashlib
import os
from collections.abc import Callable
from dataclasses import asdict, dataclass
from pathlib import Path

from tibius import audio
from tibius.checkpoints import Checkpoints, Origin
from tibius.engines import Segment, Transcriber
from tibius.errors import TibiusError
from tibius.files import digest, replacing
from tibius.note import note_name, render_note
from tibius.publisher import Publisher
from tibius.recording import Excerpt, Recording

EXTRACTION = "extraction"
TRANSCRIPTION = "transcription"
ASSEMBLY = "assembly"
PUBLICATION = "publication"


@dataclass(frozen=True)
class Job:
    """An excerpt to transcribe and the folder that holds its checkpoints."""

    recording: Recording
    excerpt: Excerpt
    folder: Path

    @property
    def audio(self) -> Path:
        return self.folder / "audio.wav"

    @property
    def checkpoints(self) -> Checkpoints:
        return Checkpoints(self.folder, self.recording, self.excerpt)


class Core:
    def __init__(self, work_dir: Path, publisher: Publisher, transcriber: Transcriber):
        publisher.check_work_folder(work_dir)
        self._work_dir = work_dir
        self._publisher = publisher
        self._transcriber = transcriber

    @property
    def work_dir(self) -> Path:
        return self._work_dir

    def prepare(
        self, recording: Path, start: str | None = None, end: str | None = None
    ) -> Job:
        """Check the request and describe the work, without processing anything.

        Without a start or an end, the excerpt goes from the beginning or to the end of
        the recording. The same recording and excerpt always give the same job, so preparing again is
        how an interrupted one is resumed.
        """
        source = Recording.locate(recording)
        excerpt = Excerpt.parse(start, end, audio.read_duration(source.path))
        return self.job_for(source, excerpt)

    def job_for(self, source: Recording, excerpt: Excerpt) -> Job:
        """The job of a recording and excerpt that were already checked."""
        identity = f"{os.path.normcase(source.path)}|{excerpt.start}|{excerpt.end}"
        suffix = hashlib.sha256(identity.encode("utf-8")).hexdigest()[:12]
        folder = self._work_dir / f"{source.path.stem[:40]}-{suffix}"
        return Job(source, excerpt, folder)

    def run(self, job: Job, on_stage: Callable[[str], None] = lambda _: None) -> None:
        """Do the stages that are still missing, up to the text of the note.

        `on_stage` is told each stage that is about to be done, not the ones reused.
        """
        self._publisher.check_work_folder(job.folder)
        job.folder.mkdir(parents=True, exist_ok=True)
        self._extract(job, on_stage)
        self._transcribe(job, on_stage)
        self._assemble(job, on_stage)

    def publish(self, job: Job) -> Path:
        """Write the note of a finished job to the vault and return its path."""
        self._publisher.check_work_folder(job.folder)
        checkpoints = job.checkpoints
        note = checkpoints.load(ASSEMBLY, self._origin(after=TRANSCRIPTION))
        if note is None:
            raise TibiusError(
                "Este trecho ainda não foi transcrito. Transcreva antes de publicar."
            )
        last = checkpoints.load_outdated(PUBLICATION) or {}
        path, content = self._publisher.publish(
            note["name"], note["text"], last_published=last.get("sha256")
        )
        origin = self._origin(after=ASSEMBLY)
        checkpoints.save(PUBLICATION, origin, {"path": str(path), "sha256": content})
        return path

    def _origin(self, after: str) -> Origin:
        return Origin(self._transcriber.name, self._transcriber.model, after)

    def _extract(self, job: Job, on_stage: Callable[[str], None]) -> None:
        origin = Origin(audio.ENGINE)
        done = job.checkpoints.load(EXTRACTION, origin)
        if done and done["sha256"] == digest(job.audio):
            return
        on_stage(EXTRACTION)
        if Recording.locate(job.recording.path) != job.recording:
            raise TibiusError(
                f"A gravação {job.recording.path} mudou depois de ser escolhida. "
                "Escolha-a de novo."
            )
        with replacing(job.audio) as partial:
            audio.extract_excerpt(job.recording.path, job.excerpt, partial)
        job.checkpoints.save(EXTRACTION, origin, {"sha256": digest(job.audio)})

    def _transcribe(self, job: Job, on_stage: Callable[[str], None]) -> None:
        origin = self._origin(after=EXTRACTION)
        if job.checkpoints.load(TRANSCRIPTION, origin):
            return
        on_stage(TRANSCRIPTION)
        offset = job.excerpt.start
        segments = [
            Segment(heard.start + offset, heard.end + offset, heard.text)
            for heard in self._transcriber.transcribe(job.audio)
        ]
        output = {"segments": [asdict(segment) for segment in segments]}
        job.checkpoints.save(TRANSCRIPTION, origin, output)

    def _assemble(self, job: Job, on_stage: Callable[[str], None]) -> None:
        origin = self._origin(after=TRANSCRIPTION)
        if job.checkpoints.load(ASSEMBLY, origin):
            return
        on_stage(ASSEMBLY)
        transcription = job.checkpoints.load(
            TRANSCRIPTION, self._origin(after=EXTRACTION)
        )
        segments = [Segment(**segment) for segment in transcription["segments"]]
        output = {
            "name": note_name(job.recording, job.excerpt),
            "text": render_note(
                job.recording, job.excerpt, self._transcriber, segments
            ),
        }
        job.checkpoints.save(ASSEMBLY, origin, output)
