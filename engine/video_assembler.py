"""FFmpeg glue: mux OBS capture with VO, burn ASS karaoke, add hero lower-thirds + fades."""
from __future__ import annotations
import subprocess
from pathlib import Path
from shutil import which
from typing import Any, Mapping

def ffmpeg_path_quote(path: Path) -> str:
    txt = Path(path).resolve().as_posix().replace("\\", "/")
    if len(txt) > 2 and txt[1] == ":":
        txt = txt[0] + "\\:" + txt[2:]
    return txt.replace("'", "\\'")

def dt_esc(fragment: str) -> str:
    return (
        fragment.replace("\\", "\\\\")
        .replace(":", "\\:")
        .replace("%", "\\%")
        .replace("'", "\\'")
    )

def assemble_final_video(
    *,
    recording_mp4: Path,
    narration_mp3: Path,
    ass_style: Path,
    destination_mp4: Path,
    lower_third: str,
    settings: Mapping[str, Any],
) -> Path:
    if which("ffmpeg") is None or which("ffprobe") is None:
        raise EnvironmentError("Install ffmpeg/ffprobe and ensure they are on PATH.")
    fps = str(int(settings.get("output_fps", 30)))
    res = str(settings.get("output_resolution", "1920x1080")).lower().replace(" ", "")
    width, _, height = res.partition("x")
    probe = subprocess.check_output(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
            str(recording_mp4),
        ],
        text=True,
    ).strip()
    duration = max(0.0, float(probe))
    fade_out = max(0.0, duration - 5.0)
    font = ffmpeg_path_quote(Path(settings.get("font_path_windows") or r"C:\Windows\Fonts\arial.ttf"))
    subs = ffmpeg_path_quote(ass_style)
    caption = dt_esc(lower_third)
    graph = (
        f"[0:v]scale={width}:{height}:force_original_aspect_ratio=decrease,"
        f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2,fps={fps},setpts=PTS-STARTPTS,format=yuv420p,"
        f"fade=t=in:st=0:d=3,fade=t=out:st={fade_out}:d=5[v0];"
        f"[v0]drawtext=fontfile='{font}':text='{caption}':fontcolor=white:fontsize=32:"
        f"box=1:boxcolor=black@0.45:borderw=3:x=(w-text_w)/2:y=h-text_h-115:"
        rf"shadowx=2:shadowy=2:enable='between(t\,0\,10)'[v1];"
        f"[v1]subtitles='{subs}'[v2]"
    )
    destination_mp4.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        "ffmpeg",
        "-y",
        "-i",
        str(recording_mp4),
        "-i",
        str(narration_mp3),
        "-filter_complex",
        graph,
        "-map",
        "[v2]",
        "-map",
        "1:a:0",
        "-c:v",
        "libx264",
        "-preset",
        "medium",
        "-crf",
        "18",
        "-pix_fmt",
        "yuv420p",
        "-r",
        fps,
        "-c:a",
        "aac",
        "-b:a",
        "192k",
        "-shortest",
        str(destination_mp4),
    ]
    subprocess.run(cmd, check=True)
    return destination_mp4.resolve()
