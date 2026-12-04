"""Finds audio files and reads their tags."""

from __future__ import annotations

import os
import re
from pathlib import Path

from .model import TrackInfo

AUDIO_EXTENSIONS = {
    ".mp3", ".flac", ".m4a", ".mp4", ".aac", ".alac", ".ogg", ".oga", ".opus", ".wma", ".wav",
    ".aif", ".aiff", ".ape", ".wv", ".mpc", ".dsf", ".dff",
}
_TRACK_NO = re.compile(r"^\s*(?:\d{1,3}[\s.\-_)]+)+")


def scan(root: Path, recursive: bool = True):
    """Audio files under root, in a stable order."""
    if root.is_file():
        if root.suffix.lower() in AUDIO_EXTENSIONS:
            yield root
        return
    if not recursive:
        for entry in sorted(root.iterdir(), key=lambda p: p.name.lower()):
            if entry.is_file() and entry.suffix.lower() in AUDIO_EXTENSIONS:
                yield entry
        return
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted((d for d in dirnames if not d.startswith(".")), key=str.lower)
        for name in sorted(filenames, key=str.lower):
            if Path(name).suffix.lower() in AUDIO_EXTENSIONS:
                yield Path(dirpath) / name


def _first(tags, *keys) -> list[str]:
    for key in keys:
        try:
            values = tags.get(key)
        except (KeyError, ValueError):
            values = None
        if values:
            if hasattr(values, "text"):  # an ID3 frame
                values = values.text
            if isinstance(values, str):
                values = [values]
            return [str(v) for v in values if str(v).strip()]
    return []


def split_artists(values: list[str]) -> list[str]:
    out: list[str] = []
    for value in values:
        for part in re.split(r"\s*;\s*|\s+/\s+|\x00", value):
            part = part.strip()
            if part and part not in out:
                out.append(part)
    return out


def read_track(path: Path) -> TrackInfo:
    import mutagen

    title, artists, album, duration = "", [], "", 0.0
    try:
        audio = mutagen.File(path, easy=True)
    except Exception:
        audio = None
    if audio is not None:
        if audio.info is not None:
            duration = float(getattr(audio.info, "length", 0.0) or 0.0)
        tags = audio.tags or {}
        title = " ".join(_first(tags, "title", "Title", "TIT2")).strip()
        artists = split_artists(_first(tags, "artist", "artists", "Author", "TPE1",
                                       "albumartist", "album artist", "TPE2"))
        album = " ".join(_first(tags, "album", "WM/AlbumTitle", "TALB")).strip()

    if not title or not artists:
        stem = _TRACK_NO.sub("", path.stem).replace("_", " ").strip()
        if " - " in stem:
            a, t = stem.split(" - ", 1)
            artists = artists or [a.strip()]
            title = title or t.strip()
        else:
            title = title or stem
    return TrackInfo(title=title, artists=artists, album=album, duration=duration)
