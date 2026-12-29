# SPDX-License-Identifier: GPL-3.0-or-later
"""Writes files that other processes read at the same time."""

import os
import threading
import time
from pathlib import Path

LOG_LIMIT = 5_000_000  # bytes, as in launchers/common.sh


def retry(action, seconds=2.0):
    """Windows won't replace a file while another program (an antivirus, a reader) has it open."""
    end = time.monotonic() + seconds
    wait = 0.01
    while True:
        try:
            return action()
        except PermissionError:
            if os.name != "nt" or time.monotonic() >= end:
                raise
        time.sleep(wait)
        wait = min(wait * 2, 0.2)


def _private(path, flags):
    return os.open(path, flags, 0o600)


def trim_log(path):
    """Keeps one older log. Call it before a program opens the log."""
    try:
        if path.stat().st_size > LOG_LIMIT:
            os.replace(path, f"{path}.1")
    except OSError:  # none, or open in another program (Windows)
        pass


def write_atomic(path, text):
    """Only this user may read it."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    # one name per writer
    tmp = path.with_name(f"{path.name}.{os.getpid()}-{threading.get_ident()}.tmp")
    try:
        with open(tmp, "w", encoding="utf-8", newline="\n", opener=_private) as f:
            f.write(text)
        retry(lambda: os.replace(tmp, path))
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise


AGAIN = 1.0  # seconds until a write that failed is tried again, then twice as long each time
AGAIN_MOST = 60.0
_again = {}  # path -> the timer of its next try
_again_lock = threading.Lock()


def until_written(path, write, wait=None):
    """Calls write(), and again later if an OSError stops it, until it works: a program can have the file open for
    longer than retry() waits. write() gathers what goes in, so a later try writes the newest. False if it has to
    wait."""
    first = wait is None
    wait = wait or AGAIN
    try:
        write()
    except OSError as error:
        with _again_lock:
            if path in _again:
                return False
            _again[path] = timer = threading.Timer(wait, _try_again, (path, write, min(wait * 2, AGAIN_MOST)))
            timer.daemon = True
            timer.start()
        if first:
            from logs import log, what  # not at the top: wyzcord.exe uses this file, and the log is the proxy's

            log.warning("couldn't write %s, trying again: %s", Path(path).name, what(error))
        return False
    return True


def _try_again(path, write, wait):
    with _again_lock:
        _again.pop(path, None)
    until_written(path, write, wait)


class LineFile:
    """ "key<TAB>text" lines in which a later line for a key wins. A change goes to its end, as writing all of it each
    time is slow."""

    LEAST = 200  # lines added before it's written whole again

    def __init__(self):
        self._path = self._size = None
        self._had = self._added = 0

    def write(self, path, lines):
        text = "".join(lines)
        self._size = None
        write_atomic(path, text)
        self._path, self._size = path, len(text.encode())
        self._had, self._added = len(lines), 0

    def add(self, path, lines):
        """False if write() is needed instead: too much was added, or someone else changed the file."""
        if self._size is None or path != self._path or self._added + len(lines) > max(self.LEAST, self._had):
            return False
        data = "".join(lines).encode()
        try:
            if os.stat(path).st_size != self._size:
                return False
            with open(path, "ab", buffering=0) as f:
                f.write(data)
            # Phoenix goes by the time, and may have looked in the middle of the write
            now = time.time_ns()
            os.utime(path, ns=(now, now))
        except OSError:
            self._size = None
            return False
        self._size += len(data)
        self._added += len(lines)
        return True
