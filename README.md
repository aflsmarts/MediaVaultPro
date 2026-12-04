# MediaVault Pro

One Windows app for tidying up big media collections.

| Tab | What it does |
|---|---|
| **Video library** | Audits and organises video libraries into Movies, TV Shows, Personal Projects and CCTV. Finds exact duplicates with multi-block hashing, separates live action from animation, and moves low-quality or low-rated films to a review folder. [Details](docs/VIDEO.md) |
| **Music** | Audits, identifies (Shazam), tags (ID3v2.3 + ID3v1), renames, repairs, recovers (yt-dlp) and remasters MP3 collections to 192 kbps / 44.1 kHz. It also builds car-pendrive copies, with profiles for Tamil film music and nasheeds. [Details](docs/MUSIC.md) |

Everything is **preview first**. Nothing moves or changes until you choose Apply, every change is logged, and Undo reverses it.

## Install

Download from the [Releases page](../../releases/latest):

- **`MediaVaultPro-<version>-setup-win64.exe`: installer.** It installs for your user without admin rights; choose "all users" in the first dialog to install for everyone. It adds Start menu shortcuts, an optional desktop icon, and an optional *Add to PATH* for the command line. Uninstall it from *Settings > Apps*.
- **`MediaVaultPro-<version>-portable-win64.zip`: portable.** Unzip it anywhere, including a USB stick, and run `MediaVaultPro.exe`. Nothing is installed, and you delete the folder to remove it.

Both include ffmpeg and ffprobe, so there's nothing else to install. Windows 10/11 64-bit is required.

Windows SmartScreen may warn about an unsigned app the first time it runs. Click *More info > Run anyway*.

## Use

- **Window:** start *MediaVault Pro* from the Start menu, or run `MediaVaultPro.exe`. It has a *Video library* tab and a *Music* tab.
- **Drag and drop:** the app folder has *Video Tools* and *Music Tools* folders. Drop a folder onto any `.bat` file in them.
- **Command line:**

```bat
MediaVaultPro video audit    D:\Videos
MediaVaultPro video organize D:\Videos --dest D:\Library          :: preview
MediaVaultPro video organize D:\Videos --dest D:\Library --apply
MediaVaultPro music audit    "D:\Music\Tamil"
MediaVaultPro music tag      "D:\Music\Tamil" --profile tamil --apply
MediaVaultPro music remaster "D:\Music\Tamil" --normalize --apply
MediaVaultPro video --help   /   MediaVaultPro music --help
```

## Build from source

Requires Python 3.10+.

```bat
windows\setup.bat              :: venv + dependencies + ffmpeg
windows\Start-MediaVaultPro.bat
windows\build_exe.bat          :: dist\MediaVaultPro\, portable zip, installer (needs Inno Setup 6)
py -m unittest discover -s tests
```

Every push and pull request runs the *Windows build* GitHub Action. It builds the app, the portable zip and the installer, smoke-tests them, and attaches them to the run. Pushing a `v*` tag (e.g. `v1.0.0`) also publishes them as a GitHub Release.

## Project layout

```
mediavault/      the app: window with both tabs and the single command line
medialib/        video library engine
musicremaster/   music engine
windows/         launchers (video\, music\), setup and build scripts
packaging/       PyInstaller entry, build.ps1, Inno Setup script
tests/           unit tests for both engines
```

ffmpeg is a separate program licensed under the GPL, and it is bundled unchanged in `tools\`. See https://ffmpeg.org/legal.html.
