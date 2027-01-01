"""The command that opens the page, as a program of its own. No model is loaded."""

import json
import os
import signal
import subprocess
import sys
import urllib.request

import pytest

OPEN = """
import sys
from pathlib import Path
from tibius.page_command import main
sys.exit(main(sys.argv[2:], Path(sys.argv[1])))
"""


@pytest.fixture
def start(tmp_path, vault, real_vault):
    config = tmp_path / "config.json"
    config.write_text(json.dumps({"vault_real": str(real_vault)}), encoding="utf-8")
    started = []

    def build(*options, work=tmp_path / "trabalho", vault=vault):
        command = [sys.executable, "-c", OPEN, str(config), "--sem-navegador"]
        command += ["--vault", str(vault), "--trabalho", str(work), *options]
        process = subprocess.Popen(
            command,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env=os.environ | {"PYTHONIOENCODING": "utf-8"},
            encoding="utf-8",
            # a Ctrl+Break for it alone
            creationflags=subprocess.CREATE_NEW_PROCESS_GROUP,
        )
        started.append(process)
        return process

    yield build
    for process in started:
        process.kill()
        process.communicate()


def test_the_command_opens_the_page_and_closes_it_when_interrupted(start):
    process = start()
    address = next(
        line.split()[-1] for line in process.stdout if "http://127.0.0.1:" in line
    )
    with urllib.request.urlopen(address, timeout=10) as answer:
        assert "<title>Transcrições" in answer.read().decode("utf-8")

    second = start()
    _, message = second.communicate(timeout=60)
    assert second.returncode == 1
    assert "já está aberta" in message

    process.send_signal(signal.CTRL_BREAK_EVENT)
    said, message = process.communicate(timeout=60)
    assert (process.returncode, message) == (0, "")
    assert "A fila continua de onde parou" in said


def test_the_page_does_not_work_in_the_real_vault(start, real_vault):
    before = sorted(real_vault.rglob("*"))

    for folders in ({"vault": real_vault}, {"work": real_vault}):
        process = start(**folders)
        _, message = process.communicate(timeout=60)
        assert process.returncode == 1
        assert "vault real" in message

    assert sorted(real_vault.rglob("*")) == before
