"""A whole run over a folder with fake providers (no network)."""

import shutil
from pathlib import Path

import pytest

from lexi import job as job_mod, library, lrc
from lexi.http import ProviderError, RateLimited
from lexi.model import Lyrics, Sync
from lexi.providers import Provider
from lexi.settings import ProviderSetting, Settings

FIXTURES = Path(__file__).parent / "fixtures"


class Fake(Provider):
    def __init__(self, pid, answer, best=Sync.WORD):
        self.id = pid
        self.name = pid
        self.best_sync = best
        self.answer = answer
        self.calls = 0

    def fetch(self, track, opts):
        self.calls += 1
        if isinstance(self.answer, Exception):
            raise self.answer
        return self.answer(track) if callable(self.answer) else self.answer


@pytest.fixture
def music(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "cfg"))
    monkeypatch.setenv("APPDATA", str(tmp_path / "cfg"))
    d = tmp_path / "music" / "Marina Satti"
    d.mkdir(parents=True)
    for f in FIXTURES.iterdir():
        shutil.copy(f, d / f.name)
    return tmp_path / "music"


def run(folder, providers, monkeypatch, **overrides):
    monkeypatch.setattr(job_mod, "all_providers", lambda: providers)
    s = Settings()
    s.folder = str(folder)
    s.providers = [ProviderSetting(p.id, True) for p in providers]
    for k, v in overrides.items():
        setattr(s, k, v)
    events = []
    counts = job_mod.Job(s, events.append, lambda d, t: None, lambda m: None).run()
    return counts, events


def test_tags_and_filename_fallback(music):
    flac = library.read_track(music / "Marina Satti" / "01. Tucutum.flac")
    assert (flac.title, flac.artists, flac.album) == ("TUCUTUM", ["Marina Satti"], "P.O.P.")
    assert abs(flac.duration - 205) < 0.5
    mp3 = library.read_track(music / "Marina Satti" / "Some Artist - Untagged Song.mp3")
    assert (mp3.title, mp3.artists) == ("Untagged Song", ["Some Artist"])


def test_priority_run_writes_and_skips(music, monkeypatch):
    synced = lrc.parse("[00:01.00]<00:01.00>Hello <00:01.50>there<00:02.00>\n[00:10.00]Bye")
    a = Fake("a", None)
    b = Fake("b", synced)
    counts, events = run(music, [a, b], monkeypatch, write_elrc=True)
    assert counts["saved"] == 2
    lrc_file = music / "Marina Satti" / "01. Tucutum.lrc"
    assert lrc_file.read_text(encoding="utf-8") == "[00:01.00]Hello there\n[00:02.00]\n[00:10.00]Bye\n"
    assert (music / "Marina Satti" / "01. Tucutum.elrc").exists()
    assert not (music / "Marina Satti" / "01. Tucutum.txt").exists()

    counts, _ = run(music, [a, b], monkeypatch)
    assert counts["skipped"] == 2 and counts["saved"] == 0


def test_not_found_is_remembered(music, monkeypatch):
    nothing = Fake("a", None)
    counts, _ = run(music, [nothing], monkeypatch)
    assert counts["not found"] == 2
    counts, _ = run(music, [nothing], monkeypatch)
    assert counts["skipped"] == 2
    counts, _ = run(music, [nothing], monkeypatch, remember_days=0)
    assert counts["not found"] == 2


def test_errors_are_not_remembered(music, monkeypatch):
    broken = Fake("a", ProviderError("down"))
    counts, events = run(music, [broken], monkeypatch)
    assert counts["error"] == 2 and "down" in events[0].detail
    counts, _ = run(music, [Fake("b", Lyrics.plain("words"))], monkeypatch)
    assert counts["saved"] == 2
    assert (music / "Marina Satti" / "01. Tucutum.txt").read_text(encoding="utf-8") == "words\n"


def test_best_mode_prefers_word_timing(music, monkeypatch):
    line = Fake("line", lrc.parse("[00:01.00]Line"), best=Sync.LINE)
    word = Fake("word", lrc.parse("[00:01.00]<00:01.00>Word<00:02.00>"))
    plain_only = Fake("plain", Lyrics.plain("x"), best=Sync.PLAIN)
    counts, events = run(music, [line, plain_only, word], monkeypatch, mode="best", write_elrc=True)
    assert {e.provider for e in events} == {"word"}
    assert plain_only.calls == 0  # cannot beat line-synced lyrics, so never asked


def test_rate_limited_provider_is_paused(music, monkeypatch):
    limited = Fake("a", RateLimited(120))
    good = Fake("b", Lyrics.plain("ok"))
    counts, _ = run(music, [limited, good], monkeypatch, threads=1)
    assert counts["saved"] == 2
    assert limited.calls == 1


def test_output_folder(music, tmp_path, monkeypatch):
    out = tmp_path / "out"
    run(music, [Fake("a", lrc.parse("[00:01.00]Hi"))], monkeypatch, output_dir=str(out))
    assert (out / "Marina Satti" / "01. Tucutum.lrc").exists()
    assert not (music / "Marina Satti" / "01. Tucutum.lrc").exists()
