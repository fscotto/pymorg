import json
import logging
import re
from typing import Any

from api.shazam import ShazamClient
from models.track import TrackInfo, Album

logger = logging.getLogger(__name__)

UNKNOWN = "Unknown"
MAX_NAME_BYTES = 120  # two of these plus a prefix fit in a 255 byte file name


class SongRecognizeError(Exception):
    pass


def sanitize(value: Any) -> str:
    """Makes a metadata value safe to use as part of a file name."""
    text = str(value or "")
    text = re.sub(r"[/\\|]", "-", text)
    text = re.sub(":", "_", text)
    text = re.sub(r"\*", "0", text)
    text = re.sub(r"""[?!"'<>\x00-\x1f]""", "", text)
    text = text.encode()[:MAX_NAME_BYTES].decode(errors="ignore").strip()
    return text if text.strip(".") else UNKNOWN


def track_number(title: str, album: dict[str, Any]) -> int:
    try:
        for item in album["results"]:
            # The first result describes the album itself, the others its songs
            if item.get("wrapperType") == "track" and item["trackName"].casefold() == title.casefold():
                return item.get("trackNumber", 0)
    except (KeyError, TypeError, AttributeError):
        logger.warning(f"Unexpected album data, no track number for {title}")
    return 0


class SongProvider:
    def __init__(self, client: ShazamClient | None = None):
        self.__client = client or ShazamClient()

    async def search_song(self, song_file: str) -> TrackInfo:
        data: dict[str, Any] = await self.__client.recognize(song_file)
        if "track" not in data:
            raise SongRecognizeError(f"Not found {song_file}")

        logger.debug(json.dumps(data, indent=2))
        track = data["track"]
        fields = {
            item.get("title"): item.get("text")
            for section in track.get("sections", [])
            for item in section.get("metadata", [])
        }

        number = 0
        album = Album(album_id=0, name=UNKNOWN, released=0)
        if album_id := track.get("albumadamid"):
            number = track_number(track["title"], await self.__client.album(album_id=int(album_id)))
            released = fields.get("Released")
            album = Album(album_id=int(album_id),
                          name=sanitize(fields.get("Album")),
                          released=sanitize(released) if released else 0)

        return TrackInfo(title=sanitize(track.get("title")),
                         artist=sanitize(track.get("subtitle")),
                         track_number=number,
                         album=album)

    async def close(self):
        await self.__client.close()
