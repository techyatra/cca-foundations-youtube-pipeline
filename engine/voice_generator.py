"""Generate narration audio via ElevenLabs from a Markdown script using lightweight markup."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Callable, Mapping

import requests

_TAG_WITH_BODY: dict[str, re.Pattern[str]] = {
    "SLOW": re.compile(r"\[SLOW\](.*?)\[/SLOW\]", flags=re.I | re.S),
    "EMPH": re.compile(r"\[EMPH\](.*?)\[/EMPH\]", flags=re.I | re.S),
    "CODE": re.compile(r"\[CODE\](.*?)\[/CODE\]", flags=re.I | re.S),
}

_PAUSE_RE = re.compile(r"\[PAUSE\s+([0-9]+(?:\.[0-9]+)?)\]", flags=re.I)
_BREATHE_RE = re.compile(r"\[BREATHE\]", flags=re.I)


def _resolve_voice_id(voice_cfg: Mapping[str, Any]) -> tuple[str, str]:
    """Return ElevenLabs `voice_id` and display-friendly label."""
    pref = str(voice_cfg.get("preferred_voice_name") or voice_cfg.get("preferred_voice") or "Adam")

    voices = dict(voice_cfg.get("voice_ids") or {})

    vid: str | None = None

    raw = voices.get(pref)
    if isinstance(raw, str) and raw.strip() and not raw.strip().startswith("YOUR_"):
        vid = raw.strip()

    if vid is None:
        for k in ("voice_id",):
            vv = voice_cfg.get(k)
            if isinstance(vv, str) and vv.strip() and not vv.strip().startswith("YOUR_"):
                vid = vv.strip()

    if vid is None:
        raise ValueError(
            f"Missing usable ElevenLabs voice id for `{pref}` "
            "(set real values in config/voice_config.json -> `voice_ids`)."
        )

    return vid, pref


def _format_secs_for_eleven(*, seconds: float) -> str:
    """Format seconds for ElevenLabs `<break time="..."/>`."""
    if seconds < 1:
        ms = int(round(seconds * 1000))

        return f"{max(1, ms)}ms"

    text = f"{seconds:.3f}".rstrip("0").rstrip(".")

    return f"{text}s"


def _strip_known_tags(fragment: str) -> str:

    fragment = _PAUSE_RE.sub(" ", fragment)

    fragment = _BREATHE_RE.sub(" ", fragment)

    return fragment


def _stretch_plain(fragment: str) -> str:
    """Approximate `-20 percent` pacing with tiny intra-token pauses (portable ElevenLabs text)."""

    cleaned = _strip_known_tags(fragment).strip()
    if len(cleaned) > 260:
        return cleaned

    out: list[str] = []
    prev_non_ws: str | None = None

    for ch in cleaned:
        if (
            prev_non_ws
            and prev_non_ws not in {" ", "\t", "\r", "\n"}
            and ch.strip()
            and ch not in {" ", "\t", "\r", "\n"}
            and prev_non_ws.strip()
        ):
            out.append('<break time="35ms"/>')

        out.append(ch)

        if ch.strip():
            prev_non_ws = ch

    return "".join(out)


def _spell_code(snippet: str) -> str:
    snippet = snippet.strip()

    if not snippet:

        return ""

    if len(snippet) > 120:

        return snippet

    out: list[str] = []

    for ch in snippet:

        out.append(ch)

        if ch.strip():

            out.append('<break time="22ms"/>')

    return "".join(out)


def script_to_ssml_plaintext(markup_md: str) -> tuple[str, str]:

    """Convert authoring markup into API payload fragments.

    Returns
    -------
    ssml-ish text
        A string combining ElevenLabs `<break time="…"/>` plus optional micro-break stylings.

    plaintext
        A narration string stripped of `<break>` tags for preview logs.
    """

    text = str(markup_md or "")

    text = text.replace("\r\n", "\n")

    text = _BREATHE_RE.sub('<break time="400ms"/>', text)

    text = _PAUSE_RE.sub(
        lambda m: f'<break time="{_format_secs_for_eleven(seconds=float(m.group(1)))}"/>',

        text,
    )

    text = _TAG_WITH_BODY["SLOW"].sub(lambda m: _stretch_plain(m.group(1)), text)

    text = _TAG_WITH_BODY["EMPH"].sub(lambda m: _strip_known_tags(m.group(1)).upper(), text)

    text = _TAG_WITH_BODY["CODE"].sub(lambda m: _spell_code(_strip_known_tags(m.group(1))), text)

    plaintext = re.sub(r"<break[^>]*/?\s*>", " ", text, flags=re.I)

    plaintext = re.sub(r"\s+", " ", plaintext).strip()

    return text, plaintext



def synthesize_to_mp3(

    *,

    script_md_path: Path,

    out_mp3_path: Path,

    elevenlabs_api_key: str,

    voice_cfg: Mapping[str, Any],

    http_post: Callable[..., Any] | None = None,

) -> Path:



    """Render `script.md` to `audio.mp3` via ElevenLabs `eleven_turbo_v2_5`."""


    api_key = (elevenlabs_api_key or "").strip()



    if (not api_key) or api_key.upper() == "YOUR_KEY":
        raise ValueError("Set `elevenlabs_api_key` in config/settings.json before calling the ElevenLabs API.")



    raw_md = script_md_path.read_text(encoding="utf-8")

    ssml_payload, plaintext_preview = script_to_ssml_plaintext(raw_md)



    spoken_text = ssml_payload if bool(voice_cfg.get("use_ssml_breaks", True)) else plaintext_preview



    voice_id, _voice_label = _resolve_voice_id(voice_cfg)

    model_id = str(voice_cfg.get("model_id") or "eleven_turbo_v2_5")



    voice_settings: dict[str, Any] = {
        "stability": float(voice_cfg.get("stability", 0.6)),
        "similarity_boost": float(voice_cfg.get("similarity_boost", 0.8)),
        "style": float(voice_cfg.get("style", 0.3)),
    }


    speaking_rate = float(voice_cfg.get("speaking_rate", 0.85))

    voice_settings["speed"] = float(voice_cfg.get("speed", speaking_rate))




    payload: dict[str, Any] = {"model_id": model_id, "text": spoken_text.strip(), "voice_settings": voice_settings}


    headers = {"xi-api-key": api_key, "accept": "audio/mpeg", "content-type": "application/json"}


    url = f"https://api.elevenlabs.io/v1/text-to-speech/{voice_id}"


    poster = http_post or requests.post
    
    resp = poster(url, headers=headers, json=payload, timeout=600)


    if getattr(resp, "status_code", 200) >= 400:
        raise RuntimeError(
            f"ElevenLabs request failed ({getattr(resp, 'status_code', 'unknown')}): {(getattr(resp, 'text', '') or '')[:1200]}"

            )



    content = getattr(resp, "content", b"") or b""

    out_mp3_path.parent.mkdir(parents=True, exist_ok=True)

    out_mp3_path.write_bytes(content)


    _ = plaintext_preview


    return out_mp3_path
