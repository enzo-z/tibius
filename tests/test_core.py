"""Main test seam: the core interface the page will use. Only the speech engine is fake."""

from pathlib import Path

import pytest
from support import (
    ToneTranscriber,
    add_zeros,
    copy_packets,
    cut_file,
    make_recording,
)

from tibius.errors import TibiusError


def notes_in(vault: Path) -> list[Path]:
    return sorted(vault.rglob("*-Transcricao.md"))


def test_excerpt_from_the_middle_becomes_a_note_timed_by_the_recording(
    make_core, recording, vault
):
    core = make_core()

    job = core.prepare(recording, start="00:00:30", end="00:00:45")
    core.run(job)
    assert notes_in(vault) == []  # only publishing touches the vault
    note = core.publish(job)

    assert notes_in(vault) == [note]
    assert note.parent == vault / "Sessions"
    assert note.name == "Session-37_p1_00h00m30s-00h00m45s-Transcricao.md"
    text = note.read_text(encoding="utf-8")
    assert "**00:00:37** fala número 1" in text
    assert "**00:00:41** fala número 2" in text
    assert "fala número 3" not in text  # the tone at 10 s is outside the excerpt
    assert 'gravacao: "Session-37_p1.mp4"' in text
    assert 'inicio: "00:00:30"' in text
    assert 'fim: "00:00:45"' in text
    assert 'motor: "motor-de-teste"' in text
    assert "## Session-37_p1.mp4 (00:00:30 a 00:00:45)" in text


def test_an_excerpt_without_speech_says_so_in_the_note(make_core, recording):
    core = make_core()

    job = core.prepare(recording, start="00:00:15", end="00:00:30")
    core.run(job)

    text = core.publish(job).read_text(encoding="utf-8")
    assert "Nenhuma fala reconhecida neste trecho" in text


def test_speech_that_was_lost_is_marked_and_silence_is_not(make_core, recording):
    """The silence around the tones, and the excerpt without any, get no mark."""
    core = make_core(ToneTranscriber(inaudible=(1,)))

    job = core.prepare(recording, start="00:00:30", end="00:00:45")
    core.run(job)

    text = core.publish(job).read_text(encoding="utf-8")
    assert "**00:00:37** _[inaudível até 00:00:38]_\n" in text
    assert text.count("inaudível") == 1
    assert "**00:00:41** fala número 2" in text


def test_a_model_given_as_a_windows_path_keeps_the_properties_readable(
    make_core, recording
):
    """Obsidian reads them as YAML, where a lone backslash in quotes is an escape."""
    core = make_core(ToneTranscriber("C:\\modelos\\xadrez"))

    job = core.prepare(recording, start="00:00:30", end="00:00:45")
    core.run(job)

    text = core.publish(job).read_text(encoding="utf-8")
    assert r'modelo: "C:\\modelos\\xadrez"' in text


@pytest.mark.parametrize(
    ("name", "codec", "options"),
    [
        ("Sessão 13.mkv", "libopus", {}),
        ("Sessão 13.mp3", "libmp3lame", {}),
        ("Sessão 13.wav", "pcm_s16le", {}),
        # interrupted captures have no duration in the header
        ("captura.mkv", "aac", {"live": "1"}),
    ],
)
def test_common_formats_keep_the_timing_of_the_recording(
    make_core, tmp_path, name, codec, options
):
    recording = make_recording(
        tmp_path / name,
        seconds=60,
        beeps=[(37.1, 38), (41.9, 43)],
        codec=codec,
        options=options,
    )
    core = make_core()

    job = core.prepare(recording, start="00:00:30", end="00:00:45")
    core.run(job)
    text = core.publish(job).read_text(encoding="utf-8")

    assert "**00:00:37** fala número 1" in text
    assert "**00:00:41** fala número 2" in text


def test_speech_at_the_edges_of_the_excerpt_is_kept(make_core, tmp_path):
    recording = make_recording(
        tmp_path / "Sessão 13.mp3",
        seconds=60,
        beeps=[(37.1, 38), (41.9, 43)],
        codec="libmp3lame",
    )
    core = make_core()

    job = core.prepare(recording, start="00:00:37", end="00:00:42")
    core.run(job)
    text = core.publish(job).read_text(encoding="utf-8")

    assert "**00:00:37** fala número 1" in text
    assert "**00:00:41** fala número 2" in text


def test_audio_missing_from_the_file_does_not_shift_what_comes_after(
    make_core, tmp_path
):
    whole = make_recording(
        tmp_path / "inteira.mkv", seconds=60, beeps=[(41.9, 43)], codec="aac"
    )
    recording = copy_packets(
        whole, tmp_path / "com_falha.mkv", kind="audio", drop=(33, 38)
    )
    core = make_core()

    job = core.prepare(recording, start="00:00:30", end="00:00:45")
    core.run(job)

    assert "**00:00:41** fala número 1" in core.publish(job).read_text(encoding="utf-8")


@pytest.mark.parametrize(
    ("start", "end", "reason"),
    [
        ("meia hora", "00:00:45", "meia hora"),
        ("", "00:00:45", "HH:MM:SS"),
        ("00:00:75", "00:01:30", "00:00:75"),
        ("-00:00:10", "00:00:45", "-00:00:10"),
        ("00:00:45", "00:00:30", "depois do início"),
        ("00:00:30", "00:00:30", "depois do início"),
        ("00:00:50", "00:01:01", "00:01:00"),  # the recording ends at 00:01:00
        ("00:05:00", "00:06:00", "00:01:00"),
        ("00:05:00", None, "começa em 00:05:00, mas .* termina em 00:01:00"),
    ],
)
def test_bad_timing_is_refused_before_any_processing(
    make_core, recording, tmp_path, start, end, reason
):
    transcriber = ToneTranscriber()

    with pytest.raises(TibiusError, match=reason):
        make_core(transcriber).prepare(recording, start=start, end=end)

    assert transcriber.calls == 0
    assert not (tmp_path / "trabalho").exists()


def test_an_excerpt_may_reach_the_very_end_and_omit_the_hours(make_core, recording):
    core = make_core()

    job = core.prepare(recording, start="00:30", end="01:00")
    core.run(job)

    assert "**00:00:37** fala número 1" in core.publish(job).read_text(encoding="utf-8")


def test_a_capture_without_duration_still_has_an_end(make_core, tmp_path):
    recording = make_recording(
        tmp_path / "captura.mkv",
        seconds=20,
        beeps=[],
        codec="aac",
        options={"live": "1"},
    )

    with pytest.raises(TibiusError, match="00:00:20"):
        make_core().prepare(recording, start="00:00:10", end="00:00:25")


@pytest.mark.parametrize(
    ("name", "codec", "options", "codec_options"),
    [
        ("Sessão 13.aac", "aac", {}, {}),
        # variable bitrate and no header that tells the duration
        (
            "Sessão 13.mp3",
            "libmp3lame",
            {"write_xing": "0"},
            {"flags": "+qscale", "global_quality": "472"},
        ),
    ],
)
def test_a_duration_guessed_from_the_bitrate_does_not_hide_the_rest(
    make_core, tmp_path, name, codec, options, codec_options
):
    """The loud beginning makes these files look shorter than they are."""
    recording = make_recording(
        tmp_path / name,
        seconds=60,
        beeps=[(0, 30), (52.1, 53), (56.9, 58)],
        codec=codec,
        options=options,
        codec_options=codec_options,
    )
    core = make_core()

    job = core.prepare(recording, start="00:00:50", end="00:01:00")
    core.run(job)
    text = core.publish(job).read_text(encoding="utf-8")

    assert "**00:00:52** fala número 1" in text
    assert "**00:00:56** fala número 2" in text
    with pytest.raises(TibiusError, match="00:01:00"):
        core.prepare(recording, start="00:00:50", end="00:01:01")


@pytest.mark.parametrize(
    ("name", "codec", "options", "extra", "zeros"),
    [
        ("Sessão 13.mkv", "aac", {}, 0, 0),
        ("Sessão 13.mp3", "libmp3lame", {}, 0, 0),
        ("Sessão 13.mp4", "aac", {"movflags": "faststart"}, 0, 0),
        # the cut falls inside the header of a frame, which FFmpeg reports as an error
        ("Sessão 13.aac", "aac", {}, 3, 0),
        # and so does it when zeros follow the last packet
        ("Sessão 13.ts", "aac", {}, 0, 5000),
    ],
)
def test_a_file_cut_short_ends_where_its_sound_ends(
    make_core, tmp_path, name, codec, options, extra, zeros
):
    (tmp_path / "inteira").mkdir()
    whole = make_recording(
        tmp_path / "inteira" / name,
        seconds=60,
        beeps=[(37.1, 38)],
        codec=codec,
        options=options,
    )
    recording = cut_file(whole, tmp_path / name, second=40.5, extra=extra)
    add_zeros(recording, recording, count=zeros)
    core = make_core()

    for start, end in [("00:35", "00:45"), ("00:45", "00:50")]:
        with pytest.raises(TibiusError, match="termina em 00:00:40"):
            core.prepare(recording, start=start, end=end)

    job = core.prepare(recording, start="00:00:30", end="00:00:40")
    core.run(job)
    assert "**00:00:37** fala número 1" in core.publish(job).read_text(encoding="utf-8")


def test_a_cut_that_stops_ffmpeg_from_seeking_leaves_the_rest_readable(
    make_core, tmp_path
):
    """This FLAC, cut inside a frame, refuses to seek to its last seconds."""
    whole = make_recording(
        tmp_path / "inteira.flac",
        seconds=60,
        beeps=[(20.2, 21), (37.1, 38), (52.1, 53), (58, 59)],
        codec="flac",
    )
    recording = cut_file(whole, tmp_path / "Sessão 13.flac", second=52.4, extra=3)
    core = make_core()

    with pytest.raises(TibiusError, match="termina em 00:00:52"):
        core.prepare(recording, start="00:00:45", end="00:00:55")

    job = core.prepare(recording, start="00:00:30", end="00:00:45")
    core.run(job)
    assert "**00:00:37** fala número 1" in core.publish(job).read_text(encoding="utf-8")


def test_zeros_left_at_the_end_of_a_file_do_not_make_it_unreadable(make_core, tmp_path):
    whole = make_recording(
        tmp_path / "inteira.ts", seconds=60, beeps=[(37.1, 38)], codec="aac"
    )
    recording = add_zeros(whole, tmp_path / "Sessão 13.ts", count=5000)
    core = make_core()

    with pytest.raises(TibiusError, match="termina em 00:01:00"):
        core.prepare(recording, start="00:00:50", end="00:01:01")

    job = core.prepare(recording, start="00:00:30", end="00:00:45")
    core.run(job)
    assert "**00:00:37** fala número 1" in core.publish(job).read_text(encoding="utf-8")


@pytest.mark.parametrize(
    ("name", "codec"), [("Sessão 13.ts", "aac"), ("Sessão 13.ogg", "libopus")]
)
def test_damage_near_the_end_does_not_hide_the_sound_after_it(
    make_core, tmp_path, name, codec
):
    """Reading stops at the damage, but what comes after can still be asked for."""
    whole = make_recording(
        tmp_path / f"inteira{Path(name).suffix}",
        seconds=60,
        beeps=[(58.1, 59)],
        codec=codec,
    )
    recording = add_zeros(whole, tmp_path / name, count=100_000, second=54)
    core = make_core()

    job = core.prepare(recording, start="00:00:57", end="00:01:00")
    core.run(job)
    assert "**00:00:58** fala número 1" in core.publish(job).read_text(encoding="utf-8")

    # an excerpt that needs the damaged part is still reported
    with pytest.raises(TibiusError, match="Não foi possível ler"):
        core.run(core.prepare(recording, start="00:00:50", end="00:01:00"))


def test_a_video_that_goes_on_without_sound_ends_with_the_sound(
    make_core, recording, tmp_path
):
    silent_end = copy_packets(
        recording, tmp_path / "sem_som_no_fim.mkv", drop=(40.5, 60)
    )

    with pytest.raises(TibiusError, match="áudio da gravação termina em 00:00:40"):
        make_core().prepare(silent_end, start="00:00:35", end="00:00:45")


def test_sound_that_ends_just_before_the_video_does_not_shorten_the_recording(
    make_core, recording, tmp_path
):
    """The player shows 00:01:00, so that is a fair end to ask for."""
    video = copy_packets(recording, tmp_path / "video.mkv", drop=(59.5, 61))
    core = make_core()

    job = core.prepare(video, start="00:00:30", end="00:01:00")
    core.run(job)

    assert "**00:00:37** fala número 1" in core.publish(job).read_text(encoding="utf-8")


def test_a_recording_that_does_not_start_at_zero_is_timed_from_its_start(
    make_core, tmp_path
):
    """Captures and cuts may keep the original clock; players show them from zero."""
    whole = make_recording(
        tmp_path / "inteira.mkv",
        seconds=60,
        beeps=[(37.1, 38), (41.9, 43)],
        codec="aac",
    )
    recording = copy_packets(whole, tmp_path / "corte.mkv", kind="audio", drop=(-1, 5))
    core = make_core()

    job = core.prepare(recording, start="00:00:30", end="00:00:45")
    core.run(job)
    text = core.publish(job).read_text(encoding="utf-8")

    assert "**00:00:32** fala número 1" in text
    assert "**00:00:36** fala número 2" in text
    with pytest.raises(TibiusError, match="00:00:54"):
        core.prepare(recording, start="00:00:30", end="00:00:56")


def test_a_missing_recording_is_named_in_the_refusal(make_core, tmp_path):
    with pytest.raises(TibiusError, match="Sessão 99.mp4"):
        make_core().prepare(tmp_path / "Sessão 99.mp4", start="00:00", end="00:10")


def test_a_file_that_is_not_media_is_refused(make_core, tmp_path):
    path = tmp_path / "notas.mp4"
    path.write_text("isto não é um vídeo", encoding="utf-8")

    with pytest.raises(TibiusError, match="notas.mp4"):
        make_core().prepare(path, start="00:00", end="00:10")


def test_a_video_without_sound_is_refused(make_core, recording, tmp_path):
    mute = copy_packets(recording, tmp_path / "mudo.mp4", kind="video")

    with pytest.raises(TibiusError, match="áudio.*Escolha outro"):
        make_core().prepare(mute, start="00:00", end="00:10")


@pytest.mark.parametrize("gap_start", [10, 20])
def test_an_excerpt_where_the_sound_is_missing_is_reported(
    make_core, tmp_path, gap_start
):
    whole = make_recording(
        tmp_path / "inteira.mkv", seconds=60, beeps=[(41.9, 43)], codec="aac"
    )
    recording = copy_packets(
        whole, tmp_path / "com_falha.mkv", kind="audio", drop=(gap_start, 50)
    )
    core = make_core()

    with pytest.raises(TibiusError, match="Não há áudio neste trecho.*Escolha outro"):
        core.run(core.prepare(recording, start="00:00:21", end="00:00:30"))
