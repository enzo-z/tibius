"""Groups of Windows processes that end together.

A job object holds a process and everything it launches. Closing the last handle to it
ends them all, and Windows closes the handles of a tool that dies, however it dies.
"""

import ctypes
import time
from ctypes import wintypes

from tibius.errors import TibiusError

_kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
_kernel32.CreateJobObjectW.restype = wintypes.HANDLE
_kernel32.OpenProcess.restype = wintypes.HANDLE
_user32 = ctypes.WinDLL("user32")

_PROCESS_TERMINATE = 0x0001
_PROCESS_SET_QUOTA = 0x0100
_SYNCHRONIZE = 0x00100000
_PROCESS_LIST = 3
_EXTENDED_LIMITS = 9
_KILL_ON_JOB_CLOSE = 0x2000
_SM_SHUTTINGDOWN = 0x2000
# Programs that use the GPU may take a moment to end while the driver frees its memory.
_PATIENCE = 15.0


class _BasicLimits(ctypes.Structure):
    _fields_ = [
        ("PerProcessUserTimeLimit", wintypes.LARGE_INTEGER),
        ("PerJobUserTimeLimit", wintypes.LARGE_INTEGER),
        ("LimitFlags", wintypes.DWORD),
        ("MinimumWorkingSetSize", ctypes.c_size_t),
        ("MaximumWorkingSetSize", ctypes.c_size_t),
        ("ActiveProcessLimit", wintypes.DWORD),
        ("Affinity", ctypes.c_size_t),
        ("PriorityClass", wintypes.DWORD),
        ("SchedulingClass", wintypes.DWORD),
    ]


class _ExtendedLimits(ctypes.Structure):
    _fields_ = [
        ("BasicLimitInformation", _BasicLimits),
        ("IoInfo", ctypes.c_ulonglong * 6),
        ("ProcessMemoryLimit", ctypes.c_size_t),
        ("JobMemoryLimit", ctypes.c_size_t),
        ("PeakProcessMemoryUsed", ctypes.c_size_t),
        ("PeakJobMemoryUsed", ctypes.c_size_t),
    ]


class _ProcessList(ctypes.Structure):
    _fields_ = [
        ("NumberOfAssignedProcesses", wintypes.DWORD),
        ("NumberOfProcessIdsInList", wintypes.DWORD),
        # far more than an engine launches
        ("ProcessIdList", ctypes.c_size_t * 1024),
    ]


class ProcessGroup:
    def __init__(self):
        self._handle = wintypes.HANDLE(_checked(_kernel32.CreateJobObjectW(None, None)))
        limits = _ExtendedLimits()
        limits.BasicLimitInformation.LimitFlags = _KILL_ON_JOB_CLOSE
        _checked(
            _kernel32.SetInformationJobObject(
                self._handle,
                _EXTENDED_LIMITS,
                ctypes.byref(limits),
                ctypes.sizeof(limits),
            )
        )

    def add(self, process_id: int) -> None:
        """Include a process and whatever it launches from now on."""
        access = _PROCESS_TERMINATE | _PROCESS_SET_QUOTA
        process = wintypes.HANDLE(
            _checked(_kernel32.OpenProcess(access, False, process_id))
        )
        try:
            _checked(_kernel32.AssignProcessToJobObject(self._handle, process))
        finally:
            _kernel32.CloseHandle(process)

    def end(self) -> None:
        """End every process of the group; when this returns, none is left."""
        if self._handle is None:
            return
        # The group counts as empty before its processes have let go of their memory, so
        # each one is waited for. They are found first: ended ones leave the list.
        processes = self._open_processes()
        try:
            _checked(_kernel32.TerminateJobObject(self._handle, 1))
            limit = time.monotonic() + _PATIENCE
            for process in processes:
                left = max(0, int((limit - time.monotonic()) * 1000))
                if _kernel32.WaitForSingleObject(process, left) != 0:
                    raise TibiusError(
                        "Um processo da transcrição não terminou, e a placa de vídeo "
                        "pode continuar ocupada. Se continuar assim, reinicie o "
                        "computador."
                    )
        finally:
            for process in processes:
                _kernel32.CloseHandle(process)
        _kernel32.CloseHandle(self._handle)
        self._handle = None

    def _open_processes(self) -> list[wintypes.HANDLE]:
        found = _ProcessList()
        _checked(
            _kernel32.QueryInformationJobObject(
                self._handle,
                _PROCESS_LIST,
                ctypes.byref(found),
                ctypes.sizeof(found),
                None,
            )
        )
        handles = (
            _kernel32.OpenProcess(_SYNCHRONIZE, False, process_id)
            for process_id in found.ProcessIdList[: found.NumberOfProcessIdsInList]
        )
        return [wintypes.HANDLE(handle) for handle in handles if handle]


def shutting_down() -> bool:
    """Whether Windows is ending the session, and with it every process."""
    return bool(_user32.GetSystemMetrics(_SM_SHUTTINGDOWN))


def _checked(result: int | None) -> int:
    if not result:
        raise ctypes.WinError(ctypes.get_last_error())
    return result
