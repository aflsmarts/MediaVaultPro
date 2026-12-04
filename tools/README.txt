ffmpeg.exe and ffprobe.exe live in this folder.

The installer and the portable zip already include them. When running from
source, windows\setup.bat installs ffmpeg with winget, or you can copy
bin\ffmpeg.exe and bin\ffprobe.exe from a Windows build
(https://www.gyan.dev/ffmpeg/builds/, "release essentials") into this folder.
ffmpeg on PATH also works.

Video tools use them for resolution, bitrate and duration (low-quality
detection) and for the --deep animation check. Music tools need them for
audit decode checks, repair, remaster, Shazam on damaged files and recover.

ffmpeg is a separate program licensed under the GPL; see FFMPEG-LICENSE.txt
when it is bundled, and https://ffmpeg.org/legal.html for its source code.
