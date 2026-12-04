# Lexi

Downloads lyrics for a music folder on Windows, using the same providers as the
[Navidrome lyrics plugin](https://github.com/J0R6IT0/navidrome-lyrics-plugin):
LRCLIB, lrcmux, lrc.red, Unison, BiniLyrics, NetEase, KuGou, QQ Music,
stixoi.info, Genie Music and lyrics.ovh.

## Use

1. Download `Lexi.exe` from the latest build or release.
2. Pick your music folder, choose providers and file types, press **Start**.

Lyrics are saved next to each song with the same name (`Song.flac` gets
`Song.lrc`), or in another folder with the same subfolders.

- `.lrc` line-by-line, read by Plex and most players.
- `.elrc` word-by-word, read by Navidrome. Only written when a provider has word timing.
- `.txt` plain lyrics.

## Good to know

- Songs need title and artist tags. Without them Lexi tries the file name (`Artist - Title`).
- Songs that already have lyrics files are skipped unless you turn that off.
- Songs with no lyrics found are skipped on later runs for 7 days (Matching tab).
- Windows SmartScreen may warn the first time, because the exe is not signed.
- Settings live in `%APPDATA%\Lexi`.

## Command line

```
Lexi.exe run "D:\Music"
Lexi.exe probe --artist "Queen" --title "Bohemian Rhapsody" --duration 355
```

`run` uses the settings saved by the window. `probe` shows what every provider returns for one song.
