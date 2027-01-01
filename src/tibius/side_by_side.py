"""Doing two long things at the same time."""

import threading
from collections.abc import Callable
from types import TracebackType


class _Outcome:
    """Holds the error raised within it, to be raised where it can be handled."""

    error: BaseException | None = None

    def __enter__(self) -> None:
        pass

    def __exit__(
        self,
        kind: type[BaseException] | None,
        error: BaseException | None,
        trace: TracebackType | None,
    ) -> bool:
        self.error = error
        return True


def run_side_by_side[T](
    main: Callable[[], None], other: Callable[[], T], keep: Callable[[T], None]
) -> None:
    """Run `main` here and `other` in another thread, and `keep` the result of `other`.

    The result is kept as soon as it is ready, so that an interruption later on does not
    lose it. If `main` fails or is interrupted, `other` is abandoned: this returns at
    once, and nothing is kept from then on. If `other` fails, `main` still finishes. If
    both fail, both errors are raised in an ExceptionGroup, that of `main` first.
    """
    lock = threading.Lock()
    abandoned = False
    outcome = _Outcome()

    def work() -> None:
        with outcome:
            result = other()
            with lock:
                if not abandoned:
                    keep(result)

    # daemon, so that an abandoned engine does not hold the end of the program
    thread = threading.Thread(target=work, daemon=True)
    thread.start()
    try:
        main()
        while thread.is_alive():
            thread.join(0.2)  # on Windows, Ctrl+C only gets through between waits
    except BaseException as error:
        with lock:
            abandoned = True
        if isinstance(error, Exception) and isinstance(outcome.error, Exception):
            raise ExceptionGroup("both failed", [error, outcome.error]) from None
        raise
    if outcome.error:
        raise outcome.error
