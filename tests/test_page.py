"""The local page, over real HTTP. Only the engines and the file window are fake."""

import http.client
import json
import shutil
import socket
import threading
import uuid
from pathlib import Path

import pytest
from support import (
    ObservedTranscriber,
    ToneTranscriber,
    WindowsDouble,
    wait_until,
)

from tibius import audio, processes
from tibius.errors import TibiusError
from tibius.file_window import split_choice
from tibius.job_queue import Queue
from tibius.page import Page, own_hosts
from tibius.participants import Participants


class Browser:
    """Talks to the page as a browser tab opened on it does."""

    def __init__(self, page):
        self.page = page
        self.address = f"127.0.0.1:{page.port}"
        html = self.request("GET", "/")[1].decode("utf-8")
        self.token = html.split('name="token" content="')[1].split('"')[0]

    def request(self, method, path, body=None, headers=None):
        connection = http.client.HTTPConnection("127.0.0.1", self.page.port, timeout=40)
        try:
            connection.putrequest(method, path, skip_host=True)
            sent = {"Host": self.address} | (headers or {})
            if body is not None:
                sent.setdefault("Content-Length", str(len(body)))
            for name, value in sent.items():
                if value is not None:
                    connection.putheader(name, value)
            connection.endheaders(body)
            response = connection.getresponse()
            return response.status, response.read(), response.headers
        finally:
            connection.close()

    def call(self, path, content=None, **headers):
        """A request of the page itself: GET, or POST when there is content."""
        sent = {
            "X-Tibius-Token": self.token,
            "Origin": f"http://{self.address}",
            "Sec-Fetch-Site": "same-origin",
            "Content-Type": "application/json",
        } | {name.replace("_", "-"): value for name, value in headers.items()}
        body = None if content is None else json.dumps(content).encode("utf-8")
        method = "GET" if content is None else "POST"
        status, answer, _ = self.request(method, path, body, sent)
        return status, json.loads(answer)

    def do(self, path, **content):
        status, answer = self.call(path, content)
        assert status == 200, answer
        return answer

    @property
    def state(self):
        status, answer = self.call("/api/state")
        assert status == 200, answer
        return answer

    @property
    def item(self):
        [item] = self.state["items"]
        return item

    def choose(self):
        chosen = self.do("/api/choice")["id"]
        wait_until(lambda: not self.call("/api/choice")[1]["open"])
        answer = self.call("/api/choice")[1]
        assert answer["id"] == chosen
        return answer


class FileWindow:
    """Stands in for the window of Windows, which gives the files when let go."""

    def __init__(self):
        self.files = []
        self.failure = None
        self.closed = threading.Event()
        self.closed.set()
        self.opened = 0

    def __call__(self):
        self.opened += 1
        assert self.closed.wait(30)
        if self.failure:
            raise self.failure
        return self.files


@pytest.fixture
def window():
    window = FileWindow()
    yield window
    window.closed.set()


@pytest.fixture
def engine(tmp_path):
    return ObservedTranscriber(tmp_path / "motor.log", tmp_path / "segurar")


@pytest.fixture
def open_page(make_core, window):
    opened = []

    def build(transcriber=None):
        core = make_core(transcriber)
        queue = Queue(core)
        page = Page(core, queue, Participants(core.work_dir), window)
        opened.append((queue, page))
        return Browser(page)

    def close():
        while opened:
            queue, page = opened.pop()
            page.close()
            queue.close()

    build.close = close
    yield build
    close()


@pytest.fixture
def make_session(recording, tmp_path):
    def build(name: str) -> Path:
        folder = tmp_path / "outro disco"
        folder.mkdir(exist_ok=True)
        return Path(shutil.copy2(recording, folder / name))

    return build


def request_for(*recordings, **changes):
    return {
        "id": uuid.uuid4().hex,
        "recordings": [
            {"path": str(path), "start": "00:00:30", "end": "00:00:45"}
            for path in recordings
        ],
        "session": "37",
        "present": ["Ana"],
        "absent": [],
        "guests": [],
        "use_claude": True,
    } | changes


def test_a_transcription_is_prepared_and_followed_to_the_end(
    open_page, window, make_session, tmp_path
):
    browser = open_page()
    browser.do("/api/pause")
    parts = [make_session(f"Session-37_p{number}.mp4") for number in (10, 2)]
    for name in ("Ana", "Beto"):
        people = browser.do("/api/participants/add", name=name)["participants"]
    assert people == ["Ana", "Beto"]

    window.files = parts
    chosen = browser.choose()
    assert chosen["error"] is None
    assert [
        (one["name"], one["path"], one["duration"], one["error"])
        for one in chosen["recordings"]
    ] == [  # part 2 comes before part 10
        ("Session-37_p2.mp4", str(parts[1]), "00:01:00", None),
        ("Session-37_p10.mp4", str(parts[0]), "00:01:00", None),
    ]
    names = [one["name"] for one in chosen["recordings"]]
    suggestion = browser.do("/api/suggestion", names=names)
    assert suggestion == {"number": 37, "found": [37]}

    request = {
        "id": "0123456789abcdef" * 2,
        "recordings": [
            {"path": str(parts[1]), "start": "", "end": ""},
            {"path": str(parts[0]), "start": "00:30", "end": " "},
        ],
        "session": " 37 ",
        "present": ["Ana"],
        "absent": ["Beto"],
        "guests": [" Téo "],
        "use_claude": False,
    }
    added = browser.do("/api/items", **request)

    item = browser.item
    assert item["id"] == added["id"]
    assert (item["session"], item["state"], item["status"]) == (
        37,
        "waiting",
        "Na espera",
    )
    assert (item["present"], item["absent"], item["guests"], item["use_claude"]) == (
        ["Ana"],
        ["Beto"],
        ["Téo"],
        False,
    )
    folder = str(tmp_path / "outro disco")
    assert [
        (one["name"], one["folder"], one["excerpt"]) for one in item["recordings"]
    ] == [
        ("Session-37_p2.mp4", folder, "00:00:00 a 00:01:01"),
        ("Session-37_p10.mp4", folder, "00:00:30 a 00:01:01"),
    ]
    kept = json.loads((tmp_path / "trabalho" / "queue.json").read_text("utf-8"))
    [kept_item] = kept["items"]
    assert [one["participants"] for one in kept_item["recordings"]] == [2, 2]

    browser.do("/api/resume")
    wait_until(lambda: browser.item["state"] == "done")
    assert browser.item["status"] == "Transcrição pronta"
    # the recordings are where they were, and no copy of them was made
    assert sorted(tmp_path.rglob("Session-37_p*.mp4")) == sorted(
        [*parts, tmp_path / "Session-37_p1.mp4"]
    )


def test_the_page_tells_the_stage_and_the_recording_in_progress(
    open_page, engine, make_session
):
    browser = open_page(engine)
    engine.hold.touch()
    browser.do(
        "/api/items", **request_for(make_session("p1.mp4"), make_session("p2.mp4"))
    )

    wait_until(lambda: browser.item["status"].startswith("Transcrevendo"))

    item = browser.item
    assert item["status"] == "Transcrevendo o áudio, gravação 1 de 2"
    first, second = item["recordings"]
    assert [(step["name"], step["state"]) for step in first["steps"]] == [
        ("Extrair o áudio", "done"),
        ("Transcrever o áudio", "current"),
        ("Separar as vozes", "alongside"),  # it runs together, and is told only later
        ("Juntar o texto e as vozes", "pending"),
        ("Corrigir os termos", "pending"),
        ("Montar o texto", "pending"),
    ]
    assert {step["state"] for step in second["steps"]} == {"pending"}

    browser.do("/api/pause")
    assert browser.state["paused"] is True
    assert browser.state["pausing"] is False
    item = browser.item
    assert item["state"] == "waiting"
    assert item["status"] == (
        "Na espera. Recomeça em “Transcrever o áudio”, gravação 1 de 2"
    )
    steps = item["recordings"][0]["steps"]
    # nothing is under way any more, not even beside the transcription
    assert [step["state"] for step in steps] == ["done", "stopped"] + ["pending"] * 4
    engine.hold.unlink()
    browser.do("/api/resume")
    wait_until(lambda: browser.item["state"] == "done")


def test_a_failed_transcription_has_nothing_under_way_beside_it(
    open_page, make_session
):
    browser = open_page(ToneTranscriber(failure=TibiusError("sem memória")))
    browser.do("/api/items", **request_for(make_session("Session-37.mp4")))
    wait_until(lambda: browser.item["state"] == "failed")

    steps = browser.item["recordings"][0]["steps"]

    assert [step["state"] for step in steps] == ["done", "failed"] + ["pending"] * 4


def test_the_page_tells_when_the_work_has_not_stopped_yet(
    open_page, engine, make_session, monkeypatch
):
    windows = WindowsDouble()
    monkeypatch.setattr(processes, "_kernel32", windows)
    browser = open_page(engine)
    engine.hold.touch()
    browser.do("/api/items", **request_for(make_session("Session-37.mp4")))
    wait_until(lambda: browser.item["status"].startswith("Transcrevendo"))
    assert browser.state["pausing"] is False

    windows.stuck = True
    status, answer = browser.call("/api/pause", {})

    assert status == 422
    assert "não terminou" in answer["error"]
    state = browser.state
    assert (state["paused"], state["pausing"]) == (True, True)

    windows.stuck = False
    wait_until(lambda: not browser.state["pausing"])
    assert browser.state["paused"] is True


def test_items_are_moved_and_canceled(open_page, make_session):
    browser = open_page()
    browser.do("/api/pause")
    ids = [
        browser.do("/api/items", **request_for(make_session(f"{n}.mp4"), session=n))[
            "id"
        ]
        for n in ("1", "2", "3")
    ]

    browser.do("/api/items/move", id=ids[0], position=10**30)  # as far as it goes
    assert [item["session"] for item in browser.state["items"]] == [2, 3, 1]
    browser.do("/api/items/move", id=ids[0], position=-(10**30))
    browser.do("/api/items/move", id=ids[2], position=0)
    browser.do("/api/items/cancel", id=ids[0])

    assert [item["session"] for item in browser.state["items"]] == [3, 2]
    status, answer = browser.call("/api/items/cancel", {"id": ids[0]})
    assert (status, answer) == (422, {"error": "Este item não está mais na fila."})


def test_a_request_sent_again_gives_the_item_it_already_made(open_page, make_session):
    """As when the answer to the first one was lost on the way."""
    browser = open_page()
    browser.do("/api/pause")
    recording = make_session("Session-37.mp4")
    request = request_for(recording)
    first = browser.do("/api/items", **request)
    recording.unlink()  # what was accepted is not checked again

    again = browser.do("/api/items", **request)

    assert again == first
    assert [item["id"] for item in browser.state["items"]] == [first["id"]]


def test_the_same_recording_asked_in_another_request_is_another_item(
    open_page, make_session
):
    browser = open_page()
    browser.do("/api/pause")
    recording = make_session("Session-37.mp4")

    ids = [browser.do("/api/items", **request_for(recording))["id"] for _ in "12"]

    assert [item["id"] for item in browser.state["items"]] == ids
    assert len(set(ids)) == 2


def test_a_failure_is_told_in_portuguese_and_can_be_tried_again(
    open_page, make_session
):
    browser = open_page()
    browser.do("/api/pause")
    lost = make_session("Session-37.mp4")
    browser.do("/api/items", **request_for(lost))
    lost.rename(lost.with_name("fora.mp4"))
    browser.do("/api/resume")
    wait_until(lambda: browser.item["state"] == "failed")

    item = browser.item
    assert item["status"] == "Falhou em “Extrair o áudio”"
    assert f"Gravação não encontrada: {lost}" in item["error"]
    assert "disco está conectado" in item["error"]
    steps = item["recordings"][0]["steps"]
    assert [step["state"] for step in steps] == ["failed"] + ["pending"] * 5

    lost.with_name("fora.mp4").rename(lost)
    browser.do("/api/items/retry", id=item["id"])
    wait_until(lambda: browser.item["state"] == "done")
    assert browser.item["error"] is None


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"session": ""}, "Informe o número da sessão"),
        ({"session": "maio"}, "Número de sessão inválido"),
        ({"present": []}, "quem estava"),
        ({"guests": ["ana"]}, "mais de uma vez"),
        ({"guests": ["Ana\u200b"]}, "mais de uma vez"),
        ({"guests": ["\u3164"]}, "nome da pessoa"),
        ({"present": ["Ana", " "]}, "nome da pessoa"),
        ({"absent": ["Beto\0"]}, "não aparecem na tela"),
        ({"recordings": []}, "ao menos uma gravação"),
    ],
)
def test_a_request_that_makes_no_sense_is_refused_with_the_reason(
    open_page, make_session, changes, message
):
    browser = open_page()

    status, answer = browser.call(
        "/api/items", request_for(make_session("Session-37.mp4"), **changes)
    )

    assert status == 422
    assert message in answer["error"]
    assert browser.state["items"] == []


@pytest.mark.parametrize(
    ("start", "end", "message"),
    [
        ("meia hora", "", "Minutagem inválida"),
        ("00:45", "00:30", "precisa vir depois"),
        ("", "00:09:00", "termina em 00:01:00"),
    ],
)
def test_bad_timing_tells_which_recording_it_is_about(
    open_page, make_session, start, end, message
):
    browser = open_page()
    good, bad = make_session("boa.mp4"), make_session("ruim.mp4")
    request = request_for(good)
    request["recordings"].append({"path": str(bad), "start": start, "end": end})

    status, answer = browser.call("/api/items", request)

    assert status == 422
    assert answer["error"].startswith("ruim.mp4: ")
    assert message in answer["error"]
    assert browser.state["items"] == []


@pytest.mark.parametrize(
    ("start", "end", "side"),
    [
        ("meia hora", "", "start"),
        ("00:10", "99", "end"),
        ("00:45", "00:30", "end"),
        ("", "00:09:00", "end"),
        ("00:09:00", "", "start"),
    ],
)
def test_bad_timing_tells_which_field_to_correct(
    open_page, make_session, start, end, side
):
    browser = open_page()
    request = request_for(make_session("boa.mp4"))
    bad = make_session("ruim.mp4")
    request["recordings"].append({"path": str(bad), "start": start, "end": end})

    _, answer = browser.call("/api/items", request)

    assert answer["field"] == {"recording": 1, "side": side}


def test_a_recording_that_was_lost_is_not_blamed_on_the_timing(open_page, tmp_path):
    browser = open_page()

    _, answer = browser.call("/api/items", request_for(tmp_path / "sumiu.mp4"))

    assert "Gravação não encontrada" in answer["error"]
    assert "field" not in answer


def test_a_participant_kept_before_the_rules_for_names_can_still_be_present(
    open_page, make_session, tmp_path
):
    old = ["Ana\u200b", "?" * 90]
    file = tmp_path / "trabalho" / "participants.json"
    file.parent.mkdir()
    file.write_text(
        json.dumps({"format_version": 1, "participants": old}), encoding="utf-8"
    )
    browser = open_page()
    browser.do("/api/pause")
    assert browser.state["participants"] == old

    recording = make_session("Session-37.mp4")
    browser.do("/api/items", **request_for(recording, present=old[:1], absent=old[1:]))

    assert (browser.item["present"], browser.item["absent"]) == (old[:1], old[1:])


def test_the_file_window_holds_neither_the_page_nor_the_queue(
    open_page, window, make_session
):
    browser = open_page()
    window.closed.clear()
    first = browser.do("/api/choice")["id"]
    wait_until(lambda: window.opened == 1)

    # a second click, or a page that was reloaded, finds the window already open
    assert browser.do("/api/choice")["id"] == first
    browser.do("/api/items", **request_for(make_session("Session-37.mp4")))
    wait_until(lambda: browser.item["state"] == "done")
    assert browser.call("/api/choice")[1]["open"] is True

    window.files = [make_session("outra.mp4")]
    window.closed.set()
    wait_until(lambda: not browser.call("/api/choice")[1]["open"])
    [one] = browser.call("/api/choice")[1]["recordings"]
    assert one["name"] == "outra.mp4"
    assert window.opened == 1


def test_a_reading_that_does_not_end_is_given_up_from_the_page(
    open_page, window, make_session, monkeypatch
):
    release = threading.Event()
    monkeypatch.setattr(audio, "read_duration", lambda path: release.wait(30) and 1.0)
    browser = open_page()
    window.closed.clear()
    chosen = browser.do("/api/choice")["id"]
    assert browser.call("/api/choice")[1]["reading"] is False
    window.files = [make_session("presa.mp4")]
    window.closed.set()
    wait_until(lambda: browser.call("/api/choice")[1]["reading"])

    browser.do("/api/choice/give-up", id=chosen)

    answer = browser.call("/api/choice")[1]
    assert (answer["open"], answer["reading"]) == (False, False)
    assert "não terminou" in answer["recordings"][0]["error"]
    release.set()


def test_a_name_that_no_text_can_hold_does_not_take_the_choice_down(
    open_page, window, make_session
):
    browser = open_page()
    strange = make_session("Session-37.mp4")
    strange = strange.rename(strange.with_name("Session-\ud800.mp4"))
    window.files = [strange, make_session("boa.mp4")]

    good, bad = browser.choose()["recordings"]

    assert (good["name"], good["error"]) == ("boa.mp4", None)
    assert bad["path"] == str(strange)
    assert "Renomeie" in bad["error"]


def test_what_goes_wrong_in_the_file_window_is_told(open_page, window, make_session):
    browser = open_page()
    window.failure = TibiusError("A janela não abriu.")
    answer = browser.choose()
    assert (answer["error"], answer["recordings"]) == ("A janela não abriu.", [])

    window.failure = RuntimeError("boom")
    assert "RuntimeError: boom" in browser.choose()["error"]

    window.failure = None  # closed without choosing anything
    answer = browser.choose()
    assert (answer["error"], answer["recordings"]) == (None, [])

    text = make_session("lista.mp4")
    text.write_text("isto não é uma gravação", encoding="utf-8")
    window.files = [text, make_session("boa.mp4")]
    good, bad = browser.choose()["recordings"]
    assert (good["name"], good["error"]) == ("boa.mp4", None)
    assert bad["name"] == "lista.mp4"
    assert bad["duration"] is None
    assert str(text) in bad["error"]


@pytest.mark.parametrize(
    ("answer", "paths"),
    [
        ("D:\\Exandria\\Sessão 1.mp4\0\0lixo", ["D:\\Exandria\\Sessão 1.mp4"]),
        (
            "D:\\Exandria\0p1.mp4\0p2.mp4\0\0",
            [r"D:\Exandria\p1.mp4", r"D:\Exandria\p2.mp4"],
        ),
        ("D:\\\0p1.mp4\0p2.mp4\0\0", [r"D:\p1.mp4", r"D:\p2.mp4"]),
    ],
)
def test_the_answer_of_windows_becomes_whole_paths(answer, paths):
    assert split_choice(answer) == paths


def test_participants_and_guests_are_kept_apart(open_page, make_session):
    browser = open_page()
    assert browser.state["participants"] == []
    browser.do("/api/participants/add", name="Ana")
    browser.do("/api/participants/add", name="Beto")
    status, answer = browser.call("/api/participants/add", {"name": "ana"})
    assert status == 422
    assert "já está entre" in answer["error"]
    browser.do("/api/participants/remove", name="Beto")
    browser.do(
        "/api/items", **request_for(make_session("Session-37.mp4"), guests=["Téo"])
    )
    open_page.close()

    assert open_page().state["participants"] == ["Ana"]


# What a browser does on behalf of another site, and what it lets that site see.


@pytest.mark.parametrize(
    "headers",
    [
        {"Host": "malvado.example"},  # a name that was made to point to this machine
        {"Host": "malvado.example:{port}"},
        {"Host": "127.0.0.1:1"},
        {"Host": None},
        {"Origin": "https://malvado.example"},
        {"Origin": "http://127.0.0.1:1"},  # another tool of this machine
        {"Origin": "null"},
        {"Sec_Fetch_Site": "cross-site"},
        {"Sec_Fetch_Site": "same-site"},
        {"X_Tibius_Token": None},
        {"X_Tibius_Token": ""},
        {"X_Tibius_Token": "0" * 43},
        {"X_Tibius_Token": "não"},
        {"Content_Type": "text/plain"},  # what a form of another site can send
    ],
)
def test_another_site_can_neither_act_nor_read(open_page, make_session, headers):
    browser = open_page()
    browser.do("/api/pause")
    browser.do(
        "/api/items", **request_for(make_session("segredo.mp4"), present=["Ana"])
    )
    port = browser.page.port
    headers = {
        name: value and value.format(port=port).encode("utf-8").decode("latin-1")
        for name, value in headers.items()
    }

    status, answer = browser.call("/api/resume", {}, **headers)
    assert status in (403, 415)
    assert set(answer) == {"error"}
    assert browser.state["paused"] is True

    if "Content_Type" not in headers:
        status, answer = browser.call("/api/state", **headers)
        assert status == 403
        assert "segredo" not in json.dumps(answer)


def test_the_token_is_not_given_to_another_site_and_changes_each_time(open_page):
    browser = open_page()
    for headers in (
        {"Host": f"malvado.example:{browser.page.port}"},
        {"Origin": "https://malvado.example"},
        {"Sec-Fetch-Site": "cross-site"},
    ):
        status, body, _ = browser.request("GET", "/", headers=headers)
        assert status == 403
        assert browser.token.encode() not in body

    open_page.close()
    assert open_page().token != browser.token


def test_no_answer_allows_another_origin_or_a_frame(open_page):
    browser = open_page()
    origin = {"Origin": "https://malvado.example"}
    preflight = origin | {
        "Access-Control-Request-Method": "POST",
        "Access-Control-Request-Headers": "x-tibius-token",
    }
    for method, path, headers in (
        ("GET", "/", {}),
        ("GET", "/app.js", {}),
        ("GET", "/api/state", origin),
        ("OPTIONS", "/api/pause", preflight),
    ):
        status, _, answered = browser.request(method, path, headers=headers)
        allowed = [name for name in answered if name.lower().startswith("access-")]
        assert allowed == []
        if method == "OPTIONS":
            assert status >= 400
        else:
            policy = answered["Content-Security-Policy"]
            assert "frame-ancestors 'none'" in policy
            assert "default-src 'none'" in policy
            assert answered["Cross-Origin-Resource-Policy"] == "same-origin"


def test_the_page_listens_only_on_this_machine(open_page):
    browser = open_page()
    others = {
        address[4][0]
        for address in socket.getaddrinfo(socket.gethostname(), browser.page.port)
    } - {"127.0.0.1", "::1"}

    assert browser.page.url == f"http://127.0.0.1:{browser.page.port}/"
    for address in others:
        connection = http.client.HTTPConnection(address, browser.page.port, timeout=3)
        with pytest.raises(OSError):
            connection.request("GET", "/")


@pytest.mark.parametrize(
    ("path", "body", "status"),
    [
        ("/api/items", b"{", 400),
        ("/api/items", b"[]", 400),
        ("/api/items", b"{}", 400),
        (
            "/api/items",
            json.dumps(request_for("p1.mp4", id="../x")).encode(),
            400,
        ),
        ("/api/items/move", b'{"id": "a", "position": "0"}', 400),
        ("/api/suggestion", b'{"names": [1]}', 400),
        ("/api/nada", b"{}", 404),
        ("/../pyproject.toml", None, 404),
        ("/%2e%2e/page.py", None, 404),
    ],
)
def test_what_the_page_never_sends_is_refused(open_page, path, body, status):
    browser = open_page()
    headers = {
        "X-Tibius-Token": browser.token,
        "Content-Type": "application/json",
    }

    answered, text, _ = browser.request(
        "GET" if body is None else "POST", path, body, headers
    )

    assert answered == status
    assert set(json.loads(text)) == {"error"}


def test_a_body_too_large_or_without_a_size_is_refused(open_page):
    browser = open_page()
    headers = {"X-Tibius-Token": browser.token, "Content-Type": "application/json"}
    for size in (str(10**12), None, "-1", "muito"):
        sent = headers if size is None else headers | {"Content-Length": size}
        status, _, _ = browser.request("POST", "/api/pause", headers=sent)
        assert status in (400, 413)
    assert browser.state["paused"] is False


def test_an_unexpected_failure_is_explained_and_the_page_goes_on(
    open_page, monkeypatch
):
    browser = open_page()
    with monkeypatch.context() as patch:
        patch.setattr(Queue, "resume", lambda queue: 1 / 0)
        status, answer = browser.call("/api/resume", {})

    assert status == 500
    assert "ZeroDivisionError" in answer["error"]
    assert "Tente de novo" in answer["error"]
    assert browser.state["items"] == []


def test_every_file_of_the_page_is_served_from_this_machine(open_page):
    browser = open_page()

    status, body, headers = browser.request("GET", "/")
    html = body.decode("utf-8")
    assert status == 200
    assert headers["Content-Type"] == "text/html; charset=utf-8"
    linked = {
        part.split('"')[0]
        for mark in ('src="', 'href="')
        for part in html.split(mark)[1:]
    }
    files = {address for address in linked if not address.startswith(("#", "data:"))}
    assert files == {"/app.js", "/style.css"}
    for name, kind in (("/app.js", "text/javascript"), ("/style.css", "text/css")):
        status, body, headers = browser.request("GET", name)
        assert (status, headers["Content-Type"]) == (200, f"{kind}; charset=utf-8")
        assert body


def test_the_browser_leaves_the_usual_port_out_of_the_address():
    assert set(own_hosts(8765)) == {"127.0.0.1:8765", "localhost:8765"}
    assert {"127.0.0.1", "localhost"} <= set(own_hosts(80))


def test_two_pages_do_not_share_a_port(open_page, make_core, window):
    browser = open_page()

    with pytest.raises(TibiusError, match="porta"):
        Page(browser.page.core, None, None, window, port=browser.page.port)


def test_an_engine_error_with_markup_goes_as_data_that_no_browser_shows_as_a_page(
    open_page, make_session
):
    browser = open_page(ToneTranscriber(failure=TibiusError("<img src=x>")))
    browser.do("/api/items", **request_for(make_session("Session-37.mp4")))
    wait_until(lambda: browser.item["state"] == "failed")

    _, _, headers = browser.request(
        "GET", "/api/state", headers={"X-Tibius-Token": browser.token}
    )

    assert browser.item["error"] == "<img src=x>"
    assert headers["Content-Type"] == "application/json"
    assert headers["X-Content-Type-Options"] == "nosniff"
