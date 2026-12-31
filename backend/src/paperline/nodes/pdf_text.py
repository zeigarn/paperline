"""Reads the text of a PDF file. Runs in its own process, because the file is untrusted.

The process gets no secrets in its environment and has limits for memory, processor time and the
size of files. If the parser hangs or crashes, only this process is affected.

It is **not a complete sandbox**. It runs as the same user as the worker, so it can open the files
that the worker can open, and it can use the network.
"""

import json
import os
import sys
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import NoReturn

# The parent recognises these. All other codes mean that the process has crashed.
TOO_MUCH_MEMORY, NO_LIMITS = 71, 72
CHECK_SECONDS = 0.02


def limit_resources(seconds: int, memory: int) -> None:
    """Raises if one of the limits cannot be set. Then nothing may be read."""
    _watch_memory(memory)
    if sys.platform == "win32":  # the parent ends the process in time
        return
    import resource

    # One second between the two values: the first one ends the process with a signal of its own.
    _lower(resource.RLIMIT_CPU, seconds, seconds + 1)
    _lower(resource.RLIMIT_FSIZE, 0, 0)
    if sys.platform != "darwin":
        # macOS refuses every value for the address space, because a process there has reserved more
        # than that from the beginning. The watching thread is the limit for macOS and Windows.
        _lower(resource.RLIMIT_AS, memory, memory)


def _lower(kind: int, soft: int, hard: int) -> None:
    """The system of the operator can have set a lower limit already. Nobody may raise that one."""
    if sys.platform == "win32":
        return
    import resource

    # Both can be set: the first one is effective now, the second one is the most that is allowed.
    current_soft, current_hard = resource.getrlimit(kind)
    if current_hard != resource.RLIM_INFINITY:
        hard = min(hard, current_hard)
    if current_soft != resource.RLIM_INFINITY:
        soft = min(soft, current_soft)
    resource.setrlimit(kind, (min(soft, hard), hard))


def _watch_memory(most: int) -> None:
    """Ends the process when it has used more. Works on every system, some milliseconds late."""
    used = _peak_memory()
    used()  # raises now if this system cannot tell it, not later in the thread

    def watch() -> None:
        while used() <= most:
            time.sleep(CHECK_SECONDS)
        os._exit(TOO_MUCH_MEMORY)

    threading.Thread(target=watch, name="memory", daemon=True).start()


def _peak_memory() -> Callable[[], int]:
    if sys.platform != "win32":
        import resource

        unit = 1 if sys.platform == "darwin" else 1024
        return lambda: resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * unit

    import ctypes
    from ctypes import wintypes

    sizes = ("peak_set", "set", "peak_paged", "paged", "peak_other", "other", "commit", "peak")

    class Counters(ctypes.Structure):
        _fields_ = [
            ("size", wintypes.DWORD),
            ("faults", wintypes.DWORD),
            *((name, ctypes.c_size_t) for name in sizes),
        ]

    ask = ctypes.WinDLL("kernel32", use_last_error=True).K32GetProcessMemoryInfo
    ask.argtypes = [wintypes.HANDLE, ctypes.POINTER(Counters), wintypes.DWORD]
    this_process = wintypes.HANDLE(-1)

    def peak() -> int:
        counters = Counters()
        counters.size = ctypes.sizeof(counters)
        if not ask(this_process, ctypes.byref(counters), counters.size):
            raise OSError(ctypes.get_last_error(), "The memory of this process is not known.")
        return int(counters.peak)

    return peak


def stop(code: str, detail: str = "") -> NoReturn:
    """`detail` is only the name of an error class. A message could repeat text of the document."""
    print(json.dumps({"error": code, "detail": detail}))
    sys.exit(0)


def read(path: Path, most_pages: int, most_characters: int) -> dict[str, object]:
    from pypdf import PdfReader
    from pypdf.errors import LimitReachedError, PyPdfError

    try:
        reader = PdfReader(path)
        if reader.is_encrypted:
            stop("ENCRYPTED_PDF")
        count = len(reader.pages)
        if count > most_pages:
            stop("TOO_MANY_PAGES")
        pages: list[str] = []
        length = 0
        for page in reader.pages:
            text = page.extract_text()
            length += len(text)
            if length > most_characters:
                stop("TEXT_TOO_LONG")
            pages.append(text)
    except MemoryError:
        raise
    except LimitReachedError as error:  # the parser has limits of its own
        stop("PDF_TOO_DEMANDING", type(error).__name__)
    except PyPdfError as error:
        stop("DAMAGED_PDF", type(error).__name__)
    except (Exception, RecursionError) as error:
        # The parser did not expect this file. That can be a damaged file or a defect of the parser.
        stop("PDF_READER_STOPPED", type(error).__name__)
    result = "\n\n".join(pages).strip()
    if not result:
        stop("NO_TEXT")
    return {"text": result, "pages": count}


def main() -> None:
    path = Path(sys.argv[1])
    seconds, memory, most_pages, most_characters = map(int, sys.argv[2:6])
    try:
        limit_resources(seconds, memory)
    except (OSError, ValueError, RuntimeError, AttributeError) as error:
        print(type(error).__name__, file=sys.stderr)
        os._exit(NO_LIMITS)
    try:
        print(json.dumps(read(path, most_pages, most_characters)))
    except MemoryError:  # also possible while the parser is loaded
        os._exit(TOO_MUCH_MEMORY)


if __name__ == "__main__":
    main()
