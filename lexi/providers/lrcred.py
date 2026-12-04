from __future__ import annotations

from .. import http, lrc, lyricsfile, ttml
from ..matching import albums_match, artist_in, clean_title, matches_duration, strip_apostrophes
from ..model import Lyrics, Sync, TrackInfo
from . import Options, Provider

BASE_URL = "https://lrc.red"


class LrcRed(Provider):
    id = "lrc.red"
    name = "lrc.red"
    best_sync = Sync.WORD
    note = "Smaller collection of word-by-word lyrics, looked up by ISRC"

    def fetch(self, track: TrackInfo, opts: Options) -> Lyrics | None:
        query = f"{track.first_artist} {clean_title(track.title)}" if track.has_artist else clean_title(track.title)
        resp = http.get(f"{BASE_URL}/search.json", params={"q": strip_apostrophes(query)})
        if resp.status_code == 404:
            return None
        if resp.status_code == 429:
            raise http.rate_limited(resp)
        if resp.status_code != 200:
            raise http.unexpected(resp, "lrc.red search")
        hits = (http.json_of(resp, "lrc.red search") or {}).get("hits") or []
        for hit in hits:
            if not matches_duration(track, hit.get("duration"), opts.duration_tolerance):
                continue
            if not artist_in(track, hit.get("artist") or ""):
                continue
            if opts.require_album_match and not albums_match(track.album, hit.get("album") or ""):
                continue
            return self._file(hit["isrc"], opts)
        return None

    def _file(self, isrc: str, opts: Options) -> Lyrics | None:
        kinds = ["ttml", "lyricsfile.yaml", "lrc"] if opts.want_words else ["lrc", "ttml", "lyricsfile.yaml"]
        for ext in kinds:
            resp = http.get(f"{BASE_URL}/s/{isrc}.{ext}")
            if resp.status_code == 404:
                continue
            if resp.status_code == 429:
                raise http.rate_limited(resp)
            if resp.status_code != 200:
                raise http.unexpected(resp, "lrc.red lyrics file")
            text = resp.content.decode("utf-8", "replace")
            if not text.strip():
                continue
            try:
                if ext == "ttml":
                    lyrics = ttml.parse(text)
                elif ext == "lrc":
                    lyrics = lrc.parse(text)
                else:
                    lyrics = lyricsfile.parse(text)
            except Exception:
                continue
            if not lyrics.is_empty:
                return lyrics
        return None
