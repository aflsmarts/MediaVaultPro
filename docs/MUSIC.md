# Music tools (music-metadata-remaster)

A Windows tool for cleaning up big MP3/audio collections such as Tamil film music, Islamic nasheeds and car pendrive playlists. It can:

| Step | Command | What it does |
|---|---|---|
| Audit | `audit` | Read-only report (CSV + JSON) covering format, bitrate, sample rate, ID3 version, missing tags and cover art, rip-site junk, garbled text (mojibake), decode errors and exact duplicates. Duplicates are matched on the audio payload, so copies with different tags still count. |
| Identify | `identify` | Shazam audio fingerprinting (`shazamio`) for untagged or garbled songs. Results are cached under `_mmr\identify.json`. |
| Tag | `tag` | Removes junk such as `[Masstamilan.com]` and `www.StarMusiQ.com`, fixes mojibake (`à®µ...` becomes `வ...`), fills gaps from Shazam and then from the filename, and writes universal ID3v2.3 (UTF-16) plus an ID3v1.1 tag with transliterated text. |
| Rename | `rename` | Gives files Windows-safe names like `Artist - Title.mp3`, with optional `Album (Year)\` folders. |
| Repair | `repair` | Fixes files that fail a full decode. It tries a lossless remux first and re-encodes only if that fails. Originals are backed up. |
| Recover | `recover` | Uses yt-dlp to re-download songs that are corrupt beyond repair, or that you list by name. It picks the result whose length best matches the original, then converts it to 192k MP3 and tags it. |
| Remaster | `remaster` | Converts to MP3 **192 kbps / 44.1 kHz stereo** (LAME, with the high-quality soxr resampler when your ffmpeg has it). Optional two-pass EBU R128 loudness normalisation, then the tags are carried across. |
| Pendrive | `pendrive` | Makes a car-stereo copy: sorted sequential writes (cars play in write order), numbered short ASCII names, 99 files per folder and an `.m3u` per folder. |
| Undo | `undo` | Reverses the last applied command, whether it renamed files, rewrote tags or repaired/remastered files in place. |
| All | `run` | Runs audit, identify, tag, rename and remaster in that order. |

**Every command only previews by default.** Nothing changes until you add `--apply`. Reports, the cache, the change journal and backups go in a `_mmr` folder inside your library.

## Where to find it

* **Window:** the *Music* tab of MediaVault Pro. Every button is a preview until you tick *Apply changes*.
* **Drag and drop:** the numbered files in the *Music Tools* folder of the app (`windows\music\` in the source).
* **Command line:** `MediaVaultPro music <command>`, or `mmr.bat <command>` from the *Music Tools* folder.

ffmpeg and ffprobe are bundled with the installer and the portable zip.

## Easy mode: drag and drop

Drag a music folder onto any of the numbered files in *Music Tools*:

1. `1 Audit (read-only).bat`
2. `2 Identify with Shazam.bat`
3. `3 Fix tags and names (preview then apply).bat` asks for a profile, shows the preview and then asks Y/N
4. `4 Repair damaged files.bat`
5. `5 Remaster to 192k 44.1kHz.bat` writes to `<folder> (remastered)` and leaves the originals untouched
6. `6 Make car pendrive.bat`

## Command line

```bat
MediaVaultPro music audit    "D:\Music\Tamil"
MediaVaultPro music identify "D:\Music\Tamil"
MediaVaultPro music tag      "D:\Music\Tamil" --profile tamil            &REM preview
MediaVaultPro music tag      "D:\Music\Tamil" --profile tamil --apply
MediaVaultPro music rename   "D:\Music\Tamil" --profile tamil --apply   &REM Album (Year)\Artist - Title.mp3
MediaVaultPro music repair   "D:\Music\Tamil" --report "D:\Music\Tamil\_mmr\audit-latest.csv" --apply
MediaVaultPro music recover  "D:\Music\Tamil" --report "D:\Music\Tamil\_mmr\audit-latest.csv"
MediaVaultPro music recover  "D:\Music\Nasheeds" --list wanted.txt --profile nasheed --apply
MediaVaultPro music remaster "D:\Music\Tamil" --normalize --apply      &REM -> "D:\Music\Tamil (remastered)"
MediaVaultPro music pendrive "D:\Music\Tamil (remastered)" E:\ --profile car --apply
MediaVaultPro music undo     "D:\Music\Tamil" --apply
MediaVaultPro music --help
```

### Profiles

| Profile | Effect |
|---|---|
| `default` | `Artist - Title`, no folder changes |
| `tamil` | Default genre `Tamil Film`, sets album artist, folders `Movie (Year)` |
| `nasheed` | Default genre `Nasheed`, folders by artist |
| `car` | Loudness normalisation, ASCII-only names of 64 characters or fewer, 300 px cover art |

`MediaVaultPro music init-config settings.json` writes every setting so you can edit it, for example the bitrate, the LUFS target, the rename templates, extra junk patterns or the number of files per pendrive folder. Use the file with `--config settings.json`.

Rename templates can use `{title} {artist} {album} {albumartist} {year} {genre} {track} {disc} {composer}`.

## Notes

* **Why ID3v2.3 + v1:** Windows Explorer, Android, iOS and most car head units read v2.3. Many of them mishandle v2.4, and older stereos read only v1. ID3v1 cannot hold Tamil or Arabic script, so the v1 copy is transliterated (`வாத்தி` becomes `vaatti`). The full Unicode text stays in v2.3.
* **Re-encoding does not restore quality.** A 96/128 kbps file converted to 192 kbps gains no detail. What it gains is a uniform format that every car plays, plus even volume with `--normalize`. The audit and remaster preview flag these sources.
* **Shazam** needs internet. Only the locally computed fingerprint is sent. If a lookup fails (offline, rate-limited), it is retried automatically on the next run. Damaged files are decoded through ffmpeg first.
* **yt-dlp:** use `recover` only for music you own or may lawfully download where you live. Run `pip install -U yt-dlp` (or rebuild the EXE) when YouTube changes break it.
* **Safety:** `tag` journals the old text tags. `rename` journals every move. In-place `repair` and `remaster --inplace` copy originals to `_mmr\backup\<run>\` first. `undo` uses all of these.

## Tests

```bat
py -m unittest discover -s tests
```
