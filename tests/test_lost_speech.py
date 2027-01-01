"""The rule by which every engine tells lost speech from silence."""

import pytest

from tibius.engines import Segment, with_lost_speech


def lost(start: float, end: float) -> Segment:
    return Segment(start, end, "")


@pytest.mark.parametrize(
    ("heard", "speech", "expected"),
    [
        pytest.param([], [], [], id="silence"),
        pytest.param([], [(10, 14)], [lost(10, 14)], id="nothing understood"),
        pytest.param(
            [Segment(10, 14, "Olá, tudo bem?")],
            [(9.5, 14.6)],
            [Segment(10, 14, "Olá, tudo bem?")],
            id="text a little shorter than the speech",
        ),
        pytest.param(
            [
                Segment(0, 5, "O que veio antes."),
                Segment(12, 20, "O que veio logo depois."),
            ],
            [(0, 20)],
            [
                Segment(0, 5, "O que veio antes."),
                lost(5, 12),
                Segment(12, 20, "O que veio logo depois."),
            ],
            id="hole between two texts",
        ),
        pytest.param(
            [
                Segment(0, 5, "O que veio antes."),
                Segment(30, 35, "O que veio logo depois."),
            ],
            [(0, 5), (8, 11), (12, 16), (30, 35)],
            [
                Segment(0, 5, "O que veio antes."),
                lost(8, 16),
                Segment(30, 35, "O que veio logo depois."),
            ],
            id="neighbouring losses become one mark",
        ),
        pytest.param(
            [],
            [(10, 14), (17, 20), (600, 604)],
            [lost(10, 14), lost(17, 20), lost(600, 604)],
            id="silence between two losses is not marked",
        ),
        pytest.param(
            [Segment(20, 22, "No meio.")],
            [(10, 14), (20, 22), (30, 34)],
            [lost(10, 14), Segment(20, 22, "No meio."), lost(30, 34)],
            id="text between two losses keeps them apart",
        ),
        pytest.param(
            [Segment(0, 9, "Um texto que dura nove segundos."), Segment(4, 6, "Oi.")],
            [(0, 9)],
            [Segment(0, 9, "Um texto que dura nove segundos."), Segment(4, 6, "Oi.")],
            id="overlapping texts",
        ),
        pytest.param(
            [Segment(0, 30, "Só isto."), Segment(30, 32, "E depois.")],
            [(0, 32)],
            [Segment(0, 4, "Só isto."), lost(4, 30), Segment(30, 32, "E depois.")],
            id="two words cannot take thirty seconds of speech",
        ),
        pytest.param(
            [Segment(0, 30, "Só isto.")],
            [(0, 2), (29, 30)],
            [Segment(0, 30, "Só isto.")],
            id="but they can have a long silence between them",
        ),
    ],
)
def test_only_speech_without_text_is_marked(heard, speech, expected):
    assert with_lost_speech(heard, speech) == expected
