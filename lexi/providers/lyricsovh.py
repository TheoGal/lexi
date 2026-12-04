from __future__ import annotations

from urllib.parse import quote

from .. import http
from ..model import Lyrics, Sync, TrackInfo
from . import Options, Provider

BASE_URL = "https://api.lyrics.ovh"


class LyricsOvh(Provider):
    id = "lyrics.ovh"
    name = "lyrics.ovh"
    best_sync = Sync.PLAIN
    note = "Plain lyrics only, a last fallback for songs nobody has synced"

    def fetch(self, track: TrackInfo, opts: Options) -> Lyrics | None:
        if not track.has_artist:
            return None
        url = f"{BASE_URL}/v1/{quote(track.first_artist, safe='')}/{quote(track.title, safe='')}"
        resp = http.get(url)
        if resp.status_code == 404:
            return None
        if resp.status_code == 429:
            raise http.rate_limited(resp)
        if resp.status_code != 200:
            raise http.unexpected(resp, "lyrics.ovh")
        text = (http.json_of(resp, "lyrics.ovh") or {}).get("lyrics") or ""
        return Lyrics.plain(text) if text.strip() else None
