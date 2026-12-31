"""The interface of the core: everything the page or a command can ask for."""

import hashlib
import os
from dataclasses import asdict, dataclass, replace
from pathlib import Path
from typing import Any

from tibius import audio
from tibius.checkpoints import Checkpoints, Origin
from tibius.correction import RULE_VERSION, CorrectionReport, correct
from tibius.engines import Segment, Transcriber
from tibius.errors import TibiusError
from tibius.files import digest, replacing
from tibius.lexicon import Lexicon
from tibius.note import note_name, render_note
from tibius.publisher import Publisher
from tibius.recording import Excerpt, Recording

EXTRACTION = "extraction"
TRANSCRIPTION = "transcription"
CORRECTION = "correction"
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
    def __init__(
        self,
        work_dir: Path,
        publisher: Publisher,
        transcriber: Transcriber,
        lexicon: Lexicon | None = None,
    ):
        publisher.check_work_folder(work_dir)
        self._work_dir = work_dir
        self._publisher = publisher
        self._transcriber = transcriber
        self._lexicon = lexicon or Lexicon.load()

    def prepare(self, recording: Path, start: str, end: str) -> Job:
        """Check the request and describe the work, without processing anything.

        The same recording and excerpt always give the same job, so preparing again is
        how an interrupted one is resumed.
        """
        source = Recording.locate(recording)
        excerpt = Excerpt.parse(start, end, audio.read_duration(source.path))
        identity = f"{os.path.normcase(source.path)}|{excerpt.start}|{excerpt.end}"
        suffix = hashlib.sha256(identity.encode("utf-8")).hexdigest()[:12]
        folder = self._work_dir / f"{source.path.stem[:40]}-{suffix}"
        return Job(source, excerpt, folder)

    def run(self, job: Job) -> None:
        """Do the stages that are still missing, up to the text of the note."""
        self._publisher.check_work_folder(job.folder)
        job.folder.mkdir(parents=True, exist_ok=True)
        self._extract(job)
        self._transcribe(job)
        self._correct(job)
        self._assemble(job)

    def publish(self, job: Job) -> Path:
        """Write the note of a finished job to the vault and return its path."""
        self._publisher.check_work_folder(job.folder)
        checkpoints = job.checkpoints
        note = self._finished_note(job)
        last = checkpoints.load_outdated(PUBLICATION) or {}
        path, content = self._publisher.publish(
            note["name"], note["text"], last_published=last.get("sha256")
        )
        origin = self._origin(after=ASSEMBLY)
        checkpoints.save(PUBLICATION, origin, {"path": str(path), "sha256": content})
        return path

    def correction_report(self, job: Job) -> CorrectionReport:
        """The replacements and doubts behind the note of a finished job."""
        self._finished_note(job)
        return CorrectionReport.from_dict(job.checkpoints.load_outdated(CORRECTION))

    def _finished_note(self, job: Job) -> dict[str, Any]:
        """The note as last assembled, even if the lexicon has changed since then."""
        note = job.checkpoints.load(ASSEMBLY, self._assembly_origin())
        if note is None:
            raise TibiusError(
                "Este trecho ainda não foi transcrito. Transcreva antes de publicar."
            )
        return note

    def _assembly_origin(self) -> Origin:
        # both, so that a text corrected from an older transcription is not accepted
        return self._origin(after=(TRANSCRIPTION, CORRECTION))

    def _origin(self, after: str | tuple[str, ...]) -> Origin:
        return Origin(self._transcriber.name, self._transcriber.model, after)

    def _extract(self, job: Job) -> None:
        origin = Origin(audio.ENGINE)
        done = job.checkpoints.load(EXTRACTION, origin)
        if done and done["sha256"] == digest(job.audio):
            return
        with replacing(job.audio) as partial:
            audio.extract_excerpt(job.recording.path, job.excerpt, partial)
        job.checkpoints.save(EXTRACTION, origin, {"sha256": digest(job.audio)})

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

    def _correct(self, job: Job) -> None:
        settings = {"lexicon": self._lexicon.fingerprint, "rule": RULE_VERSION}
        origin = Origin("lexicon", after=TRANSCRIPTION, settings=settings)
        if job.checkpoints.load(CORRECTION, origin):
            return
        report = correct(self._raw_segments(job), self._lexicon)
        job.checkpoints.save(CORRECTION, origin, asdict(report))

    def _raw_segments(self, job: Job) -> list[Segment]:
        transcription = job.checkpoints.load(
            TRANSCRIPTION, self._origin(after=EXTRACTION)
        )
        return [Segment(**segment) for segment in transcription["segments"]]

    def _assemble(self, job: Job) -> None:
        origin = self._assembly_origin()
        if job.checkpoints.load(ASSEMBLY, origin):
            return
        texts = job.checkpoints.load_outdated(CORRECTION)["texts"]
        segments = [
            replace(segment, text=text)
            for segment, text in zip(self._raw_segments(job), texts, strict=True)
        ]
        output = {
            "name": note_name(job.recording, job.excerpt),
            "text": render_note(
                job.recording, job.excerpt, self._transcriber, segments
            ),
        }
        job.checkpoints.save(ASSEMBLY, origin, output)
