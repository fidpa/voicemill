"""
file_lock.py - exclusive file lock without waiting, the same on macOS, Linux and Windows

On macOS and Linux fcntl.flock, on Windows msvcrt.locking on the first byte (like the hook
script and filelock, with which huggingface_hub locks there). Both locks belong to the open
file and fall with its closing or the end of the process. On Windows msvcrt locks mandatorily:
other processes then cannot read the locked byte; files whose content others read are not
locked this way.

file is an open file object or a descriptor from os.open.
Used by speech_service.py (one service per socket, player lock) and models.py (one download at
a time, locks of huggingface_hub).
"""

import os
import sys

if sys.platform == "win32":
    import msvcrt

    def _start(file) -> int:
        """Descriptor, set to the first byte: msvcrt locks from the current position."""
        if isinstance(file, int):
            os.lseek(file, 0, os.SEEK_SET)
            return file
        file.seek(0)
        return file.fileno()

    def try_lock(file) -> bool:
        """Take the lock if it is free; False if another one holds it."""
        try:
            msvcrt.locking(_start(file), msvcrt.LK_NBLCK, 1)
        except OSError:
            return False
        return True

    def release(file) -> None:
        """Release the lock without closing the file."""
        try:
            msvcrt.locking(_start(file), msvcrt.LK_UNLCK, 1)
        except OSError:
            pass
else:
    import fcntl

    def try_lock(file) -> bool:
        """Take the lock if it is free; False if another one holds it."""
        try:
            fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return False
        return True

    def release(file) -> None:
        """Release the lock without closing the file."""
        fcntl.flock(file, fcntl.LOCK_UN)
