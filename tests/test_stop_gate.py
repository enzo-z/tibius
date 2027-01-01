"""The Stop hook holds back the session that runs the factory, once per stop."""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

HOOK = Path(__file__).resolve().parents[1] / ".claude" / "hooks" / "portao_parada.py"
RELEASED, HELD = 0, 2


def stop(project: Path, hook_input: str) -> int:
    return subprocess.run(
        [sys.executable, str(HOOK)],
        input=hook_input,
        env={**os.environ, "CLAUDE_PROJECT_DIR": str(project)},
        capture_output=True,
        check=False,
        text=True,
        timeout=60,
    ).returncode


@pytest.fixture
def project(tmp_path: Path) -> Path:
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    (tmp_path / ".fabrica").mkdir()
    return tmp_path


@pytest.mark.parametrize(
    ("marker", "hook_input", "outcome"),
    [
        pytest.param(None, '{"session_id": "a"}', RELEASED, id="no run"),
        pytest.param("a\n", '{"session_id": "a"}', HELD, id="the run's own session"),
        pytest.param("a\n", '{"session_id": "b"}', RELEASED, id="another session"),
        # without knowing who owns the run, holding everyone is the safe side
        pytest.param("", '{"session_id": "b"}', HELD, id="marker without an owner"),
        pytest.param("a\n", "{}", HELD, id="session not given"),
        pytest.param("a\n", "not json", HELD, id="unreadable input"),
        pytest.param("a\n", "[]", HELD, id="input of another shape"),
    ],
)
def test_holds_only_the_session_that_owns_the_run(
    project: Path, marker: str | None, hook_input: str, outcome: int
):
    if marker is not None:
        (project / ".fabrica" / "em-execucao").write_text(marker, encoding="utf-8")

    assert stop(project, hook_input) == outcome


@pytest.mark.parametrize("marker", ["a", ""])
@pytest.mark.parametrize("uncommitted", [False, True])
def test_reminds_once_and_then_lets_the_session_stop(
    project: Path, marker: str, uncommitted: bool
):
    (project / ".fabrica" / "em-execucao").write_text(marker, encoding="utf-8")
    if uncommitted:
        (project / "draft.txt").write_text("half done", encoding="utf-8")

    first = json.dumps({"session_id": "a", "stop_hook_active": False})
    second = json.dumps({"session_id": "a", "stop_hook_active": True})

    assert stop(project, first) == HELD
    assert stop(project, second) == RELEASED


def test_another_session_is_released_even_with_uncommitted_work(project: Path):
    (project / ".fabrica" / "em-execucao").write_text("a", encoding="utf-8")
    (project / "draft.txt").write_text("half done", encoding="utf-8")

    assert stop(project, json.dumps({"session_id": "b"})) == RELEASED
    assert stop(project, json.dumps({"session_id": "a"})) == HELD
