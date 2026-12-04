# Video library tools (Media Library Manager)

Audits, categorises and organises large video libraries.

- **Categorises** every video as Movies, TV Shows, Personal Projects, CCTV or Unsorted, and records why.
- **Finds exact duplicates** with multi-block hashing. Files are grouped by size, then fingerprinted from 8 evenly spaced 4 MB blocks; `--verify full` confirms with a full-file BLAKE2b hash.
- **Separates live-action from animation** using names, folders, fansub tags and genre tags, plus an optional `--deep` frame check with ffmpeg.
- **Isolates low-quality and low-rated films**: below 720p, starved bitrate, CAM/TS/Screener sources, and ratings below 5.5 from `.nfo` files, a ratings CSV or the OMDb API.
- **Safe by default**: audits and previews never move anything. Applying a plan only moves files (nothing is deleted), writes an undo log as it goes, and `undo` puts everything back.

## Where to find it

* **Window:** the *Video library* tab. Run *Audit*, then *Preview organise*, then *Apply plan*.
* **Drag and drop:** `Audit.bat`, `Find-Duplicates.bat`, `Organize-Preview.bat`, `Organize-Apply.bat` and `Undo.bat` in the *Video Tools* folder of the app. Reports go to `%USERPROFILE%\MediaLibrary_Report\`.
* **Command line:** `MediaVaultPro video <command>`.

## Command line

```bat
MediaVaultPro video audit    D:\Videos E:\Movies                  :: report only
MediaVaultPro video dupes    D:\Videos --verify full              :: duplicates only, full-hash confirmed
MediaVaultPro video organize D:\Videos --dest D:\Library          :: preview plan + report
MediaVaultPro video organize D:\Videos --dest D:\Library --apply  :: preview, confirm, move
MediaVaultPro video apply    --plan MediaLibrary_Report\plan.json
MediaVaultPro video undo     --log  MediaLibrary_Report\undo_log.jsonl
```

Useful options: `--deep` (frame-based animation check), `--no-probe` (fast, names only), `--ratings my.csv` (columns `title,year,rating`), `--omdb-key KEY`, `--min-rating 6`, `--config my.json` (see `config.example.json`), `--exclude FOLDER`, `--workers 8`.

## Resulting layout

```
Library\
  Movies\Live-Action\The Great Escape (1963)\The.Great.Escape.1963.1080p.mkv (+ .srt/.nfo)
  Movies\Animation\...
  TV Shows\Live-Action\Breaking Point\Season 02\...
  TV Shows\Animation\Sky Blade\...
  Personal Projects\2023\DCIM\VID_20230714_181500.mp4
  CCTV\2023-11-05\ch01_20231105143000.mp4
  _Review\Duplicates\...     extra copies (the best copy stays in the library)
  _Review\Low Quality\...    CAM/TS, <720p, low bitrate
  _Review\Low Rated\...      rating below the threshold
  _Review\Unsorted\...       no strong clue, please sort by hand
```

When the animation check can't decide, files go into an `Uncertain` folder beside `Animation` and `Live-Action`, and they're listed in the report. Subtitles, `.nfo` files and posters with the same name move with their video.

## How the decisions are made

- **Duplicates.** Different sizes can't be identical, so only same-size files are hashed. The sample fingerprint covers the size and 8 blocks spread across the file, which catches real-world differences while reading about 32 MB per file. With `--verify full`, every group is confirmed byte for byte. The keeper is the copy that isn't named "Copy"/"(1)", is the oldest, and has the shortest path. Hashes are cached, so re-runs are fast.
- **Categories.** Scores come from file and folder names: `S01E02`/`1x02`/`Season 1` for TV; release years and tags (`1080p`, `BluRay`, `x264`) plus feature length for movies; `VID_`, `IMG_`, `GX01`, `DJI_`, `DCIM`, "render" and "final" for personal footage; `ch01_2023...`, `.dav`, and NVR/DVR/Hikvision/Dahua folders for CCTV. Every row in `inventory.csv` lists its reasons.
- **Animation.** Keyword and fansub signals are strong. `--deep` adds a visual score: cel animation has large flat colour regions and few distinct colours, while live action has sensor noise and gradients. Treat it as a strong hint rather than a verdict, and check the *Uncertain* list.

## Notes

- Paths longer than 260 characters need Windows long-path support turned on.
- Moves across drives are copy-then-delete, so they take time on big libraries. Moves on the same drive are instant.
