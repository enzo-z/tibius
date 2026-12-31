"""What the diarization engine says when it cannot get its model. Nothing is downloaded.

The library that downloads is the real one, talking to a local stand-in for the site. It
reads its settings when imported, so each case runs in a process of its own.
"""

import json
import os
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

MODEL = "pyannote/speaker-diarization-community-1"
TOKEN = "token-de-teste"
CODE = """
import sys
sys.modules["pyannote"] = None  # as where it was not installed
from pathlib import Path
from tibius.errors import TibiusError
from tibius.pyannote_engine import PyannoteDiarizer
try:
    PyannoteDiarizer().diarize(Path("audio.wav"), None)
except TibiusError as error:
    print(error)
"""


@pytest.fixture
def site():
    """Shows what the model has, as the real site does, and refuses to hand it over."""

    class Handler(BaseHTTPRequestHandler):
        status = 403

        def do_GET(self):
            requests.append(self.path)
            commit = "0" * 40
            if self.path.startswith(f"/api/models/{MODEL}/tree"):
                answer = [
                    {"type": "file", "path": "config.yaml", "size": 1, "oid": "1" * 40}
                ]
            elif self.path.startswith("/api/"):
                files = [{"rfilename": "config.yaml"}]
                answer = {"id": MODEL, "sha": commit, "siblings": files}
            else:
                answer = None
            body = json.dumps(answer).encode()
            self.send_response(self.status if answer is None else 200)
            if answer is None:
                self.send_header("X-Error-Code", "GatedRepo")
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(body)

        do_HEAD = do_GET

        def log_message(self, *_):
            pass

    requests = []
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    server.handler, server.requests = Handler, requests
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield server
    server.shutdown()
    server.server_close()


@pytest.fixture
def message(site, tmp_path):
    def run(token: str | None) -> str:
        environment = {
            name: value
            for name, value in os.environ.items()
            if not name.startswith(("HF_", "HUGGING"))
        } | {
            "HF_ENDPOINT": f"http://127.0.0.1:{site.server_port}",
            "HF_HOME": str(tmp_path / "cache"),
            "PYTHONUTF8": "1",
        }
        if token:
            environment["HF_TOKEN"] = token
        result = subprocess.run(
            [sys.executable, "-c", CODE],
            capture_output=True,
            env=environment,
            encoding="utf-8",
            check=True,
        )
        return result.stdout

    return run


def assert_tells_what_to_do(text):
    assert f"https://huggingface.co/{MODEL}" in text
    assert "aceite os termos" in text
    assert "https://huggingface.co/settings/tokens" in text
    assert "HF_TOKEN=" in text
    assert "uv run --env-file .env" in text


def test_without_a_token_the_steps_are_explained_and_nothing_is_requested(
    message, site
):
    text = message(token=None)

    assert "Falta o token do Hugging Face" in text
    assert_tells_what_to_do(text)
    assert site.requests == []


def test_terms_not_accepted_are_explained_without_showing_the_token(message, site):
    site.handler.status = 403

    text = message(TOKEN)

    assert "os termos não foram aceitos" in text
    assert_tells_what_to_do(text)
    assert TOKEN not in text


def test_a_token_that_is_not_valid_is_told_apart_from_the_terms(message, site):
    site.handler.status = 401

    text = message(TOKEN)

    assert "não reconheceu o token" in text
    assert_tells_what_to_do(text)
    assert TOKEN not in text


def test_a_site_out_of_reach_is_not_blamed_on_the_token(message, site):
    site.shutdown()
    site.server_close()

    text = message(TOKEN)

    assert "conexão com a internet" in text
    assert "aceite os termos" not in text


def test_a_missing_library_is_explained_with_the_command_that_installs_it(
    message, tmp_path
):
    folder = tmp_path / "cache" / "hub" / f"models--{MODEL.replace('/', '--')}"
    for path, content in {
        "refs/main": "0" * 40,
        f"snapshots/{'0' * 40}/config.yaml": "pipeline:",
    }.items():
        (folder / path).parent.mkdir(parents=True)
        (folder / path).write_text(content, encoding="utf-8")

    assert "uv sync --extra diarizacao" in message(token=None)
