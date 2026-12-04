from __future__ import annotations

from .. import http, lrc, lyricsfile
from ..matching import clean_title, matches_duration
from ..model import Lyrics, Sync, TrackInfo
from . import Options, Provider

BASE_URL = "https://lrclib.net"


class Lrclib(Provider):
    id = "lrclib"
    name = "LRCLIB"
    best_sync = Sync.WORD
    note = "Biggest open database of synced lyrics, close to 3 million entries, strong on Western music"

    def __init__(self, base_url: str = BASE_URL):
        self.base_url = base_url.rstrip("/")

    def fetch(self, track: TrackInfo, opts: Options) -> Lyrics | None:
        order = ["lyricsfile", "lrc", "plain"] if opts.want_words else ["lrc", "lyricsfile", "plain"]
        preferred = [k for k in order if k != "plain"]

        plain_fallback = None
        record = self._get(track, opts)
        if record is not None:
            found = _pick(record, order, check_instrumental=True)
            if found is not None and found[0] == "plain":
                plain_fallback = found[1]
            elif found is not None:
                return found[1]

        for rec in self._search(track, opts):
            if not matches_duration(track, rec.get("duration"), opts.duration_tolerance):
                continue
            if plain_fallback is not None:
                found = _pick(rec, preferred, check_instrumental=False)
            else:
                found = _pick(rec, order, check_instrumental=True)
            if found is not None:
                return found[1]
        return plain_fallback

    def _get(self, track: TrackInfo, opts: Options) -> dict | None:
        attempts = [(track.title, track.album)]
        if not opts.require_album_match:
            attempts += [(track.title, None), (clean_title(track.title), None)]
        seen = set()
        for title, album in attempts:
            if (title, album) in seen:
                continue
            seen.add((title, album))
            params = {
                "artist_name": track.all_artists(" "),
                "track_name": title,
                "duration": str(int(track.duration)),
            }
            if album is not None:
                params["album_name"] = album
            resp = http.get(f"{self.base_url}/api/get", params=params)
            if resp.status_code in (404, 503):
                continue
            if resp.status_code == 429:
                raise http.rate_limited(resp)
            if resp.status_code != 200:
                raise http.unexpected(resp, "LRCLIB get")
            rec = http.json_of(resp, "LRCLIB get")
            if isinstance(rec, dict) and matches_duration(track, rec.get("duration"), opts.duration_tolerance):
                return rec
        return None

    def _search(self, track: TrackInfo, opts: Options) -> list[dict]:
        params = {"track_name": clean_title(track.title), "artist_name": track.first_artist}
        if opts.require_album_match:
            params["album_name"] = track.album
        resp = http.get(f"{self.base_url}/api/search", params=params)
        if resp.status_code == 429:
            raise http.rate_limited(resp)
        if resp.status_code != 200:
            raise http.unexpected(resp, "LRCLIB search")
        data = http.json_of(resp, "LRCLIB search")
        return [r for r in data if isinstance(r, dict)] if isinstance(data, list) else []


def _pick(rec: dict, order: list[str], check_instrumental: bool):
    if check_instrumental and rec.get("instrumental"):
        return ("instrumental", Lyrics(instrumental=True))

    def nonblank(key):
        v = rec.get(key)
        return v if isinstance(v, str) and v.strip() else None

    for kind in order:
        if kind == "lrc" and (t := nonblank("syncedLyrics")):
            return ("lrc", lrc.parse(t))
        if kind == "lyricsfile" and (t := nonblank("lyricsfile")):
            try:
                return ("lyricsfile", lyricsfile.parse(t))
            except Exception:
                continue
        if kind == "plain" and (t := nonblank("plainLyrics")):
            return ("plain", Lyrics.plain(t))
    return None
