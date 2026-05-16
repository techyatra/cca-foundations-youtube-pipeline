"""CCA-F CLI: syllabus-aware lesson paths, ordered pipeline steps, and --dry-run rehearsal."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Callable, Iterable, Mapping

COURSE_ROOT = Path(__file__).resolve().parents[1]

PIPELINE_ORDER: tuple[str, ...] = (
    "slides",
    "voice",
    "ahk",
    "subtitles",
    "assemble",
    "thumbnail",
    "youtube",
)


def _read_json(path: Path) -> Mapping[str, Any]:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise FileNotFoundError(f"Required JSON missing: `{path}`") from exc


def _resolved_under(root: Path, raw: str) -> Path:
    candidate = Path(raw)
    return candidate.resolve() if candidate.is_absolute() else (root / raw).resolve()


def _syllabus_entry(syllabus: Mapping[str, Any], video_id: str) -> Mapping[str, Any]:
    bucket = syllabus.get("videos")
    if not isinstance(bucket, list):
        raise ValueError("`course_syllabus.json` must contain a videos array.")
    for row in bucket:
        if isinstance(row, Mapping) and str(row.get("video_id")) == video_id:
            return row
    raise KeyError(f"Unknown video `{video_id}` - add it to course_syllabus.json.")


def _expand_steps(requested: str) -> tuple[str, ...]:
    return PIPELINE_ORDER if requested == "all" else (requested,)


def _warn_missing(path: Path) -> None:
    if not path.exists():
        print(f"[warn] expected artifact missing `{path}` - add before a real run.")


def main(argv: Iterable[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="CCA-F automation orchestrator")
    parser.add_argument("--video", required=True, help="Folder slug, e.g. video_01")
    parser.add_argument(
        "--step",
        choices=(*PIPELINE_ORDER, "all"),
        default="all",
        help="Run a single engine stage or everything in PIPELINE_ORDER.",
    )
    parser.add_argument("--dry-run", action="store_true", help="Print intentions; skip I/O-heavy work.")
    parser.add_argument("--skip-obs-gate", action="store_true", help="Skip OBS recording websocket check.")
    parser.add_argument("--obs-host", default="127.0.0.1")
    parser.add_argument("--whisper-model", default="medium")
    args = parser.parse_args(list(argv) if argv is not None else None)

    settings = _read_json(COURSE_ROOT / "config" / "settings.json")
    syllabus = _read_json(COURSE_ROOT / "config" / "course_syllabus.json")
    voice_cfg = _read_json(COURSE_ROOT / "config" / "voice_config.json")
    steps = _expand_steps(str(args.step))
    video_slug = str(args.video).strip().rstrip("/\\")
    if not video_slug:
        raise SystemExit("Empty --video value.")
    meta = _syllabus_entry(syllabus, video_slug)
    rec_root = _resolved_under(COURSE_ROOT, str(settings.get("recordings_path") or "./videos"))
    video_dir = (rec_root / video_slug).resolve()
    out_root = _resolved_under(COURSE_ROOT, str(settings.get("output_path") or "./output/uploads"))
    font_path = _resolved_under(COURSE_ROOT, str(settings["font_path_windows"]))
    client_secret = _resolved_under(
        COURSE_ROOT,
        str(settings.get("youtube_client_secret_path") or "./config/client_secret.json"),
    )
    whisper_model = str(args.whisper_model)
    dry = bool(args.dry_run)
    palette = syllabus.get("domain_palette")
    palette_map: Mapping[str, Any] = palette if isinstance(palette, Mapping) else {}

    paths: Mapping[str, Path] = {
        "slides_json": video_dir / "slides.json",
        "script_md": video_dir / "script.md",
        "timing_json": video_dir / "timing.json",
        "typing_blocks_json": video_dir / "typing_blocks.json",
        "deck_html": video_dir / "deck.html",
        "voice_mp3": video_dir / "narration.mp3",
        "ahk_macro": video_dir / "typing_macro.ahk",
        "captions_srt": video_dir / "captions.srt",
        "captions_ass": video_dir / "captions.ass",
        "obs_recording_mp4": video_dir / "recording.mp4",
        "final_mp4": out_root / f"{video_slug}_final.mp4",
        "thumbnail_jpg": video_dir / "thumbnail.jpg",
        "thumb_template_png": COURSE_ROOT / "templates" / "thumbnail_template.png",
    }

    print(f"[orchestrator] course root `{COURSE_ROOT}`")
    print(f"[orchestrator] video dir `{video_dir}`")

    handler_map: dict[str, Callable[[], None]] = {
        "slides": lambda: _step_slides(paths, dry=dry),
        "voice": lambda: _step_voice(paths, voice_cfg=voice_cfg, settings=settings, dry=dry),
        "ahk": lambda: _step_ahk(
            paths,
            settings=settings,
            dry=dry,
            skip_obs_gate=bool(args.skip_obs_gate),
            obs_host=str(args.obs_host),
            obs_port=int(settings.get("obs_websocket_port") or 4455),
            obs_password=str(settings.get("obs_websocket_password") or ""),
        ),
        "subtitles": lambda: _step_subtitles(paths, whisper_model=whisper_model, meta=meta, dry=dry),
        "assemble": lambda: _step_assemble(paths, settings=settings, meta=meta, dry=dry),
        "thumbnail": lambda: _step_thumbnail(paths, syllabus_palette=palette_map, meta=meta, font_path=font_path, dry=dry),
        "youtube": lambda: _step_youtube(paths, client_secret=client_secret, meta=meta, dry=dry),
    }
    for name in steps:
        handler_map[name]()
    print("[orchestrator] done")
    return 0


def _step_slides(paths: Mapping[str, Path], *, dry: bool) -> None:
    slides_json = paths["slides_json"]
    _warn_missing(slides_json)
    if dry:
        print(f"[dry-run] would build Reveal deck from `{slides_json}` -> `{paths['deck_html']}`")
        return
    from engine.slide_builder import build_deck_from_path

    deck = build_deck_from_path(slides_json)
    print(f"[slides] deck written `{deck}`")


def _step_voice(paths: Mapping[str, Path], *, voice_cfg: Mapping[str, Any], settings: Mapping[str, Any], dry: bool) -> None:
    md = paths["script_md"]
    mp3 = paths["voice_mp3"]
    _warn_missing(md)
    if dry:
        snippet = (
            md.read_text(encoding="utf-8")[:420].replace("\n", " ")
            if md.is_file()
            else "<script.md missing>"
        )
        print(f"[dry-run] ElevenLabs would render `{md}` (~{snippet!r}) -> `{mp3}`")
        return
    from engine.voice_generator import synthesize_to_mp3

    key = str(settings.get("elevenlabs_api_key") or "")
    out = synthesize_to_mp3(
        script_md_path=md,
        out_mp3_path=mp3,
        elevenlabs_api_key=key,
        voice_cfg=voice_cfg,
    )
    print(f"[voice] mp3 `{out}`")


def _step_ahk(
    paths: Mapping[str, Path],
    *,
    settings: Mapping[str, Any],
    dry: bool,
    skip_obs_gate: bool,
    obs_host: str,
    obs_port: int,
    obs_password: str,
) -> None:
    timing = paths["timing_json"]
    block_map = paths["typing_blocks_json"]
    out_ahk = paths["ahk_macro"]
    video_dir = timing.parent
    _warn_missing(timing)
    if dry:
        print(f"[dry-run] would emit AHK macro `{out_ahk}` from `{timing}` (OBS gate skipped)")
        return
    if not skip_obs_gate:
        from engine.obs_gate import obs_recording_active

        try:
            live = obs_recording_active(host=obs_host, port=obs_port, password=obs_password)
        except Exception as exc:
            raise RuntimeError(
                "OBS WebSocket unreachable - open OBS, enable WebSocket server, and retry."
            ) from exc
        if not live:
            raise RuntimeError("OBS is not recording; start recording before generating the typing macro.")
    from engine.ahk_typer import build_auto_hotkey_script

    built = build_auto_hotkey_script(
        timing_json=timing,
        video_dir=video_dir,
        out_script=out_ahk,
        settings=settings,
        block_map_json=block_map if block_map.is_file() else None,
    )
    print(f"[ahk] macro `{built}`")


def _step_subtitles(paths: Mapping[str, Path], *, whisper_model: str, meta: Mapping[str, Any], dry: bool) -> None:
    audio = paths["voice_mp3"]
    _warn_missing(audio)
    if dry:
        print(f"[dry-run] Whisper('{whisper_model}') `{audio}` -> SRT + ASS pair")
        return
    from engine.subtitle_generator import synthesize_sidecars

    pair = synthesize_sidecars(
        audio_mp3=audio,
        srt_destination=paths["captions_srt"],
        ass_destination=paths["captions_ass"],
        whisper_model=whisper_model,
        meta_title=str(meta.get("title") or "CCA-F"),
    )
    print(f"[subtitles] sidecars `{pair[0]}` `{pair[1]}`")


def _step_assemble(paths: Mapping[str, Path], *, settings: Mapping[str, Any], meta: Mapping[str, Any], dry: bool) -> None:
    rec = paths["obs_recording_mp4"]
    narration = paths["voice_mp3"]
    styled = paths["captions_ass"]
    dest = paths["final_mp4"]
    caption = str(meta.get("title") or "CCA-F Lesson")
    if dry:
        for p in (rec, narration, styled):
            _warn_missing(p)
        print(
            "[dry-run] ffmpeg would mux + burn karaoke + fades -> "
            f"`{dest}` (lower-third `{caption[:96]}`)"
        )
        return
    for lbl, pth in ("OBS capture", rec), ("narration", narration), ("ASS karaoke", styled):
        if not pth.exists():
            raise FileNotFoundError(f"{lbl} missing: `{pth}`")
    from engine.video_assembler import assemble_final_video

    out = assemble_final_video(
        recording_mp4=rec,
        narration_mp3=narration,
        ass_style=styled,
        destination_mp4=dest,
        lower_third=caption,
        settings=settings,
    )
    print(f"[assemble] `{out}`")


def _step_thumbnail(
    paths: Mapping[str, Path],
    *,
    syllabus_palette: Mapping[str, Any],
    meta: Mapping[str, Any],
    font_path: Path,
    dry: bool,
) -> None:
    from engine.thumbnail_generator import compose_thumbnail

    jpeg = compose_thumbnail(
        syllabus_entry=meta,
        course_palette=syllabus_palette,
        template_img=paths["thumb_template_png"],
        font_path_windows=font_path,
        destination=paths["thumbnail_jpg"],
        dry_run=dry,
    )
    print(f"[thumbnail] `{jpeg}`")


def _step_youtube(paths: Mapping[str, Path], *, client_secret: Path, meta: Mapping[str, Any], dry: bool) -> None:
    video = paths["final_mp4"]
    thumb = paths["thumbnail_jpg"]
    _warn_missing(video)
    _warn_missing(thumb)
    _warn_missing(client_secret)
    topics = meta.get("topics")
    bullets = "\n".join(f"- {t}" for t in topics) if isinstance(topics, list) else ""
    body = str(meta.get("title") or "CCA-F Lesson") + "\n\n" + (
        bullets or "_Add description copy before publishing._"
    )
    if dry:
        print(f"[dry-run] would OAuth-upload `{video}` with thumbnail `{thumb}`")
        return
    from engine.youtube_uploader import upload_video_resumable

    vid_id = upload_video_resumable(
        client_secret_json=client_secret,
        video_path=video,
        title=str(meta.get("title") or "CCA-F Lesson"),
        description=body,
        tags=(),
        dry_run=False,
    )
    print(f"[youtube] upload complete id=`{vid_id}`")


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        print("\n[orchestrator] interrupted", file=sys.stderr)
        raise SystemExit(130) from None
