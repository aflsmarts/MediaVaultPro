Optional: put ffprobe.exe and ffmpeg.exe in this folder.

With them, Media Library Manager reads resolution, bitrate and duration
(needed for low-quality detection and better categorising) and can sample
frames for the --deep animation check. Without them it still works from
file names and sizes, and duplicate detection is unaffected.

Download a Windows build (the "essentials" zip is enough) from
https://www.gyan.dev/ffmpeg/builds/ or https://github.com/BtbN/FFmpeg-Builds/releases
and copy bin\ffprobe.exe and bin\ffmpeg.exe here. ffmpeg on PATH also works.
