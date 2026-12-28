# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project

Pymorg (alpha) recognizes audio files with Shazam, then copies them into an organized folder tree. It copies and never moves the source files.

## Commands

Python 3.12+ is required. `python-magic` also needs the system `libmagic` library.

```bash
poetry install                                    # or: pip install -r requirements.txt
poetry run python main.py -s /path/src -d /path/dest
```

```bash
python -m unittest                                              # all tests
python -m unittest tests.test_pymorg.FilesTest.test_sanitize    # one test
```

Tests run against a local fake Shazam server. No linter or formatter is configured.

Neither `setup.py` nor `pyproject.toml` defines an entry point, so run `main.py` directly.

Dependencies are declared in `pyproject.toml` (with `poetry.lock`), `requirements.txt` and `setup.py`. Keep all three in step.

## Architecture

`main.py` runs an `Organizer` with several async workers sharing one file iterator. For each file:

1. `files/util.py` filters by MIME type; files whose SHA-256 is already indexed (or in progress) are skipped.
2. `service/provider.py` recognizes the song through `api/shazam.py`, makes a second album lookup on the iTunes catalogue for the track number (Shazam no longer serves it), and builds `models/track.py` objects.
3. `safe_copy` writes `dest/<artist>/<released> - <album>/<track_number> - <title><ext>`. An unrecognized song goes to `dest/Unknown/` under its original name and is not indexed.

Points that span files:

- Throughput is bounded by `ThrottledHTTPClient`, not by the workers. It is the only path to Shazam: it replaces the `shazamio` retry logic, spaces requests across all workers, waits indefinitely on HTTP 429, and gives up after a few server or network errors. Do not bypass it.
- Workers run blocking file work in threads, while SQLite stays on the event loop thread.
- Shazam returns the album data only in some answers, so `ShazamClient.recognize` asks again, up to `ALBUM_ATTEMPTS` times.
- Any per-file exception is logged and the file stays out of the index, so the next run retries it.
- Copies must go through `safe_copy`: it publishes complete files only and never overwrites a different file.
- The index is `~/.cache/morg/index.db`, shared by all destinations. This is intentional: the program exists to reorganize the music under one specific root directory, so do not split the index per destination. There is no schema migration.
- Folder locks use `flock`, so the program is Unix only.
- Path components come from Shazam metadata: pass any new one through `sanitize()`.
