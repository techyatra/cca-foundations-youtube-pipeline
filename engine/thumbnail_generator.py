"""1280×720 YouTube thumbnails (Pillow): domain-colored hero strip + syllabus title."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Mapping

from PIL import Image, ImageDraw, ImageFont


def _hex_rgb(s: str) -> tuple[int, int, int]:
    h = (s or "").strip().lstrip("#")
    if len(h) != 6:
        return (52, 58, 79)
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def _accent_for(domain: int, palette: Mapping[str, Any]) -> tuple[int, int, int]:
    if domain <= 0:
        return _hex_rgb("#404860")
    return _hex_rgb(str(palette.get(str(domain)) or palette.get(domain) or "#6a7bdc"))


def ensure_template(template_path: Path, *, fallback_hex: str = "#252830") -> Path:
    template_path.parent.mkdir(parents=True, exist_ok=True)
    if template_path.exists():
        return template_path
    rgb = _hex_rgb(fallback_hex)
    img = Image.new("RGB", (1280, 720), rgb)
    draw = ImageDraw.Draw(img)
    shade = tuple(max(c - 30, 0) for c in rgb)
    draw.rectangle([(0, 560), (1280, 720)], fill=shade)
    img.save(template_path, format="PNG")
    return template_path


def compose_thumbnail(
    *,
    syllabus_entry: Mapping[str, Any],
    course_palette: Mapping[str, Any],
    template_img: Path,
    font_path_windows: Path,
    destination: Path,
    dry_run: bool = False,
) -> Path:
    destination.parent.mkdir(parents=True, exist_ok=True)
    if dry_run:
        print(f"[dry-run] would write JPEG thumbnail -> `{destination}`")
        return destination.resolve()

    ensure_template(template_img)

    canvas = Image.open(template_img).convert("RGBA").resize((1280, 720), Image.Resampling.LANCZOS)
    banner = Image.new("RGBA", (1280, 720), (0, 0, 0, 0))
    d_band = ImageDraw.Draw(banner)
    domain_idx = int(syllabus_entry.get("domain") or 0)
    accent = _accent_for(domain_idx, course_palette)
    d_band.rounded_rectangle((40, 40, 1240, 240), radius=36, fill=(*accent, 232))

    comp = Image.alpha_composite(canvas, banner)
    dr = ImageDraw.Draw(comp)
    try:
        font_title = ImageFont.truetype(str(font_path_windows), 54)
        font_sub = ImageFont.truetype(str(font_path_windows), 29)
    except OSError:
        font_title = ImageFont.load_default()
        font_sub = ImageFont.load_default()

    title = str(syllabus_entry.get("title") or "CCA-F Lesson").strip()
    domain_name = str(syllabus_entry.get("domain_name") or "").strip()
    dr.text((88, 88), title, fill=(255, 255, 255), font=font_title)
    if domain_name:
        dr.text((92, 170), domain_name.upper(), fill=(245, 245, 252), font=font_sub)

    comp.convert("RGB").save(destination, format="JPEG", quality=92, optimize=True)

    return destination.resolve()
