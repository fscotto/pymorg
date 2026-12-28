import hashlib
import os
import sqlite3
from contextlib import closing
from pathlib import Path

from models.track import TrackInfo

DEFAULT_PATH = os.path.expanduser("~/.cache/morg/index.db")


def fingerprint(file: str) -> str:
    with open(file, "rb", buffering=0) as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


class SongIndex:
    def __init__(self, path: str = DEFAULT_PATH):
        Path(path).parent.mkdir(mode=0o755, parents=True, exist_ok=True)
        self.__conn = sqlite3.connect(path, timeout=30)
        with self.__conn:
            self.__conn.execute("""
                create table if not exists songs (
                    artist TEXT,
                    title TEXT,
                    album TEXT,
                    released INT,
                    path TEXT,
                    fingerprint TEXT
                )
            """)
            self.__conn.execute("create index if not exists songs_fingerprint on songs (fingerprint)")

    def contains(self, digest: str) -> bool:
        with closing(self.__conn.execute("select 1 from songs where fingerprint = ?", (digest,))) as cursor:
            return cursor.fetchone() is not None

    def add(self, track_info: TrackInfo, path: str, digest: str):
        with self.__conn:
            self.__conn.execute(
                "insert into songs (artist, title, album, released, path, fingerprint) values (?, ?, ?, ?, ?, ?)",
                (track_info.artist, track_info.title, track_info.album.name, track_info.album.released, path, digest))

    def close(self):
        self.__conn.close()
