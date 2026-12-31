"""What the diarization engine says when it cannot get its model. Nothing is downloaded.

The library that downloads is the real one, talking to a local stand-in for the site. It
reads its settings when imported, so each case runs in a process of its own.
"""

import hashlib
import json
import os
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

FILES = [
    "config.yaml",
    "embedding/pytorch_model.bin",
    "plda/plda.npz",
    "plda/xvec_transform.npz",
    "segmentation/pytorch_model.bin",
]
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
    """Shows what the model has, as the real site does, and by default refuses the files."""

    class Handler(BaseHTTPRequestHandler):
        status = 403
        error_code = "GatedRepo"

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
            if answer is None and self.status == 200:
                self.send_header("X-Repo-Commit", commit)
                self.send_header(
                    "ETag", f'"{hashlib.sha1(self.path.encode()).hexdigest()}"'
                )
            elif answer is None:
                self.send_header("X-Error-Code", self.error_code)
                # a site or proxy may repeat what it received
                received = self.headers.get("Authorization", "")
                self.send_header("X-Error-Message", f"refused: {received}")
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
            timeout=60,
        )
        assert TOKEN not in result.stdout + result.stderr
        return result.stdout

    return run


@pytest.fixture
def snapshot(tmp_path):
    """The model as the library keeps it, whole but for the files left out."""

    def build(without: tuple[str, ...] = ()):
        cache = tmp_path / "cache" / "hub" / f"models--{MODEL.replace('/', '--')}"
        (cache / "refs").mkdir(parents=True)
        (cache / "refs" / "main").write_text("0" * 40, encoding="utf-8")
        folder = cache / "snapshots" / ("0" * 40)
        for name in set(FILES) - set(without):
            (folder / name).parent.mkdir(parents=True, exist_ok=True)
            (folder / name).write_text("conteúdo", encoding="utf-8")
        return folder

    return build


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


def test_a_token_that_is_not_valid_is_told_apart_from_the_terms(message, site):
    site.handler.status = 401

    text = message(TOKEN)

    assert "não reconheceu o token" in text
    assert_tells_what_to_do(text)


def test_a_site_out_of_reach_is_not_blamed_on_the_token(message, site):
    site.shutdown()
    site.server_close()

    text = message(TOKEN)

    assert "conexão com a internet" in text
    assert "aceite os termos" not in text


@pytest.mark.parametrize("around", ["{}\n", "{}\r\n", "  {} "])
def test_spaces_and_line_breaks_around_the_token_do_not_matter(message, site, around):
    """They come along when the token is read from a file, as in PowerShell."""
    site.handler.status = 403

    assert "os termos não foram aceitos" in message(around.format(TOKEN))


@pytest.mark.parametrize("token", ["token-de\nteste", "\ufefftoken-de-teste", "a b"])
def test_what_cannot_be_a_token_is_refused_without_being_shown_or_sent(
    message, site, token
):
    text = message(token)

    assert "O valor em HF_TOKEN não tem a forma de um token" in text
    assert_tells_what_to_do(text)
    assert "token-de" not in text
    assert site.requests == []


def test_an_error_that_repeats_the_token_is_shown_without_it(message, site):
    site.handler.status, site.handler.error_code = 418, "Teapot"

    text = message(TOKEN)  # which checks that the token is nowhere in the output

    assert "Não foi possível baixar o modelo" in text
    assert "refused: Bearer" in text


@pytest.mark.parametrize("missing", FILES)
def test_a_download_cut_short_is_completed(message, site, snapshot, missing):
    folder = snapshot(without=(missing,))
    site.handler.status = 200

    text = message(TOKEN)

    assert "uv sync --extra diarizacao" in text  # the next thing that is missing
    assert all((folder / name).is_file() for name in FILES)


def test_a_download_cut_short_still_needs_the_token_and_the_terms(
    message, site, snapshot
):
    snapshot(without=("plda/plda.npz",))
    site.handler.status = 403

    assert "Falta o token do Hugging Face" in message(token=None)
    assert "os termos não foram aceitos" in message(TOKEN)


def test_a_missing_library_is_explained_with_the_command_that_installs_it(
    message, site, snapshot
):
    snapshot()

    assert "uv sync --extra diarizacao" in message(token=None)
    assert site.requests == []  # what is in the cache is not asked for again
