"""Whisper-heavy `.srt` authoring plus karaoke-styled `.ass` sidecars."""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable, Iterator, Mapping

_WS_RE = re.compile(r"\s+")


@dataclass(frozen=True)
class WhisperWord:
    """Single spoken token anchored to Whisper `word` timelines."""

    text: str
    start_s: float
    end_s: float


def _kara_tag(duration_cs: int) -> str:
    """Return an `{\\kNN}` ASS karaoke snippet without malformed Python escapes."""
    return "{" + "\\" + f"k{duration_cs}" + "}"


def transcribe_words(*, mp3_path: Path, whisper_model: str = "medium") -> list[WhisperWord]:
    """Load Whisper locally and emit cleaned `WhisperWord` rows."""
    import whisper

    resolved = mp3_path.resolve()


    bundle = whisper.load_model(whisper_model)


    job = bundle.transcribe(str(resolved), word_timestamps=True, verbose=False, fp16=False)



    stash: list[WhisperWord] = []





    for seg in job.get("segments") or []:






        for blob in seg.get("words") or []:




            if not isinstance(blob, Mapping):


                continue




            utterance = blob.get("word")




            if not isinstance(utterance, str) or not utterance.strip():






                continue



            onset = float(blob.get("start", 0.0))


            tail_blob = blob.get("end")

            tail_float = float(tail_blob) if tail_blob is not None else onset

            stash.append(WhisperWord(utterance.strip(), onset, max(tail_float, onset)))






    stash.sort(key=lambda w: (w.start_s, w.end_s))



    merged: list[WhisperWord] = []





    for w in stash:






        if merged and merged[-1].text == w.text and abs(w.start_s - merged[-1].start_s) < 1e-4:


            continue


        merged.append(w)



    return merged


def fmt_srt(seconds: float) -> str:


    milli = max(0, int(round(seconds * 1000.0)))


    frac = milli % 1000


    secs = (milli // 1000) % 60


    mins = (milli // 60_000) % 60


    hrs = milli // 3_600_000


    return f"{hrs:02d}:{mins:02d}:{secs:02d},{frac:03d}"



def fmt_ass(seconds: float) -> str:


    ticks = max(0, int(math.floor(seconds * 100.0 + 0.5)))

    cs = ticks % 100


    aggregated = ticks // 100




    secs = aggregated % 60


    mins = (aggregated // 60) % 60




    hrs = aggregated // 3600


    return f"{hrs}:{mins:02}:{secs:02}.{cs:02}"



def _scrub(surface: str) -> str:


    surface = surface.replace("\r\n", "\n").replace("\r", "\n")


    surface = _WS_RE.sub(" ", surface)


    surface = surface.replace("\\", "＼").replace("{", "｛").replace("}", "｝")


    surface = surface.replace(",", "，")


    return surface.strip()


def _line_budget(snippet_words: Iterable[WhisperWord]) -> int:
    shards = [_scrub(w.text) for w in snippet_words if w.text.strip()]
    return 0 if not shards else len(" ".join(shards))


def iter_cues(
    words: list[WhisperWord],
    *,
    max_chars: int = 42,
    max_lines: int = 2,
) -> Iterator[tuple[list[WhisperWord], list[WhisperWord]]]:
    """Pack tokens into ≤2 subtitle rows respecting *max_chars* per row."""

    if max_lines not in (1, 2):
        raise ValueError("Subtitle packer only supports max_lines ∈ {1, 2}")

    i = 0
    n = len(words)
    while i < n:
        row_top: list[WhisperWord] = []
        row_bot: list[WhisperWord] = []
        anchor = i
        while i < n:
            trial_top = row_top + [words[i]]
            if _line_budget(trial_top) <= max_chars:
                row_top.append(words[i])
                i += 1
                continue
            if max_lines == 1:
                break
            trial_bot = row_bot + [words[i]]
            if _line_budget(trial_bot) <= max_chars:
                row_bot.append(words[i])
                i += 1
                continue
            break
        if not row_top and i < n:
            row_top.append(words[i])
            i += 1
        if i == anchor and row_top:
            i += 1
        yield row_top, row_bot


def karaoke_line(tokens: list[WhisperWord]) -> str:

    """Serialize karaoke spans using ASS k-duration tagging."""
    parts: list[str] = []
    total = len(tokens)
    for idx, tok in enumerate(tokens):
        dwell = max(8, min(240, int(round((tok.end_s - tok.start_s) * 100))))
        parts.append(_kara_tag(dwell) + _scrub(tok.text))
        if idx + 1 < total:
            nxt = tokens[idx + 1]
            gap_s = max(0.0, float(nxt.start_s - tok.end_s))
            spacer = max(2, min(120, int(round(gap_s * 100))))
            parts.append(_kara_tag(spacer) + " ")
    return "".join(parts)


def render_srt(words: list[WhisperWord]) -> str:
    """Produce UTF-8 `.srt` with ≤2 wrapped rows capped at ~42 glyphs each."""

    out: list[str] = []
    idx = 1
    for top, bot in iter_cues(words):
        if not top:
            continue
        seq = top + bot if bot else top
        t0 = float(seq[0].start_s)
        t1 = max(float(w.end_s for w in seq), t0 + 0.12)
        line_one = " ".join(_scrub(w.text) for w in top)
        body = line_one if not bot else line_one + "\n" + " ".join(_scrub(w.text) for w in bot)
        out.append(f"{idx}\n{fmt_srt(t0)} --> {fmt_srt(t1)}\n{body}\n")
        idx += 1
    return "\n".join(out).rstrip() + "\n"


def render_ass(words: list[WhisperWord], *, meta_title: str = "CCA-F subtitles") -> str:
    """Produce UTF-8 `.ass` with karaoke tagging and authoring-friendly defaults."""
    header_lines = (
        "[Script Info]",
        f"; {meta_title}",
        "ScriptType: v4.00+",

        "PlayResX: 1920",

        "PlayResY: 1080",

        "",
        "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, "
        "BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, "
        "Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding",
        # Primary=white, Secondary=gold karaoke, OutlineColour black, translucent BackColour box
        "Style: Default,Inter,22,&H00FFFFFF,&H0000D7FF,&H00000000,&H96101010,0,0,0,0,100,100,0,0,4,"
        "2,6,2,140,140,60,1",
        "",
        "[Events]",
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",

    )

    dialogs: list[str] = []

    for top, bot in iter_cues(words):
        if not top:
            continue
        cue = top + bot if bot else top
        t_start = float(cue[0].start_s)
        t_finish = max(float(tok.end_s for tok in cue), t_start + 0.08)
        text = karaoke_line(top)
        if bot:
            text = text + "\\N" + karaoke_line(bot)


        dialogs.append(f"Dialogue: 0,{fmt_ass(t_start)},{fmt_ass(t_finish)},Default,,140,140,60,,,{text}")

    return "\n".join(header_lines) + "\n" + "\n".join(dialogs) + ("\n" if dialogs else "\n")


def synthesize_sidecars(
    *,
    audio_mp3: Path,
    srt_destination: Path,
    ass_destination: Path,
    whisper_model: str = "medium",
    meta_title: str = "CCA-F subtitles",
) -> tuple[Path, Path]:
    """

    Whisper the ElevenLabs track and emit paired subtitle files.



    """

    spans = transcribe_words(mp3_path=audio_mp3, whisper_model=whisper_model)

    payload_srt = render_srt(spans)

    payload_ass = render_ass(spans, meta_title=meta_title)





    for target, corpus in (
        (srt_destination, payload_srt),
        (ass_destination, payload_ass),

    ):


        target.parent.mkdir(parents=True, exist_ok=True)


        target.write_text(corpus, encoding="utf-8")



    return srt_destination, ass_destination






