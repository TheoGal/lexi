<p align="center">
  <img src="assets/lexi.png" width="128" alt="Lexi">
</p>

<h1 align="center">Lexi</h1>

<p align="center"><a href="#ελληνικά">Ελληνικά</a></p>

<p align="center">
  <img src="assets/screenshot-en.png" alt="Lexi screenshot">
</p>

> Vibe-coded: this app was written with AI (Claude), tested and directed by me.

Downloads lyrics for a music folder on Windows, using the same providers as the
[Navidrome lyrics plugin](https://github.com/J0R6IT0/navidrome-lyrics-plugin):
lrcmux (which itself searches Genius, Deezer, KuGou, LRCLIB, NetEase and
YouTube Music), LRCLIB, NetEase, KuGou, QQ Music, Unison, lrc.red, BiniLyrics,
lyrics.ovh, stixoi.info (Greek) and Genie Music (Korean).

## Why

Most lyrics tools don't care about Greek music. They search a couple of
international databases, find nothing for a lot of Greek songs, and none of
them use stixoi.info. Lexi asks 13 sources, including stixoi.info, and
saves the lyrics as files your player can use.

## Use

1. Download [Lexi.exe](https://github.com/TheoGal/lexi/releases/latest/download/Lexi.exe) from the [latest release](https://github.com/TheoGal/lexi/releases/latest).
2. Pick your music folder, choose providers and file types, press **Start**.

Lyrics are saved next to each song with the same name (`Song.flac` gets
`Song.lrc`), or in another folder with the same subfolders.

- `.lrc` line-by-line, read by Plex and most players.
- `.elrc` word-by-word, read by Navidrome. Only written when a provider has word timing.
- `.txt` plain lyrics.

## Good to know

- Portable: a single exe, nothing to install. It only keeps its settings in `%APPDATA%\Lexi`.
- Songs need title and artist tags. Without them Lexi tries the file name (`Artist - Title`).
- stixoi.info only matches songs whose title tag is in Greek.
- Songs that already have lyrics files are skipped unless you turn that off.
- Songs with no lyrics found are skipped on later runs for 7 days (Matching tab).
- Windows SmartScreen may warn the first time, because the exe is not signed: click **More info**, then **Run anyway**.
- Light and dark theme, English and Greek interface.

## Command line

```
Lexi.exe run "D:\Music"
Lexi.exe probe --artist "Queen" --title "Bohemian Rhapsody" --duration 355
```

`run` uses the settings saved by the window. `probe` shows what every provider returns for one song.

---

## Ελληνικά

<p align="center">
  <img src="assets/screenshot-el.png" alt="Στιγμιότυπο του Lexi">
</p>

> Vibe-coded: η εφαρμογή γράφτηκε με τη βοήθεια AI (Claude), με δική μου καθοδήγηση και δοκιμές.

Κατεβάζει στίχους για έναν φάκελο μουσικής στα Windows, από τις ίδιες πηγές με το
[Navidrome lyrics plugin](https://github.com/J0R6IT0/navidrome-lyrics-plugin):
lrcmux (που ψάχνει με τη σειρά του σε Genius, Deezer, KuGou, LRCLIB, NetEase και
YouTube Music), LRCLIB, NetEase, KuGou, QQ Music, Unison, lrc.red, BiniLyrics,
lyrics.ovh, stixoi.info (ελληνικά) και Genie Music (κορεάτικα).

### Γιατί

Τα περισσότερα προγράμματα στίχων δεν νοιάζονται για την ελληνική μουσική.
Ψάχνουν σε δυο-τρεις διεθνείς βάσεις, δεν βρίσκουν τίποτα για πολλά ελληνικά
τραγούδια, και κανένα δεν χρησιμοποιεί το stixoi.info. Το Lexi ρωτάει 13
πηγές, μαζί και το stixoi.info, και αποθηκεύει τους στίχους σε αρχεία που
διαβάζει το πρόγραμμα αναπαραγωγής σας.

### Χρήση

1. Κατεβάστε το [Lexi.exe](https://github.com/TheoGal/lexi/releases/latest/download/Lexi.exe) από την [τελευταία έκδοση](https://github.com/TheoGal/lexi/releases/latest).
2. Επιλέξτε τον φάκελο μουσικής, τους παρόχους και τα αρχεία που θέλετε και πατήστε **Έναρξη**.

Οι στίχοι αποθηκεύονται δίπλα σε κάθε τραγούδι με το ίδιο όνομα (το `Song.flac`
παίρνει `Song.lrc`), ή σε άλλο φάκελο με τους ίδιους υποφακέλους.

- `.lrc` ανά γραμμή, το διαβάζουν το Plex και τα περισσότερα players.
- `.elrc` λέξη-λέξη, το διαβάζει το Navidrome. Γράφεται μόνο όταν ο πάροχος έχει συγχρονισμό ανά λέξη.
- `.txt` απλό κείμενο.

### Καλό να ξέρετε

- Φορητή (portable): ένα μόνο exe, χωρίς εγκατάσταση. Κρατάει μόνο τις ρυθμίσεις της στο `%APPDATA%\Lexi`.
- Τα τραγούδια χρειάζονται tags τίτλου και καλλιτέχνη. Αν λείπουν, το Lexi δοκιμάζει το όνομα του αρχείου (`Καλλιτέχνης - Τίτλος`).
- Το stixoi.info βρίσκει μόνο τραγούδια με τίτλο γραμμένο στα ελληνικά.
- Τα τραγούδια που έχουν ήδη αρχεία στίχων παραλείπονται, εκτός αν το αλλάξετε.
- Τα τραγούδια χωρίς στίχους παραλείπονται στις επόμενες φορές για 7 ημέρες (καρτέλα Αντιστοίχιση).
- Το Windows SmartScreen μπορεί να εμφανίσει προειδοποίηση την πρώτη φορά, γιατί το exe δεν είναι υπογεγραμμένο: πατήστε **Περισσότερες πληροφορίες** και μετά **Εκτέλεση οπωσδήποτε**.
- Φωτεινό και σκούρο θέμα, ελληνικό και αγγλικό περιβάλλον.

### Γραμμή εντολών

```
Lexi.exe run "D:\Music"
Lexi.exe probe --artist "Queen" --title "Bohemian Rhapsody" --duration 355
```

Το `run` χρησιμοποιεί τις ρυθμίσεις του παραθύρου. Το `probe` δείχνει τι επιστρέφει κάθε πάροχος για ένα τραγούδι.
