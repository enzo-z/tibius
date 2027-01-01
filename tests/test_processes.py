"""Groups of processes, with real ones. Only the moment of each Windows call is forced."""

import subprocess
import sys
import threading

import pytest
from support import WindowsDouble, is_running

from tibius import processes
from tibius.processes import ProcessGroup


@pytest.fixture
def program():
    process = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(600)"])
    yield process
    process.kill()
    process.wait()


def test_two_threads_can_end_the_same_group(program, monkeypatch):
    group = ProcessGroup()
    group.add(program.pid)
    failures = []

    def end():
        try:
            group.end()
        except OSError as error:
            failures.append(error)

    first, second = threading.Thread(target=end), threading.Thread(target=end)
    first_is_ending, second_is_ending = threading.Event(), threading.Event()

    class Overlapping(WindowsDouble):
        def TerminateJobObject(self, *arguments):
            if threading.current_thread() is first:
                first_is_ending.set()
                second_is_ending.wait(0.3)  # in vain when the second waits its turn
            else:
                second_is_ending.set()
                first.join()  # the worst moment: the first has closed everything
            return self._real.TerminateJobObject(*arguments)

    monkeypatch.setattr(processes, "_kernel32", Overlapping())
    first.start()
    assert first_is_ending.wait(10)
    second.start()
    first.join()
    second.join()

    assert failures == []
    assert not is_running(program.pid)


def test_a_group_that_cannot_be_set_up_lets_go_of_what_it_took(monkeypatch):
    class Refusing(WindowsDouble):
        def SetInformationJobObject(self, *arguments):
            return 0

    windows = Refusing()
    monkeypatch.setattr(processes, "_kernel32", windows)

    with pytest.raises(OSError):
        ProcessGroup()

    assert windows.open_groups == set()
