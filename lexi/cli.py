"""Command line: `Lexi.exe probe ...` tests providers, `Lexi.exe run FOLDER` runs without the window."""

from __future__ import annotations

import argparse
import sys

from . import __version__
from .engine import clean, is_placeholder
from .model import TrackInfo
from .providers import Options, all_providers


def _probe(args) -> int:
    track = TrackInfo(args.title, [a for a in args.artist.split(";") if a], args.album, args.duration)
    opts = Options(duration_tolerance=args.tolerance, want_words=args.words)
    failures = 0
    for p in all_providers():
        if args.provider and p.id not in args.provider:
            continue
        try:
            lyrics = p.fetch(track, opts)
            lyrics = clean(lyrics) if lyrics else None
            if lyrics is None or lyrics.is_empty or is_placeholder(lyrics):
                print(f"{p.name:12} not found")
                failures += 1
            elif lyrics.instrumental:
                print(f"{p.name:12} instrumental")
            else:
                first = next((l.text for l in lyrics.lines if not l.is_blank), "")
                print(f"{p.name:12} {lyrics.sync.label:13} {len(lyrics.lines):3} lines  {first[:50]}")
        except Exception as e:  # report and carry on with the next provider
            print(f"{p.name:12} ERROR {e.__class__.__name__}: {e}")
            failures += 1
    return 1 if args.strict and failures else 0


def _run(args) -> int:
    from .job import Job
    from .settings import Settings

    s = Settings.load()
    s.folder = args.folder
    if args.no_subfolders:
        s.recursive = False

    def event(ev):
        extra = f" [{ev.provider}, {ev.sync}]" if ev.provider and ev.sync else (f" [{ev.provider}]" if ev.provider else "")
        print(f"{ev.status:12} {ev.path}{extra} {ev.detail}".rstrip())

    counts = Job(s, event, lambda done, total: None, print, retry_missed=args.retry).run()
    print(", ".join(f"{k}: {v}" for k, v in counts.items()))
    return 0


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(prog="Lexi", description=f"Lexi {__version__}")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("probe", help="ask every provider for one song")
    p.add_argument("--artist", required=True, help="separate several artists with ;")
    p.add_argument("--title", required=True)
    p.add_argument("--album", default="")
    p.add_argument("--duration", type=float, required=True, help="seconds")
    p.add_argument("--tolerance", type=float, default=3.0)
    p.add_argument("--words", action="store_true", help="prefer word-by-word lyrics")
    p.add_argument("--provider", action="append", help="limit to these provider ids")
    p.add_argument("--strict", action="store_true", help="exit with 1 if any provider fails")
    p.set_defaults(func=_probe)

    r = sub.add_parser("run", help="download lyrics for a folder with the saved settings")
    r.add_argument("folder")
    r.add_argument("--no-subfolders", action="store_true")
    r.add_argument("--retry", action="store_true", help="also retry tracks that had no lyrics recently")
    r.set_defaults(func=_run)

    args = ap.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
