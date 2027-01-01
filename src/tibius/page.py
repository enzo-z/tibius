"""The local page: a thin layer that shows the core and passes on what the user asks.

It answers only to this machine and only to itself. A site open in the same browser can
send requests here, so each one has to come from an address of the page, and everything
but the page itself needs a token that only the page knows.
"""

import json
import logging
import re
import secrets
import socket
import sys
import threading
from collections.abc import Callable
from http.client import HTTP_PORT
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from socketserver import TCPServer
from typing import Any

from tibius.choosing import Chooser, ask_windows
from tibius.core import (
    ASSEMBLY,
    CORRECTION,
    DIARIZATION,
    EXTRACTION,
    JUNCTION,
    TRANSCRIPTION,
    Core,
    Job,
)
from tibius.errors import TibiusError
from tibius.job_queue import DONE, FAILED, RUNNING, WAITING, Item, Queue
from tibius.participants import Participants
from tibius.recording import ExcerptError, format_timestamp
from tibius.session import Session, clean_name, parse_session_number, suggest_session

_logger = logging.getLogger(__name__)

_ADDRESS = "127.0.0.1"
_FILES = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/app.js": ("app.js", "text/javascript; charset=utf-8"),
    "/style.css": ("style.css", "text/css; charset=utf-8"),
}
_LARGEST_BODY = 1 << 20
_PATIENCE = 30  # seconds for a request to arrive whole
_HEADERS = {
    "Cache-Control": "no-store",
    "Content-Security-Policy": (
        "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; "
        "img-src 'self' data:; base-uri 'none'; form-action 'none'; "
        "frame-ancestors 'none'"
    ),
    "Cross-Origin-Opener-Policy": "same-origin",
    "Cross-Origin-Resource-Policy": "same-origin",
    "Referrer-Policy": "same-origin",
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
}
# In the order in which they happen: what each one does, and how it is told meanwhile.
_STAGES = {
    EXTRACTION: ("Extrair o áudio", "Extraindo o áudio"),
    TRANSCRIPTION: ("Transcrever o áudio", "Transcrevendo o áudio"),
    DIARIZATION: ("Separar as vozes", "Separando as vozes"),
    JUNCTION: ("Juntar o texto e as vozes", "Juntando o texto e as vozes"),
    CORRECTION: ("Corrigir os termos", "Corrigindo os termos"),
    ASSEMBLY: ("Montar o texto", "Montando o texto"),
}


class Page:
    """Serves the page from the moment it is created until it is closed.

    Without a `port`, Windows gives a free one.
    """

    def __init__(
        self,
        core: Core,
        queue: Queue,
        participants: Participants,
        ask: Callable[[], list[Path]] = ask_windows,
        port: int = 0,
    ):
        self.core = core
        self.queue = queue
        self.participants = participants
        self.chooser = Chooser(ask)
        self.token = secrets.token_urlsafe(32)
        try:
            self._server = _Server(self, port)
        except (OSError, OverflowError) as error:
            raise TibiusError(
                f"Não foi possível abrir a página na porta {port}. Escolha outra porta. "
                f"Detalhe: {error}"
            ) from error
        self._thread = threading.Thread(
            target=self._server.serve_forever, args=(0.05,), daemon=True
        )
        self._thread.start()

    @property
    def port(self) -> int:
        return self._server.server_address[1]

    @property
    def url(self) -> str:
        return f"http://{_ADDRESS}:{self.port}/"

    def close(self) -> None:
        self._server.shutdown()
        self._server.server_close()
        self._thread.join()


class _Server(ThreadingHTTPServer):
    daemon_threads = True
    # On Windows, reusing would let another program listen on the same port.
    allow_reuse_address = False

    def __init__(self, page: Page, port: int):
        self.page = page
        super().__init__((_ADDRESS, port), _Handler)

    def server_bind(self) -> None:
        self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        # not the one of HTTPServer, which looks the name of the machine up in the network
        TCPServer.server_bind(self)

    def handle_error(self, request: Any, client_address: Any) -> None:
        _logger.debug("A connection was lost", exc_info=sys.exception())


def own_hosts(port: int) -> tuple[str, ...]:
    """How a browser may name this page. It leaves out the port that is usual for HTTP."""
    names = (_ADDRESS, "localhost")
    usual = names if port == HTTP_PORT else ()
    return (*(f"{name}:{port}" for name in names), *usual)


class _WrongField(TibiusError):
    """What to correct is in one field of the request, which the page can point to."""

    def __init__(self, message: str, recording: int, side: str):
        super().__init__(message)
        self.field = {"recording": recording, "side": side}


class _Refused(Exception):
    """A request that the page itself never makes."""

    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status


class _Handler(BaseHTTPRequestHandler):
    server: _Server
    timeout = _PATIENCE

    def do_GET(self) -> None:
        self._answer(self._get)

    def do_POST(self) -> None:
        self._answer(self._post)

    def _answer(self, act: Callable[[], tuple[str, bytes]]) -> None:
        status, kind = 200, "application/json"
        try:
            kind, body = act()
        except _Refused as refusal:
            status, body = refusal.status, _json({"error": str(refusal)})
        except _WrongField as error:
            status, body = 422, _json({"error": str(error), "field": error.field})
        except TibiusError as error:
            status, body = 422, _json({"error": str(error)})
        except Exception as error:
            _logger.exception("Could not answer %s", self.path)
            message = (
                "Falha inesperada. Tente de novo; se continuar, feche a ferramenta e "
                f"abra-a de novo. Detalhe: {type(error).__name__}: {error}"
            )
            status, body = 500, _json({"error": message})
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        for name, value in _HEADERS.items():
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(body)

    def _get(self) -> tuple[str, bytes]:
        self._refuse_other_sites()
        page = self.server.page
        if self.path in _FILES:
            name, kind = _FILES[self.path]
            body = (Path(__file__).parent / "web" / name).read_bytes()
            return kind, body.replace(b"{{token}}", page.token.encode("ascii"))
        self._require_token()
        if self.path == "/api/state":
            return "application/json", _json(_state(page))
        if self.path == "/api/choice":
            return "application/json", _json(_choice(page))
        raise _Refused(404, "Este endereço não existe.")

    def _post(self) -> tuple[str, bytes]:
        body = self._read_body()
        self._refuse_other_sites()
        self._require_token()
        if self.headers.get_content_type() != "application/json":
            raise _Refused(415, "Este pedido não veio da página da ferramenta.")
        action = _ACTIONS.get(self.path)
        if action is None:
            raise _Refused(404, "Este endereço não existe.")
        try:
            content = json.loads(body)
        except ValueError as error:
            raise _Refused(400, "O pedido chegou incompleto.") from error
        answer = action(self.server.page, _Content(content))
        return "application/json", _json(answer or {})

    def _refuse_other_sites(self) -> None:
        hosts = self.headers.get_all("Host", [])
        # A site can make its own name lead to this machine, but not change what the
        # browser says the name is.
        known = len(hosts) == 1 and hosts[0] in own_hosts(self.server.page.port)
        origins = self.headers.get_all("Origin", [])
        own = known and all(origin == f"http://{hosts[0]}" for origin in origins)
        sent_by = self.headers.get("Sec-Fetch-Site", "none")
        if not own or sent_by not in ("none", "same-origin"):
            raise _Refused(403, "Só a página da ferramenta pode fazer isso.")

    def _require_token(self) -> None:
        given = self.headers.get("X-Tibius-Token", "").encode("utf-8", "replace")
        if not secrets.compare_digest(given, self.server.page.token.encode("ascii")):
            raise _Refused(
                403, "A ferramenta foi aberta de novo. Recarregue esta página."
            )

    def _read_body(self) -> bytes:
        size = self.headers.get("Content-Length", "")
        if not re.fullmatch("[0-9]{1,18}", size):
            raise _Refused(400, "O pedido chegou incompleto.")
        if int(size) > _LARGEST_BODY:
            raise _Refused(413, "O pedido é grande demais.")
        return self.rfile.read(int(size))

    def log_message(self, format: str, *args: Any) -> None:
        _logger.debug(format, *args)


class _Content:
    """What came in a request, each part with the type it has to have."""

    def __init__(self, content: Any):
        if type(content) is not dict:
            raise _Refused(400, "O pedido chegou incompleto.")
        self._content = content

    def get(self, name: str, kind: type) -> Any:
        value = self._content.get(name)
        if type(value) is not kind:
            raise _Refused(400, "O pedido chegou incompleto.")
        return value

    def texts(self, name: str) -> tuple[str, ...]:
        values = self.get(name, list)
        if any(type(value) is not str for value in values):
            raise _Refused(400, "O pedido chegou incompleto.")
        return tuple(values)


def _add_item(page: Page, content: _Content) -> dict[str, Any]:
    """The page chooses the id, so that sending again the same request is harmless."""
    item_id = content.get("id", str)
    if not re.fullmatch("[0-9a-f]{32}", item_id):
        raise _Refused(400, "O pedido chegou incompleto.")
    if any(item.id == item_id for item in page.queue.items):
        return {"id": item_id}
    recordings = [_Content(one) for one in content.get("recordings", list)]
    kept = page.participants.names  # maybe from before the present rules for names
    session = Session(
        parse_session_number(content.get("session", str)),
        *(
            tuple(name if name in kept else clean_name(name) for name in names)
            for names in map(content.texts, ("present", "absent", "guests"))
        ),
    )
    use_claude = content.get("use_claude", bool)
    jobs = [
        _prepare(page, recording, position, session)
        for position, recording in enumerate(recordings)
    ]
    return {"id": page.queue.add(jobs, session, use_claude, item_id).id}


def _prepare(page: Page, recording: _Content, position: int, session: Session) -> Job:
    path = Path(recording.get("path", str))
    start, end = (recording.get(side, str).strip() for side in ("start", "end"))
    try:
        return page.core.prepare(path, start or None, end or None, session.participants)
    except ExcerptError as error:
        raise _WrongField(f"{path.name}: {error}", position, error.side) from error
    except TibiusError as error:
        raise TibiusError(f"{path.name}: {error}") from error


def _add_participant(page: Page, content: _Content) -> dict[str, Any]:
    page.participants.add(content.get("name", str))
    return {"participants": page.participants.names}


def _remove_participant(page: Page, content: _Content) -> dict[str, Any]:
    page.participants.remove(content.get("name", str))
    return {"participants": page.participants.names}


def _suggest(page: Page, content: _Content) -> dict[str, Any]:
    suggestion = suggest_session(content.texts("names"))
    return {"number": suggestion.number, "found": suggestion.found}


_ACTIONS: dict[str, Callable[[Page, _Content], dict[str, Any] | None]] = {
    "/api/choice": lambda page, _: {"id": page.chooser.open().id},
    "/api/choice/give-up": lambda page, content: page.chooser.give_up(
        content.get("id", str)
    ),
    "/api/suggestion": _suggest,
    "/api/participants/add": _add_participant,
    "/api/participants/remove": _remove_participant,
    "/api/items": _add_item,
    "/api/items/move": lambda page, content: page.queue.move(
        content.get("id", str), content.get("position", int)
    ),
    "/api/items/cancel": lambda page, content: page.queue.cancel(
        content.get("id", str)
    ),
    "/api/items/retry": lambda page, content: page.queue.requeue(
        content.get("id", str)
    ),
    "/api/pause": lambda page, _: page.queue.pause(),
    "/api/resume": lambda page, _: page.queue.resume(),
}


def _state(page: Page) -> dict[str, Any]:
    paused, items = page.queue.paused, page.queue.items
    return {
        "paused": paused,
        "pausing": paused and any(item.state == RUNNING for item in items),
        "participants": page.participants.names,
        "items": [_describe(item) for item in items],
    }


def _choice(page: Page) -> dict[str, Any]:
    choice = page.chooser.choice
    if choice is None:
        raise _Refused(404, "Nenhuma escolha foi começada.")
    return {
        "id": choice.id,
        "open": choice.open,
        "reading": choice.reading,
        "error": choice.error,
        "recordings": [
            {
                "path": str(one.path),
                "name": one.path.name,
                "folder": str(one.path.parent),
                "duration": one.duration,
                "error": one.error,
            }
            for one in choice.recordings
        ],
    }


def _describe(item: Item) -> dict[str, Any]:
    return {
        "id": item.id,
        "session": item.session.number,
        "present": item.session.present,
        "absent": item.session.absent,
        "guests": item.session.guests,
        "use_claude": item.use_claude,
        "state": item.state,
        "status": _status(item),
        "error": item.error,
        "recordings": [
            {
                "name": job.recording.path.name,
                "folder": str(job.recording.path.parent),
                "excerpt": f"{format_timestamp(job.excerpt.start)} a "
                f"{format_timestamp(job.excerpt.end)}",
                "steps": _steps(item, position),
            }
            for position, job in enumerate(item.jobs)
        ],
    }


def _status(item: Item) -> str:
    """The stage and the recording. The engines do not tell how much is left."""
    if item.state == DONE:
        return "Transcrição pronta"
    where = ""
    if item.current is not None and len(item.jobs) > 1:
        where = f", gravação {item.current + 1} de {len(item.jobs)}"
    name, doing = _STAGES.get(item.stage, (None, "Começando"))
    if item.state == RUNNING:
        return doing + where
    if item.state == FAILED:
        return f"Falhou em “{name}”{where}" if name else f"Falhou ao começar{where}"
    if name:
        return f"Na espera. Recomeça em “{name}”{where}"
    return "Na espera"


def _steps(item: Item, position: int) -> list[dict[str, str]]:
    """What is done, in progress and missing in one of the recordings of the item."""
    stages = list(_STAGES)
    reached = 0  # how many stages are behind
    at_work = item.current == position and item.stage in stages
    if item.state == DONE or (item.current is not None and position < item.current):
        reached = len(stages)
    elif at_work:
        reached = stages.index(item.stage)
    states = ["done"] * reached + ["pending"] * (len(stages) - reached)
    if at_work:
        now = {RUNNING: "current", FAILED: "failed", WAITING: "stopped"}
        states[reached] = now[item.state]
        if item.state == RUNNING and item.stage == TRANSCRIPTION:
            # The core does both at once and tells only this one, so whether the voices
            # are done is not known here.
            states[stages.index(DIARIZATION)] = "alongside"
    return [
        {"name": _STAGES[stage][0], "state": state}
        for stage, state in zip(stages, states, strict=True)
    ]


def _json(content: dict[str, Any]) -> bytes:
    # escaped, because Windows accepts file names that UTF-8 cannot hold
    return json.dumps(content).encode("ascii")
