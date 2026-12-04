from __future__ import annotations

from .. import http, ttml
from ..matching import albums_match, clean_title, matches_duration, strip_apostrophes
from ..model import Lyrics, Sync, TrackInfo
from . import Options, Provider

BASE_URL = "https://lyrics-api.binimum.org"


class BiniLyrics(Provider):
    id = "binilyrics"
    name = "BiniLyrics"
    best_sync = Sync.WORD
    note = "Smaller collection of word-by-word lyrics"

    def fetch(self, track: TrackInfo, opts: Options) -> Lyrics | None:
        if track.has_artist:
            rec = self._lookup(track)
            if rec is not None and self._matches(track, opts, rec):
                return self._ttml(rec["lyricsUrl"])
        for rec in self._search(track):
            if self._matches(track, opts, rec):
                return self._ttml(rec["lyricsUrl"])
        return None

    @staticmethod
    def _matches(track: TrackInfo, opts: Options, rec: dict) -> bool:
        return (
            bool(rec.get("lyricsUrl"))
            and matches_duration(track, rec.get("duration"), opts.duration_tolerance)
            and (not opts.require_album_match or albums_match(track.album, rec.get("album_name") or ""))
        )

    def _lookup(self, track: TrackInfo) -> dict | None:
        resp = http.get(BASE_URL, params={
            "track": track.title,
            "artist": track.all_artists(" "),
            "album": track.album,
            "duration": str(int(track.duration)),
        })
        results = self._results(resp, "BiniLyrics lookup")
        return results[0] if results else None

    def _search(self, track: TrackInfo) -> list[dict]:
        query = f"{track.first_artist} {clean_title(track.title)}" if track.has_artist else clean_title(track.title)
        resp = http.get(BASE_URL, params={"q": strip_apostrophes(query)})
        return self._results(resp, "BiniLyrics search")

    @staticmethod
    def _results(resp, what: str) -> list[dict]:
        if resp.status_code == 404:
            return []
        if resp.status_code == 429:
            raise http.rate_limited(resp)
        if resp.status_code != 200:
            raise http.unexpected(resp, what)
        data = http.json_of(resp, what) or {}
        return [r for r in data.get("results") or [] if isinstance(r, dict)]

    def _ttml(self, url: str) -> Lyrics | None:
        resp = http.get(url)
        if resp.status_code == 404:
            return None
        if resp.status_code == 429:
            raise http.rate_limited(resp)
        if resp.status_code != 200:
            raise http.unexpected(resp, "BiniLyrics lyrics file")
        text = resp.content.decode("utf-8", "replace")
        if not text.strip():
            return None
        lyrics = ttml.parse(text)
        return None if lyrics.is_empty else lyrics
