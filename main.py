import argparse
import asyncio
import logging
import os
import sys
from collections import Counter

from files.util import ConcurrentExecutionError, accepted_file_type, folder_lock, safe_copy, scan_folder
from service.index import SongIndex, fingerprint
from service.provider import SongProvider, SongRecognizeError, UNKNOWN

logger = logging.getLogger(__name__)


def positive_int(value: str) -> int:
    number = int(value)
    if number < 1:
        raise argparse.ArgumentTypeError("must be at least 1")
    return number


def arg_parser(argv: list[str] | None = None):
    parser = argparse.ArgumentParser(description="Organize music from source folder to destination folder using Shazam")
    parser.add_argument("--src", "-s", metavar="SRC", required=True, help="source folder to scan")
    parser.add_argument("--dest", "-d", metavar="DEST", required=True, help="where it copy files")
    parser.add_argument("--no-index", "-i", action="store_true", help="do not add copied files to the index")
    parser.add_argument("--workers", "-w", type=positive_int, default=4, help="files processed at once (default: 4)")
    parser.add_argument("--verbose", "-v", action="store_true", help="show debug messages")
    options = parser.parse_args(argv)
    if not os.path.isdir(options.src):
        parser.error(f"source folder does not exist: {options.src}")
    return options


class Organizer:
    def __init__(self, options, provider: SongProvider, index: SongIndex):
        self.options = options
        self.provider = provider
        self.index = index
        self.stats: Counter[str] = Counter()
        self.__in_progress: set[str] = set()

    async def process(self, song_file: str):
        if not await asyncio.to_thread(accepted_file_type, song_file):
            self.stats["skipped"] += 1
            return

        digest = await asyncio.to_thread(fingerprint, song_file)
        if digest in self.__in_progress or self.index.contains(digest):
            logger.info(f"{song_file} already collected.")
            self.stats["duplicated"] += 1
            return

        self.__in_progress.add(digest)
        try:
            await self.__organize(song_file, digest)
        finally:
            self.__in_progress.discard(digest)

    async def __organize(self, song_file: str, digest: str):
        try:
            track = await self.provider.search_song(song_file)
        except SongRecognizeError as e:
            logger.warning(f"{e}")
            await asyncio.to_thread(safe_copy, song_file, os.path.join(self.options.dest, UNKNOWN),
                                    os.path.basename(song_file))
            self.stats["unknown"] += 1
            return

        logger.info(f"Recognized {song_file}:\n{track}")
        folder = os.path.join(self.options.dest, track.artist, f"{track.album.released} - {track.album.name}")
        extension = os.path.splitext(song_file)[1].lower() or ".mp3"
        path = await asyncio.to_thread(safe_copy, song_file, folder,
                                       f"{track.track_number} - {track.title}{extension}")
        if not self.options.no_index:
            self.index.add(track, path, digest)
        logger.info(f"Copied {song_file} to {path}")
        self.stats["copied"] += 1

    async def run(self):
        files = scan_folder(self.options.src, exclude=self.options.dest)

        async def worker():
            for song_file in files:  # the workers share one iterator
                try:
                    await self.process(song_file)
                except Exception:
                    # Not indexed, so the next run tries this file again
                    logger.exception(f"Failed to process {song_file}, moving on.")
                    self.stats["failed"] += 1

        async with asyncio.TaskGroup() as group:
            for _ in range(self.options.workers):
                group.create_task(worker())


async def main(options) -> Counter:
    os.makedirs(options.dest, exist_ok=True)
    folders = {os.path.realpath(options.src), os.path.realpath(options.dest)}
    locks = [folder_lock(folder) for folder in sorted(folders)]
    held = []
    index = provider = organizer = None
    try:
        for lock in locks:
            lock.__enter__()
            held.append(lock)
        index = SongIndex()
        provider = SongProvider()
        organizer = Organizer(options, provider, index)
        await organizer.run()
        return organizer.stats
    finally:
        if organizer:
            summary = ", ".join(f"{name}: {count}" for name, count in sorted(organizer.stats.items()))
            logger.info(f"Summary - {summary or 'no files'}")
        if provider:
            await provider.close()
        if index:
            index.close()
        for lock in reversed(held):
            lock.__exit__(None, None, None)


def cli() -> int:
    options = arg_parser()
    logging.basicConfig(stream=sys.stdout, level=logging.DEBUG if options.verbose else logging.INFO,
                        format="%(asctime)s %(levelname)s %(message)s")
    if not options.verbose:
        # The audio decoder of shazamio reports its internals at INFO level
        for name in ("shazamio_core", "symphonia_core", "symphonia_format_isomp4", "symphonia_bundle_mp3"):
            logging.getLogger(name).setLevel(logging.WARNING)
    try:
        # asyncio.run cancels main on Ctrl-C, so the cleanup still happens
        stats = asyncio.run(main(options))
    except ConcurrentExecutionError as e:
        logger.error(e)
        return 2
    except KeyboardInterrupt:
        logger.warning("Interrupted. Run again to continue.")
        return 130
    return 1 if stats["failed"] else 0


if __name__ == '__main__':
    sys.exit(cli())
