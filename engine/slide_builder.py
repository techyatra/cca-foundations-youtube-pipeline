"""Build a standalone Reveal.js HTML slide deck from a per-video slides.json config."""

from __future__ import annotations

import html
import json
import re
from pathlib import Path
from typing import Any, Mapping, MutableMapping

_PACKAGE_DIR = Path(__file__).resolve().parent
_TEMPLATE_DIR = _PACKAGE_DIR.parent / "templates"
_SLIDE_TEMPLATE = _TEMPLATE_DIR / "slide_template.html"
_CODE_PARTIAL = _TEMPLATE_DIR / "code_window.html"

_SUPPORTED_TYPES = frozenset({"title", "concept", "code", "diagram", "quiz", "summary"})


def _read_json(path: Path) -> Mapping[str, Any]:
    """Load JSON from disk with UTF-8 encoding."""
    raw = path.read_text(encoding="utf-8")
    return json.loads(raw)


def _read_text_templates() -> tuple[str, str]:
    """Load base slide template HTML and VS Code-ish code-pane partial."""
    slide_t = _SLIDE_TEMPLATE.read_text(encoding="utf-8")
    code_t = _CODE_PARTIAL.read_text(encoding="utf-8")
    return slide_t, code_t


def _attrs_from_slide(slide: Mapping[str, Any]) -> dict[str, str]:
    attrs: dict[str, str] = {}
    autoslide_ms = int(float(slide.get("duration_seconds", 0) or 0) * 1000)
    if autoslide_ms > 0:
        attrs["data-autoslide"] = str(autoslide_ms)
        attrs["data-timing-ms"] = str(autoslide_ms)
    attrs["data-slide-type"] = str(slide.get("type"))
    attrs["aria-label"] = f"slide-{attrs['data-slide-type']}"
    return attrs


def _format_opening_section(attrs: Mapping[str, str]) -> str:
    parts = ["<section"]
    for k in sorted(attrs.keys()):
        parts.append(f' {html.escape(str(k))}="{html.escape(str(attrs[k]))}"')
    parts.append(">")
    return "".join(parts)


def _concept_like_section(
    slide: Mapping[str, Any],
    *,
    badge: str | None,
) -> str:
    heading = html.escape(str(slide.get("heading", "")))

    bullets = slide.get("bullets") or []
    if not isinstance(bullets, list):
        bullets = list(bullets)

    bullets_html = "".join(
        "<li class='fragment'>" + html.escape(str(b)) + "</li>" for b in bullets if str(b).strip()
    )

    note = slide.get("note")
    attrs = _attrs_from_slide(slide)

    badge_html = f"<span class='cca-badge'>{html.escape(badge)}</span>" if badge else ""

    return (
        "\n".join(
            [
                _format_opening_section(attrs),
                "  <div class='cca-slide-head'>",
                f"    <h2>{heading}</h2>",
                f"    {badge_html}",
                "  </div>",
                "<div class='cca-panel'><ul class='cca-bullets'>",
                bullets_html,
                "</ul></div>",
                _speaker_notes(note),
                "</section>",
            ]
        )
    )


def _speaker_notes(note: Any) -> str:
    """Render reveal speaker-notes region (notes are hidden during capture)."""
    if note is None:
        note_text = ""
    else:
        note_text = html.escape(str(note))
    return f"<aside class='notes'><pre>{note_text}</pre></aside>"


def _title_section(slide: Mapping[str, Any]) -> str:
    attrs = _attrs_from_slide(slide)

    slide_id = slide.get("video_id")
    title = slide.get("heading") or slide.get("title") or "Untitled slide"
    sub = slide.get("subheading") or ""

    meta_parts: list[str] = []
    if slide_id:
        meta_parts.append(str(slide_id))
    if slide.get("type"):
        meta_parts.append(str(slide.get("type")))

    note = slide.get("note")

    return "\n".join(
        [
            _format_opening_section({**attrs, "class": "cca-title-slide"}),
            "<div>",
            "<h1>" + html.escape(str(title)) + "</h1>",
            ("<div class='subheading'><small class='muted'>" + html.escape(str(sub)) + "</small></div>" if str(sub).strip() else ""),
            ("<small class='muted'>" + html.escape(" · ".join(meta_parts)) + "</small>" if meta_parts else ""),
            "</div>",
            _speaker_notes(note),
            "</section>",
        ]
    )


def _diagram_section(slide: Mapping[str, Any]) -> str:
    attrs = _attrs_from_slide(slide)

    caption = slide.get("caption") or slide.get("heading") or "Diagram"

    ascii_art = slide.get("ascii_art") or slide.get("diagram") or ""
    if not isinstance(ascii_art, str):
        ascii_art = ""

    bullets = slide.get("bullets") or []
    if isinstance(bullets, str):
        bullets = [bullets]

    bullets_html = "".join(
        "<li class='fragment'>" + html.escape(str(b)) + "</li>" for b in bullets if str(b).strip()
    )

    ascii_block = (
        "<pre class='hljs'><code class='hljs'>"
        + html.escape(_normalize_ascii_art(ascii_art))
        + "</code></pre>"
        if ascii_art.strip()
        else "<p class='cca-diagram-note'>Add ASCII art or screenshot assets alongside this slide.</p>"
    )

    heading = html.escape(str(caption))

    note = slide.get("note")

    return "\n".join(
        [
            _format_opening_section(attrs),
            "  <div class='cca-slide-head'><h2>" + heading + "</h2><span class='cca-badge'>Diagram</span></div>",
            "<div class='cca-panel'>" + ascii_block + "</div>",
            ("<div class='cca-panel'><ul class='cca-bullets'>" + bullets_html + "</ul></div>" if bullets_html else ""),
            _speaker_notes(note),
            "</section>",
        ]
    )


def _normalize_ascii_art(text: str) -> str:
    """Normalize CRLF endings for consistent monospace rendering."""
    return text.replace("\r\n", "\n").strip("\n")


def _as_int_set(values: Any) -> set[int]:
    """Coerce heterogeneous JSON ints/strings into positive line numbers."""
    out: set[int] = set()
    if values is None:
        return out
    if not isinstance(values, (list, tuple, set)):
        values = [values]
    for v in values:
        try:
            n = int(v)
            if n > 0:
                out.add(n)
        except Exception:
            continue
    return out


def _apply_line_highlights(lines: list[str], highlight_lines: set[int]) -> str:
    """Wrap numbered lines when present in highlight_lines."""
    escaped: list[str] = []
    for idx, ln in enumerate(lines, start=1):
        escaped_ln = html.escape(ln.replace("\t", "    "))
        if idx in highlight_lines:
            escaped.append("<span class='hljs-line-strong'>" + escaped_ln + "</span>")
        else:
            escaped.append(escaped_ln)

    return "\n".join(escaped)


def _sanitize_language_slug(raw: str) -> str:
    slug = re.sub(r"[^0-9a-z_.+-]", "", raw.lower()).strip("_")
    return slug or "plaintext"


def _code_section(slide: MutableMapping[str, Any], *, video_dir: Path, code_partial_html: str) -> str:
    attrs = _attrs_from_slide(slide)

    lang_raw = str(slide.get("language", "plaintext"))
    lang_slug = _sanitize_language_slug(lang_raw)
    lang_label = html.escape(lang_raw)

    file_rel_raw = slide.get("file")

    zoom_lines = _as_int_set(slide.get("zoom_on_lines"))
    hl_lines = _as_int_set(slide.get("highlight_lines"))

    if not isinstance(file_rel_raw, str) or not file_rel_raw.strip():
        raise ValueError("`code` slides must include non-empty string field `file`")

    resolved = video_dir / file_rel_raw.replace("\\", "/")
    raw_code = resolved.read_text(encoding="utf-8")
    raw_code = raw_code.replace("\r\n", "\n").rstrip("\n")

    lines = raw_code.split("\n")

    if zoom_lines:
        attrs["data-zoom"] = "1"
        attrs["data-zoom-lines"] = "-".join(str(x) for x in sorted(zoom_lines))

    code_inner = _apply_line_highlights(lines, hl_lines)

    title_text = str(slide.get("heading") or Path(file_rel_raw).name)

    partial = code_partial_html
    partial = partial.replace("{%LANGUAGE%}", lang_label)
    partial = partial.replace("{%LANGUAGE_SLUG%}", lang_slug)
    partial = partial.replace("{%CODE_TITLE%}", html.escape(f"{title_text} · {file_rel_raw}"))
    partial = partial.replace("{%FILE_REL%}", html.escape(str(file_rel_raw)))
    partial = partial.replace("{%HIGHLIGHT_ROWS%}", code_inner)

    note = slide.get("note")

    return "\n".join(
        [
            _format_opening_section(attrs),
            "  <div class='cca-slide-head'><h2>" + html.escape(str(slide.get("heading"))) + "</h2><span class='cca-badge'>Code</span></div>",
            partial,
            _speaker_notes(note),
            "</section>",
        ]
    )


def build_deck(slides_cfg: Mapping[str, Any], video_dir: Path) -> Path:
    """
    Compile `slides_cfg` JSON into `<video_dir>/deck.html`.

    Parameters
    ----------
    slides_cfg
        Parsed JSON matching the course schema (supports `slides` array).
    video_dir
        Working directory containing `slides.json`, `script.md`, etc.
    """
    slides = slides_cfg.get("slides")
    if not isinstance(slides, list):
        raise ValueError("slides.json must contain a top-level `slides` array")

    slide_tmpl, code_partial = _read_text_templates()

    deck_title = str(slides_cfg.get("title") or slides_cfg.get("video_title") or "CCA-F Lesson")

    sections_html: list[str] = []

    for raw in slides:
        if not isinstance(raw, Mapping):
            raise ValueError("Each slide entry must be a JSON object")

        slide: MutableMapping[str, Any] = dict(raw)

        slide_type = str(slide.get("type", "")).strip()
        if slide_type not in _SUPPORTED_TYPES:
            raise ValueError(f"Unsupported slide type `{slide_type}`. Allowed: {_SUPPORTED_TYPES}")

        match slide_type:
            case "title":
                sections_html.append(_title_section(slide))
            case "concept" | "summary":
                badge = slide_type.capitalize()
                sections_html.append(_concept_like_section(slide, badge=badge))
            case "diagram":
                sections_html.append(_diagram_section(slide))
            case "quiz":
                if "options" not in slide:
                    slide["bullets"] = slide.get("bullets") or []
                opts = slide.get("options") or []
                prefixes = slide.get("option_prefixes") or list("ABCDEFGHIJKLMNOPQRSTUVWXYZ")
                if isinstance(opts, list) and opts and not slide.get("bullets"):
                    slide["bullets"] = [
                        (f"{prefixes[i]}." if i < len(prefixes) else "-") + " " + str(o) for i, o in enumerate(opts)
                    ]

                badge = slide.get("badge") or "Quiz"
                sections_html.append(_concept_like_section(slide, badge=str(badge)))
            case "code":
                sections_html.append(_code_section(slide, video_dir=video_dir, code_partial_html=code_partial))

    assembled = slide_tmpl.replace("{{DECK_TITLE}}", html.escape(deck_title))
    assembled = assembled.replace("{{SLIDE_SECTIONS}}", "\n".join(sections_html))

    out_path = video_dir / "deck.html"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(assembled, encoding="utf-8")
    return out_path


def build_deck_from_path(slides_json: Path, video_dir: Path | None = None) -> Path:
    """
    Read `slides.json` from disk and write `deck.html` next to it.

    If `video_dir` is omitted, it defaults to `slides_json.parent`.
    """
    target_dir = slides_json.parent if video_dir is None else video_dir
    cfg = _read_json(slides_json)
    return build_deck(cfg, target_dir)
