"""Offline tests. Fixtures follow the Navidrome lyrics plugin's own tests."""

from pathlib import Path

from lexi import lrc, lyricsfile, ttml, writer
from lexi.engine import clean
from lexi.matching import albums_match, clean_title
from lexi.model import Lyrics, Sync, TrackInfo
from lexi.providers import genie, qrc, stixoi
from lexi.providers.kugou import parse_krc
from lexi.providers.netease import parse_yrc
from lexi.providers.qqmusic import parse_qrc


def elrc_of(lyrics: Lyrics) -> str:
    return writer.render_elrc(lyrics, gaps=False).strip()


def test_qrc_to_elrc_and_lrc():
    q = "[370,2624]Is (370,336)this (706,285)the (991,355)real (1346,904)life(2250,744)"
    lyrics = parse_qrc(q)
    assert elrc_of(lyrics) == ("[00:00.37]<00:00.37>Is <00:00.71>this <00:00.99>the "
                               "<00:01.35>real <00:02.25>life<00:02.99>")
    assert writer.render_lrc(lyrics, gaps=False).strip() == "[00:00.37]Is this the real life"


def test_qrc_keeps_parentheses_and_skips_metadata():
    assert writer.render_lrc(parse_qrc("[0,90]((0,2)Remastered(2,21))(23,2)"), False).strip() == "[00:00.00](Remastered)"
    assert writer.render_lrc(parse_qrc("[ti:Song]\n[ar:Artist]\n[0,1000]hi(0,500)"), False).strip() == "[00:00.00]hi"


def test_qrc_cipher_round_trip():
    xml = '<Lyric_1 LyricType="1" LyricContent="[370,2624]Ελληνικά(370,336)"/>'
    out = qrc.decrypt(qrc.encrypt(xml))
    assert out == xml
    assert qrc.extract_lyric_content(out) == "[370,2624]Ελληνικά(370,336)"


def test_krc_to_elrc():
    lyrics = parse_krc("[0,5890]<0,736,0>foo<736,736,0>bar<1472,736,0>baz")
    assert elrc_of(lyrics) == "[00:00.00]<00:00.00>foo<00:00.74>bar<00:01.47>baz<00:02.21>"


def test_yrc_to_elrc():
    assert elrc_of(parse_yrc("[0,2210](0,736,0)foo(736,736,0)bar(1472,736,0)baz")) == \
        "[00:00.00]<00:00.00>foo<00:00.74>bar<00:01.47>baz<00:02.21>"
    assert elrc_of(parse_yrc('{"t":0,"c":[{"tx":"foo: "}]}\n[0,1000](0,500,0)hi')) == \
        "[00:00.00]<00:00.00>hi<00:00.50>"
    two = parse_yrc("[4890,6250](4890,270,0)foo(5160,270,0)：\n[11140,3260](11140,270,0)bar")
    assert elrc_of(two) == "[00:04.89]<00:04.89>foo<00:05.16>：<00:05.43>\n[00:11.14]<00:11.14>bar<00:11.41>"


def test_lrc_parse_sanitize():
    text = ("[ar:Someone]\n[00:01.00]Artist - Song\n[00:02.00]Composer: Somebody\n"
            "[00:10.00]Hello\n[00:12.00]\n[00:13.00]World\n[00:20.00][00:40.00]Chorus")
    lyrics = lrc.parse(text)
    assert [(l.start, l.text) for l in lyrics.lines] == [
        (10000, "Hello"), (13000, "World"), (20000, "Chorus"), (40000, "Chorus")]


def test_lrc_long_blank_gap_is_kept():
    lyrics = lrc.parse("[00:10.00]Hello\n[00:12.00]\n[00:30.00]World")
    assert [l.text for l in lyrics.lines] == ["Hello", "", "World"]


def test_elrc_round_trip():
    src = "[00:00.37]<00:00.37>Is <00:00.71>this <00:00.99>the <00:01.35>real <00:02.25>life<00:02.99>"
    lyrics = lrc.parse(src)
    assert lyrics.sync == Sync.WORD
    assert elrc_of(lyrics) == src


def test_untimed_text_is_plain():
    lyrics = lrc.parse("[ti:Song]\nFirst line\n\nSecond line")
    assert lyrics.sync == Sync.PLAIN
    assert writer.render_txt(lyrics) == "First line\n\nSecond line\n"


def test_ttml_word_and_background():
    doc = """<tt xmlns="http://www.w3.org/ns/ttml" xmlns:ttm="http://www.w3.org/ns/ttml#metadata"
    xmlns:itunes="http://music.apple.com/lyric-ttml-internal" itunes:timing="Word">
    <head><metadata><iTunesMetadata><translations><translation><text for="L1">Hola</text></translation></translations></iTunesMetadata></metadata></head>
    <body><div><p begin="00:10.500" end="00:12.000" itunes:key="L1"><span begin="00:10.500" end="00:11.000">Hello</span> <span begin="00:11.000" end="00:11.800">world</span><span ttm:role="x-bg"><span begin="00:11.800" end="00:12.000">oh</span></span></p>
    <p begin="1:02.25" end="1:04"><span begin="62.25s" end="63s">Again</span></p></div></body></tt>"""
    lyrics = ttml.parse(doc)
    assert lyrics.sync == Sync.WORD
    assert [l.text for l in lyrics.lines] == ["Hello world (oh)", "Again"]
    assert lyrics.lines[1].start == 62250
    assert writer.render_lrc(lyrics, False) == "[00:10.50]Hello world (oh)\n[01:02.25]Again\n"


def test_ttml_line_synced():
    doc = '<tt xmlns="http://www.w3.org/ns/ttml"><body><div><p begin="5.1" end="7">A line</p><p begin="8" end="9">B line</p></div></body></tt>'
    lyrics = ttml.parse(doc)
    assert lyrics.sync == Sync.LINE
    assert writer.render_lrc(lyrics, False) == "[00:05.10]A line\n[00:08.00]B line\n"


def test_lyricsfile():
    doc = """version: '1.0'
metadata:
  title: T
lines:
- text: Ν' αγνάντευα και
  start_ms: 20
  end_ms: 4699
  words:
  - text: 'Ν'' '
    start_ms: 20
  - text: 'αγνάντευα '
    start_ms: 310
  - text: και
    start_ms: 1000
- text: Second
  start_ms: 31820
  end_ms: 35222
plain: |-
  Ν' αγνάντευα και
"""
    lyrics = lyricsfile.parse(doc)
    assert lyrics.sync == Sync.WORD
    assert writer.render_lrc(lyrics) == "[00:00.02]Ν' αγνάντευα και\n[00:04.70]\n[00:31.82]Second\n[00:35.22]\n"


def test_clean_title_and_albums():
    assert clean_title("Song (Live) - Remastered") == "Song"
    assert clean_title("Song - Live - 2011 Remaster") == "Song"
    assert clean_title("Song-Title") == "Song-Title"
    assert clean_title("Song   (Live)   Version") == "Song Version"
    assert albums_match("Abbey Road (Remastered 2019)", "Abbey Road")
    assert not albums_match("Abbey Road", "Abbey Road (Live)")


def test_stixoi_parsing():
    body = ('1:["$","div",null,{"count":1,"song":{"id":777,"title":"Ένα Τραγούδι","lyrics":"$50",'
            '"singers":["Χάρις Αλεξίου"],"composers":[],"lyricists":[]}}]\n50:Td,Line 1\nLine 2\n').encode()
    song = stixoi.parse_song_page(body, "777")
    assert song["lyrics"] == "Line 1\nLine 2"
    assert stixoi._artist_matches("Νατάσσα Μποφίλιου", ["Μποφίλιου Νατάσα"])
    assert not stixoi._artist_matches("Νατάσσα Μποφίλιου", ["Ρουβάς Σάκης"])
    assert stixoi._title_equal("Ένα τραγούδι", "ΕΝΑ ΤΡΑΓΟΥΔΙ")


def test_genie_parsing():
    lyrics = genie.parse_lyrics('callback({"1500":"second","200":"first"})')
    assert writer.render_lrc(lyrics, False) == "[00:00.20]first\n[00:01.50]second\n"
    rows = genie.parse_candidates('<tr class="list" songid="42"><td class="albumtitle ellipsis" x>  Album  </td></tr>')
    assert rows == [("42", "Album")]


def test_clean_removes_title_header():
    lyrics = parse_qrc("[0,1000]Artist - Song(0,1000)\n[2000,1000]Real(2000,500) line(2500,500)")
    assert [l.text for l in clean(lyrics).lines] == ["Real line"]


def test_plan_and_write(tmp_path: Path):
    lyrics = lrc.parse("[00:00.37]<00:00.37>Is <00:00.71>this<00:01.00>")
    opts = writer.WriteOptions(lrc=True, elrc=True, txt="always")
    files = writer.plan(lyrics, opts)
    assert set(files) == {".lrc", ".elrc", ".txt"}
    audio = tmp_path / "05. Ase Me Na Figo.flac"
    base = writer.target_base(audio, tmp_path, opts)
    written = writer.write(base, files, overwrite=False)
    assert sorted(p.name for p in written) == ["05. Ase Me Na Figo.elrc", "05. Ase Me Na Figo.lrc", "05. Ase Me Na Figo.txt"]
    # only .elrc wanted but lyrics are line-synced -> falls back to .lrc
    line = lrc.parse("[00:01.00]a")
    assert set(writer.plan(line, writer.WriteOptions(lrc=False, elrc=True, txt="never"))) == {".lrc"}
    # plain lyrics with txt never -> nothing
    assert writer.plan(Lyrics.plain("x"), writer.WriteOptions(txt="never")) == {}


def test_output_dir_keeps_structure(tmp_path: Path):
    opts = writer.WriteOptions(output_dir=str(tmp_path / "out"))
    base = writer.target_base(tmp_path / "Artist" / "Album" / "01 Song.mp3", tmp_path, opts)
    assert base == tmp_path / "out" / "Artist" / "Album" / "01 Song"


def test_track_label():
    assert TrackInfo("T", ["A", "B"]).all_artists(" ") == "A B"


def test_cjk_credits_and_placeholders():
    from lexi.engine import is_placeholder
    from lexi.providers.kugou import parse_krc
    lyrics = clean(parse_krc("[0,1000]<0,500,0>词：아이유\n[1000,1000]<0,500,0>작곡：이종훈\n[2000,1000]<0,500,0>Real line"))
    assert [l.text for l in lyrics.lines] == ["Real line"]
    assert is_placeholder(parse_krc("[0,1000]<0,500,0>纯音乐，请欣赏"))
    assert not is_placeholder(lrc.parse("[00:01.00]A\n[00:02.00]B\n[00:03.00]C\n[00:04.00]instrumental break"))


def test_translations_complete():
    from lexi.i18n import EL, EN
    assert set(EN) == set(EL)
    for key in EN:
        assert EN[key].count("{") == EL[key].count("{"), key
