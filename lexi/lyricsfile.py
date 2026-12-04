"""Lyricsfile (YAML) lyrics, as served by LRCLIB and lrc.red."""

from __future__ import annotations

import yaml

from .model import Line, Lyrics, Word


def parse(doc: str) -> Lyrics:
    data = yaml.safe_load(doc) or {}
    meta = data.get("metadata") or {}
    if meta.get("instrumental"):
        return Lyrics(instrumental=True)

    lines: list[Line] = []
    for raw in data.get("lines") or []:
        if not isinstance(raw, dict) or raw.get("start_ms") is None:
            continue
        words = []
        for w in raw.get("words") or []:
            if isinstance(w, dict) and w.get("start_ms") is not None:
                words.append(Word(str(w.get("text", "")), int(w["start_ms"]),
                                  int(w["end_ms"]) if w.get("end_ms") is not None else None))
        end = int(raw["end_ms"]) if raw.get("end_ms") is not None else None
        for j, w in enumerate(words):
            if w.end is None:
                w.end = words[j + 1].start if j + 1 < len(words) else (end or w.start)
        text = str(raw.get("text") or "").strip()
        lines.append(Line(text, int(raw["start_ms"]), end, words))

    if lines:
        return Lyrics(lines)
    return Lyrics.plain(str(data.get("plain") or ""))
