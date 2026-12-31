"""Protects a process with secrets from its own child processes."""

import sys

_SET_DUMPABLE = 4  # PR_SET_DUMPABLE in <sys/prctl.h>


def hide_environment() -> bool:
    """On Linux, a process can read the environment of another process of the same user in /proc.

    The PDF reader is such a process, and the environment of the worker contains the password of the
    database and the signing keys. Afterwards only root can read it. Returns whether it is active.
    Other systems have no /proc. macOS and Windows have other ways, which this does not close.
    """
    if sys.platform != "linux":
        return False
    import ctypes

    return bool(ctypes.CDLL(None, use_errno=True).prctl(_SET_DUMPABLE, 0, 0, 0, 0) == 0)
