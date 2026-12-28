import fcntl
import filecmp
import logging
import os
import shutil
import tempfile
import threading
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

import magic

logger = logging.getLogger(__name__)

LOCK_FILENAME = ".sync_pymorg.lock"
TEMP_PREFIX = ".pymorg-"

__publish_lock = threading.Lock()


class ConcurrentExecutionError(Exception):
    pass


def scan_folder(src: str, exclude: str | None = None) -> Iterator[str]:
    """Yields the files under src, skipping our own files and the exclude folder."""
    excluded = os.path.realpath(exclude) if exclude else None

    def on_error(e: OSError):
        logger.error(f"Cannot read folder: {e}")

    for root, dirs, files in os.walk(top=src, onerror=on_error):
        dirs[:] = sorted(d for d in dirs if os.path.realpath(os.path.join(root, d)) != excluded)
        for file in sorted(files):
            if file != LOCK_FILENAME and not file.startswith(TEMP_PREFIX):
                yield os.path.join(root, file)


def accepted_file_type(file: str) -> bool:
    mime = magic.from_file(file, mime=True)
    logger.debug(f"MIME {mime} for file {file}")
    return mime.startswith("audio/")


@contextmanager
def folder_lock(folder: str):
    """Exclusive lock on a folder. The kernel releases it even if the process is killed."""
    path = os.path.join(folder, LOCK_FILENAME)
    while True:
        handle = open(path, "a")
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            handle.close()
            raise ConcurrentExecutionError(f"Another instance is working on {folder}")
        # The previous owner may have removed the file between open and flock
        try:
            if os.path.samestat(os.fstat(handle.fileno()), os.stat(path)):
                break
        except FileNotFoundError:
            pass
        handle.close()

    try:
        yield
    finally:
        os.remove(path)
        handle.close()


def safe_copy(source: str, folder: str, filename: str) -> str:
    """
    Copies source into folder and returns the final path.
    The file appears only when complete, and a different file is never overwritten.
    """
    Path(folder).mkdir(mode=0o755, parents=True, exist_ok=True)
    handle, temp = tempfile.mkstemp(prefix=TEMP_PREFIX, dir=folder)
    os.close(handle)
    try:
        shutil.copy(source, temp)
        stem, extension = os.path.splitext(filename)
        with __publish_lock:
            destination = os.path.join(folder, filename)
            number = 1
            while os.path.exists(destination):
                if filecmp.cmp(temp, destination, shallow=False):
                    return destination
                number += 1
                destination = os.path.join(folder, f"{stem} ({number}){extension}")
            os.replace(temp, destination)
        return destination
    finally:
        if os.path.exists(temp):
            os.remove(temp)
