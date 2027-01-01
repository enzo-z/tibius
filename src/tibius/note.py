"""Text of the transcription note."""

import json
from itertools import groupby

from tibius.engines import Transcriber
from tibius.recording import Excerpt, Recording, format_timestamp
from tibius.voices import Speech


def note_name(recording: Recording, excerpt: Excerpt) -> str:
    start, end = (
        "{}h{}m{}s".format(*format_timestamp(moment).split(":"))
        for moment in (excerpt.start, excerpt.end)
    )
    return f"{recording.path.stem}_{start}-{end}-Transcricao.md"


def render_note(
    recording: Recording,
    excerpt: Excerpt,
    transcriber: Transcriber,
    speeches: list[Speech],
) -> str:
    start, end = format_timestamp(excerpt.start), format_timestamp(excerpt.end)
    properties = {
        "tipo": "transcricao",
        "gravacao": recording.path.name,
        "inicio": start,
        "fim": end,
        "motor": transcriber.name,
        "modelo": transcriber.model,
    }
    # a JSON string is also a valid YAML string, whatever the file name contains
    frontmatter = "\n".join(
        f"{name}: {json.dumps(value, ensure_ascii=False)}"
        for name, value in properties.items()
    )
    lines = []
    for voice, together in groupby(speeches, key=lambda speech: speech.voice):
        lines.append(f"**Voz {voice}**" if voice else "**Voz desconhecida**")
        lines += [f"**{format_timestamp(s.start)}** {_spoken(s)}" for s in together]
    body = "\n\n".join(lines) or "_Nenhuma fala reconhecida neste trecho._"
    return (
        f"---\n{frontmatter}\n---\n\n"
        f"# Transcrição de {recording.path.stem}\n\n"
        f"## {recording.path.name} ({start} a {end})\n\n{body}\n"
    )


def _spoken(speech: Speech) -> str:
    # tells how far to listen in the recording to try to recover what was said
    lost = f"_[inaudível até {format_timestamp(speech.end)}]_"
    return speech.text or lost
