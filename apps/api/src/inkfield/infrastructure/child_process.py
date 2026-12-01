"""Run a parser of untrusted files in a separate, short-lived process.

The process gets no settings or database credentials, its error output is discarded because it can
quote the document, and it has a time limit and a memory limit. It is not a sandbox: it can still
read what this user can read.
"""

import json
import logging
import os
import subprocess
import sys
import threading
import warnings
from collections.abc import Callable
from typing import Any

_TIMEOUT = "PARSER_TIMEOUT"
_MEMORY = "PARSER_MEMORY"
_GRACE = 2.0  # The parent stops a slow child first; the child's own deadline is the fallback.


class ParserFailed(Exception):
    """`reason` is "timed_out", "over_memory", "refused" or "crashed"."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


def _environment(timeout: float, memory: int) -> dict[str, str]:
    kept = {k: v for k, v in os.environ.items() if not k.upper().startswith(("INKFIELD_", "PG"))}
    return {**kept, _TIMEOUT: str(timeout), _MEMORY: str(memory)}


def run(program: list[str], *, timeout: float, memory: int) -> dict[str, Any]:
    """Run `python -I <program>` and return what its parser answered."""
    try:
        done = subprocess.run(  # noqa: S603 - fixed programs, server-chosen paths, no shell
            [sys.executable, "-I", *program],
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            timeout=timeout,
            check=True,
            env=_environment(timeout, memory),
            # Its own process group: Ctrl+C meant for us must not interrupt the reading and
            # make a good file look unreadable. The child's own deadline still applies.
            start_new_session=sys.platform != "win32",
            creationflags=getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0),
        )
        reply = json.loads(done.stdout)
    except subprocess.TimeoutExpired as error:
        raise ParserFailed("timed_out") from error
    except (subprocess.CalledProcessError, ValueError) as error:
        raise ParserFailed("crashed") from error
    if "failure" in reply:
        raise ParserFailed(reply["failure"])
    answer: dict[str, Any] = reply["answer"]
    return answer


def serve(parse: Callable[[], dict[str, Any]]) -> None:
    """The child's side. Call it before importing any parser library."""
    deadline = threading.Timer(float(os.environ[_TIMEOUT]) + _GRACE, os._exit, [3])
    deadline.daemon = True
    deadline.start()
    _limit_memory(int(os.environ[_MEMORY]))  # If this fails, nothing is parsed.
    warnings.simplefilter("ignore")
    logging.disable(logging.CRITICAL)
    try:
        reply: dict[str, Any] = {"answer": parse()}
    except MemoryError:
        reply = {"failure": "over_memory"}
    except ImportError:  # Our reader could not load, for example for lack of memory.
        reply = {"failure": "crashed"}
    except Exception:  # Hostile input can make a parser fail in any way.
        reply = {"failure": "refused"}
    sys.stdout.write(json.dumps(reply))


if sys.platform == "win32":
    import ctypes
    from ctypes import wintypes

    class _Basic(ctypes.Structure):
        _fields_ = [
            ("PerProcessUserTimeLimit", ctypes.c_int64),
            ("PerJobUserTimeLimit", ctypes.c_int64),
            ("LimitFlags", wintypes.DWORD),
            ("MinimumWorkingSetSize", ctypes.c_size_t),
            ("MaximumWorkingSetSize", ctypes.c_size_t),
            ("ActiveProcessLimit", wintypes.DWORD),
            ("Affinity", ctypes.c_size_t),
            ("PriorityClass", wintypes.DWORD),
            ("SchedulingClass", wintypes.DWORD),
        ]

    class _Extended(ctypes.Structure):
        _fields_ = [
            ("BasicLimitInformation", _Basic),
            ("IoInfo", ctypes.c_uint64 * 6),
            ("ProcessMemoryLimit", ctypes.c_size_t),
            ("JobMemoryLimit", ctypes.c_size_t),
            ("PeakProcessMemoryUsed", ctypes.c_size_t),
            ("PeakJobMemoryUsed", ctypes.c_size_t),
        ]

    _PROCESS_MEMORY = 0x100  # JOB_OBJECT_LIMIT_PROCESS_MEMORY
    _EXTENDED_LIMITS = 9  # JobObjectExtendedLimitInformation

    def _limit_memory(limit: int) -> None:
        """Put this process in a job object that caps the memory it can commit."""
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel.CreateJobObjectW.restype = wintypes.HANDLE
        kernel.CreateJobObjectW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR]
        kernel.SetInformationJobObject.argtypes = [
            wintypes.HANDLE,
            ctypes.c_int,
            ctypes.c_void_p,
            wintypes.DWORD,
        ]
        kernel.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
        kernel.GetCurrentProcess.restype = wintypes.HANDLE

        job = kernel.CreateJobObjectW(None, None)
        limits = _Extended()
        limits.BasicLimitInformation.LimitFlags = _PROCESS_MEMORY
        limits.ProcessMemoryLimit = limit
        if not (
            job
            and kernel.SetInformationJobObject(
                job, _EXTENDED_LIMITS, ctypes.byref(limits), ctypes.sizeof(limits)
            )
            and kernel.AssignProcessToJobObject(job, kernel.GetCurrentProcess())
        ):
            raise ctypes.WinError(ctypes.get_last_error())

else:
    import resource

    def _limit_memory(limit: int) -> None:
        resource.setrlimit(resource.RLIMIT_AS, (limit, limit))
