import asyncio
import os
import tempfile
import unittest
import wave
from unittest import mock

from aiohttp import web
from shazamio.misc import ShazamUrl

import main
from api.shazam import ThrottledHTTPClient
from files.util import ConcurrentExecutionError, folder_lock, safe_copy
from service.index import SongIndex
from service.provider import sanitize


def write(path: str, content: str) -> str:
    with open(path, "w") as f:
        f.write(content)
    return path


class FilesTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = temp.name

    def test_copy_never_overwrites_a_different_file(self):
        out = os.path.join(self.folder, "out")
        first = safe_copy(write(f"{self.folder}/a", "one"), out, "song.mp3")
        second = safe_copy(write(f"{self.folder}/b", "two"), out, "song.mp3")
        again = safe_copy(f"{self.folder}/a", out, "song.mp3")
        self.assertEqual(first, again)
        self.assertEqual(os.path.join(out, "song (2).mp3"), second)
        self.assertEqual(["song (2).mp3", "song.mp3"], sorted(os.listdir(out)))

    def test_lock_is_exclusive_and_survives_a_second_instance(self):
        with folder_lock(self.folder):
            for _ in range(2):
                with self.assertRaises(ConcurrentExecutionError):
                    with folder_lock(self.folder):
                        pass
        self.assertEqual([], os.listdir(self.folder))

    def test_sanitize(self):
        self.assertEqual("AC-DC", sanitize("AC/DC"))
        self.assertEqual("Unknown", sanitize(None))
        self.assertEqual("Unknown", sanitize(".."))
        self.assertLessEqual(len(sanitize("è" * 500).encode()), 120)


class PipelineTest(unittest.IsolatedAsyncioTestCase):
    """Runs the real pipeline against a fake Shazam server."""

    async def asyncSetUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.src = os.path.join(temp.name, "src")
        self.dest = os.path.join(temp.name, "dest")
        os.makedirs(self.src)
        self.hits = {"recognize": 0, "album": 0}

        app = web.Application()
        app.router.add_post("/recognize", self.recognize)
        app.router.add_get("/album", self.album)
        runner = web.AppRunner(app)
        await runner.setup()
        self.addAsyncCleanup(runner.cleanup)
        await web.TCPSite(runner, "127.0.0.1", 0).start()
        base = f"http://127.0.0.1:{runner.addresses[0][1]}"

        for patch in (
                mock.patch.object(ShazamUrl, "SEARCH_FROM_FILE", base + "/recognize"),
                mock.patch("api.shazam.ALBUM_URL", base + "/album?id={album_id}"),
                mock.patch.object(ThrottledHTTPClient, "MIN_INTERVAL", 0.01),
                mock.patch.object(ThrottledHTTPClient, "FIRST_BACKOFF", 0.01),
                mock.patch.object(main, "SongIndex", lambda: SongIndex(os.path.join(temp.name, "index.db"))),
        ):
            patch.start()
            self.addCleanup(patch.stop)

    async def recognize(self, request):
        self.hits["recognize"] += 1
        if self.hits["recognize"] <= 3:
            return web.Response(status=429)
        if self.hits["recognize"] == 4:  # an answer without the album
            return web.json_response({"track": {"title": "Song", "subtitle": "Artist"}})
        return web.json_response({"track": {
            "title": "Song", "subtitle": "Artist", "albumadamid": "7",
            "sections": [{"metadata": [{"title": "Album", "text": "Record"}, {"title": "Released", "text": "1999"}]}],
        }})

    async def album(self, request):
        self.hits["album"] += 1
        results = [{"wrapperType": "collection"}, {"wrapperType": "track", "trackName": "Song", "trackNumber": 3}]
        return web.json_response({"results": results}, content_type="text/javascript")

    def add_song(self, name: str, level: int):
        with wave.open(os.path.join(self.src, name), "wb") as song:
            song.setnchannels(1)
            song.setsampwidth(2)
            song.setframerate(16000)
            song.writeframes(level.to_bytes(2, "little") * 16000 * 3)

    async def test_rate_limits_duplicates_and_reruns(self):
        for level, name in enumerate(["a.wav", "b.wav", "c.wav"], start=1):
            self.add_song(name, level)
        self.add_song("copy-of-a.wav", 1)
        options = main.arg_parser(["-s", self.src, "-d", self.dest])

        stats = await main.main(options)
        self.assertEqual({"copied": 3, "duplicated": 1}, dict(stats))
        self.assertEqual(["3 - Song (2).wav", "3 - Song (3).wav", "3 - Song.wav"],
                         sorted(os.listdir(f"{self.dest}/Artist/1999 - Record")))
        self.assertEqual({"recognize": 7, "album": 1}, self.hits)

        stats = await main.main(options)
        self.assertEqual({"duplicated": 4}, dict(stats))
        self.assertEqual(7, self.hits["recognize"])


if __name__ == '__main__':
    unittest.main()
