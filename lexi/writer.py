"""Turns lyrics into .lrc / .elrc / .txt files."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from .lrc import format_timestamp, render_elrc_line
from .model import Line, Lyrics, Sync

GAP_MS = 5000
EXTENSIONS = (".lrc", ".elrc", ".txt")


@dataclass
class WriteOptions:
    lrc: bool = True
    elrc: bool = False
    txt: str = "fallback"  # "never", "fallback" (only when there is no timing) or "always"
    instrumental: bool = False  # write a .txt saying "Instrumental"
    instrumental_text: str = "Instrumental"
    gap_lines: bool = True  # empty timed line during long breaks, so players clear the screen
    overwrite: bool = False
    output_dir: str = ""  # empty: next to the audio file


def _line_end(line: Line) -> int | None:
    if line.end is not None:
        return line.end
    if line.words:
        return max(w.end if w.end is not None else w.start for w in line.words)
    return None


def _with_gaps(lines: list[Line], render, gaps: bool) -> str:
    timed = [l for l in lines if l.start is not None]
    out = []
    for i, line in enumerate(timed):
        out.append(f"[{format_timestamp(line.start)}]" if line.is_blank else render(line))
        if not gaps or line.is_blank:
            continue
        end = _line_end(line)
        if end is None or end <= line.start:
            continue
        nxt = timed[i + 1] if i + 1 < len(timed) else None
        if nxt is None or (not nxt.is_blank and nxt.start - end >= GAP_MS):
            out.append(f"[{format_timestamp(end)}]")
    return "\n".join(out) + "\n"


def render_lrc(lyrics: Lyrics, gaps: bool = True) -> str:
    return _with_gaps(lyrics.lines, lambda l: f"[{format_timestamp(l.start)}]{l.text}", gaps)


def render_elrc(lyrics: Lyrics, gaps: bool = True) -> str:
    def one(line: Line) -> str:
        if line.words:
            rendered = render_elrc_line(line)
            if rendered:
                return rendered
        return f"[{format_timestamp(line.start)}]{line.text}"
    return _with_gaps(lyrics.lines, one, gaps)


def render_txt(lyrics: Lyrics) -> str:
    if lyrics.sync == Sync.PLAIN:
        text = "\n".join(l.text for l in lyrics.lines)
    else:
        text = "\n".join(l.text for l in lyrics.lines if not l.is_blank)
    return text.strip("\n") + "\n"


def plan(lyrics: Lyrics, opts: WriteOptions) -> dict[str, str]:
    """Extension -> file content for the files this result should produce."""
    if lyrics.instrumental:
        return {".txt": opts.instrumental_text.strip() + "\n"} if opts.instrumental else {}
    sync = lyrics.sync
    files: dict[str, str] = {}
    if sync == Sync.PLAIN:
        if opts.txt != "never":
            files[".txt"] = render_txt(lyrics)
        return files
    if opts.lrc:
        files[".lrc"] = render_lrc(lyrics, opts.gap_lines)
    if opts.elrc and sync == Sync.WORD:
        files[".elrc"] = render_elrc(lyrics, opts.gap_lines)
    if opts.txt == "always":
        files[".txt"] = render_txt(lyrics)
    if not files:  # e.g. only .elrc wanted but the lyrics are line-synced
        files[".lrc"] = render_lrc(lyrics, opts.gap_lines)
    return files


def target_base(audio: Path, root: Path, opts: WriteOptions) -> Path:
    """Path without extension where the lyrics files for this audio file go."""
    if opts.output_dir:
        try:
            rel = audio.relative_to(root)
        except ValueError:
            rel = Path(audio.name)
        return Path(opts.output_dir) / rel.with_suffix("")
    return audio.with_suffix("")


def existing(base: Path) -> list[Path]:
    return [base.with_name(base.name + ext) for ext in EXTENSIONS
            if base.with_name(base.name + ext).exists()]


def write(base: Path, files: dict[str, str], overwrite: bool) -> list[Path]:
    written = []
    for ext, content in files.items():
        path = base.with_name(base.name + ext)
        if path.exists() and not overwrite:
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(path.name + ".part")
        with open(tmp, "w", encoding="utf-8", newline="\n") as f:
            f.write(content)
        os.replace(tmp, path)
        written.append(path)
    return written
