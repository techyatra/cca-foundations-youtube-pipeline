# CCA-F YouTube automation (infrastructure)

Scaffolding for an automated YouTube pipeline **Claude Certified Architect – Foundations**: Reveal slides, ElevenLabs voice, AHK typing, Whisper subtitles → SRT + ASS, ffmpeg mux, thumbnails, and YouTube upload.

## Requirements

- Python 3.10+ (`pip install -r requirements.txt`)
- Node (optional): `npm install` for frontend vendor scripts
- FFmpeg/ffprobe on `PATH`; AutoHotkey v2 when running typing macros

## Smoke test

From this directory:

```bash
python orchestrator.py --video video_01 --step all --dry-run
```

Configure `config/settings.json`, `voice_config.json`, and per-video assets under `videos/<video_xx>/`.

## Layout

| Path | Role |
|------|------|
| `engine/` | slide_builder, voice_generator, ahk_typer, subtitle_generator, video_assembler, thumbnail_generator, youtube_uploader, obs_gate, orchestrator |
| `config/` | settings, syllabus, voice |
| `templates/` | Reveal/html + thumbnail PNG |
| `videos/` | per-lesson `slides.json`, `script.md`, `timing.json`, etc. |
| `output/uploads/` | rendered finals |
