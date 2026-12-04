from __future__ import annotations

from .. import http, lrc, ttml
from ..matching import albums_match
from ..model import Lyrics, Sync, TrackInfo
from . import Options, Provider

BASE_URL = "https://unison.boidu.dev"


class Unison(Provider):
    id = "unison"
    name = "Unison"
    best_sync = Sync.WORD
    note = "Smaller, newer lyrics API with word-by-word timing"

    def fetch(self, track: TrackInfo, opts: Options) -> Lyrics | None:
        params = {
            "song": track.title,
            "artist": track.all_artists(", "),
            "duration": f"{track.duration:g}",
        }
        if opts.require_album_match:
            params["album"] = track.album
        resp = http.get(f"{BASE_URL}/lyrics", params=params)
        if resp.status_code == 404:
            return None
        if resp.status_code == 429:
            raise http.rate_limited(resp)
        if resp.status_code != 200:
            raise http.unexpected(resp, "Unison")
        record = http.json_of(resp, "Unison") or {}
        data = record.get("data")
        if not data:
            if record.get("error"):
                raise http.ProviderError(f"Unison: {record.get('error')}")
            return None
        if opts.require_album_match and not albums_match(track.album, data.get("album") or ""):
            return None
        text = data.get("lyrics") or ""
        fmt = data.get("format")
        if fmt == "ttml":
            lyrics = ttml.parse(text)
        elif fmt == "lrc":
            lyrics = lrc.parse(text)
        else:
            lyrics = Lyrics.plain(text)
        return None if lyrics.is_empty else lyrics
