"""Still layers for the video (§7 step 3): scene backgrounds, text, captions, end card.

Everything is plain Pillow. Backgrounds are rendered once per scene a little larger than
the frame so the assembler can pan/zoom across them (Ken Burns) cheaply. Arabic and other
right-to-left text is shaped with arabic-reshaper + python-bidi because Pillow's wheels on
Windows ship without libraqm.
"""

from __future__ import annotations

import colorsys
import hashlib
import re
import sys
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps

RTL = re.compile(r"[\u0590-\u08FF\uFB1D-\uFDFF\uFE70-\uFEFF]")
HEX = re.compile(r"#([0-9a-fA-F]{6})\b")
COLOUR_WORDS = {
    "black": (20, 20, 24), "white": (245, 245, 240), "cream": (243, 233, 210), "beige": (225, 210, 185),
    "red": (200, 40, 50), "coral": (240, 110, 90), "orange": (240, 130, 30), "amber": (230, 160, 30),
    "yellow": (245, 200, 50), "gold": (205, 160, 60), "green": (40, 150, 90), "sage": (150, 175, 140),
    "olive": (110, 120, 60), "mint": (150, 220, 190), "teal": (20, 130, 130), "turquoise": (40, 190, 190),
    "blue": (40, 90, 200), "navy": (20, 35, 80), "sky": (120, 180, 235), "purple": (110, 60, 170),
    "violet": (130, 80, 200), "lilac": (190, 160, 220), "pink": (235, 120, 170), "magenta": (200, 40, 140),
    "brown": (120, 80, 50), "coffee": (100, 65, 40), "espresso": (60, 40, 30), "grey": (120, 120, 125),
    "gray": (120, 120, 125), "charcoal": (50, 52, 58),
}
SKETCH_LABEL = "SKETCH - NOT FINAL"


# --- fonts and text -----------------------------------------------------------------------


def _font_candidates(bold: bool) -> list[str]:
    if sys.platform == "win32":
        win = Path(r"C:\Windows\Fonts")
        names = ["segoeuib.ttf", "arialbd.ttf"] if bold else ["segoeui.ttf", "arial.ttf"]
        return [str(win / n) for n in names]
    return ["/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "DejaVuSans.ttf"]


@lru_cache(maxsize=64)
def font(size: int, bold: bool = True) -> ImageFont.FreeTypeFont:
    for f in _font_candidates(bold):
        try:
            return ImageFont.truetype(f, size)
        except OSError:
            continue
    return ImageFont.load_default(size=size)


def is_rtl(text: str) -> bool:
    return bool(RTL.search(text or ""))


def visual_line(line: str) -> str:
    """Logical-order text -> what Pillow should draw (shaped, right-to-left)."""
    if not is_rtl(line):
        return line
    try:
        import arabic_reshaper
        from bidi import get_display
    except ImportError:  # pragma: no cover - both are project dependencies
        return line
    return get_display(arabic_reshaper.reshape(line))


def wrap(text: str, f: ImageFont.FreeTypeFont, width: int, max_lines: int = 4) -> list[str]:
    words, lines, cur = (text or "").split(), [], ""
    for w in words:
        trial = f"{cur} {w}".strip()
        if f.getlength(visual_line(trial)) <= width or not cur:
            cur = trial
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    if len(lines) > max_lines:
        lines = lines[:max_lines]
        lines[-1] = lines[-1].rstrip(".,;:") + "…"
    return lines


def text_block(text: str, size: int, width: int, *, fill=(255, 255, 255), box=None,
               pad: int = 0, max_lines: int = 4, radius: int = 0) -> Image.Image | None:
    """Centred multi-line text as an RGBA image, optionally on a rounded box."""
    f = font(size)
    lines = wrap(text, f, width - 2 * pad, max_lines)
    if not lines:
        return None
    lh = int(size * 1.22)
    widths = [int(f.getlength(visual_line(ln))) for ln in lines]
    w = min(width, max(widths) + 2 * pad)
    h = lh * len(lines) + 2 * pad
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    if box:
        d.rounded_rectangle((0, 0, w - 1, h - 1), radius=radius or size // 3, fill=box)
    for i, (ln, lw) in enumerate(zip(lines, widths, strict=True)):
        x = (w - lw) // 2
        y = pad + i * lh + (lh - size) // 2 - size // 10
        if not box:  # outline so text stays readable on any background
            d.text((x, y), visual_line(ln), font=f, fill=fill, stroke_width=max(2, size // 14),
                   stroke_fill=(0, 0, 0, 200))
        else:
            d.text((x, y), visual_line(ln), font=f, fill=fill)
    return img


# --- palette and backgrounds ----------------------------------------------------------------


def palette(*texts: str, seed: str = "") -> tuple[tuple[int, int, int], tuple[int, int, int]]:
    """Two brand colours: hex codes in the brief/visual system, then colour words, then a hash."""
    blob = " ".join(t or "" for t in texts)
    found = [tuple(int(h[i:i + 2], 16) for i in (0, 2, 4)) for h in HEX.findall(blob)]
    low = blob.lower()
    found += [rgb for w, rgb in COLOUR_WORDS.items() if re.search(rf"\b{w}\b", low)
              and rgb not in found]
    found = [c for c in found if 60 < sum(c) / 3 < 230] or found  # avoid pure black/white
    if len(found) >= 2:
        return found[0], found[1]  # type: ignore[return-value]
    hue = int(hashlib.sha1(seed.encode()).hexdigest()[:4], 16) / 0xFFFF
    a = tuple(int(c * 255) for c in colorsys.hls_to_rgb(hue, 0.42, 0.65))
    b = tuple(int(c * 255) for c in colorsys.hls_to_rgb((hue + 0.12) % 1, 0.22, 0.55))
    return (found[0] if found else a), b  # type: ignore[return-value]


def _gradient(size: tuple[int, int], a, b) -> Image.Image:
    w, h = size
    top = Image.new("RGB", (1, 2))
    top.putpixel((0, 0), tuple(a))
    top.putpixel((0, 1), tuple(b))
    return top.resize((w, h), Image.BILINEAR)


def motion_background(size: tuple[int, int], colours, index: int) -> Image.Image:
    """A bold abstract background: gradient + a few soft shapes, different per scene."""
    a, b = colours
    if index % 2:
        a, b = b, a
    img = _gradient(size, a, b)
    w, h = size
    layer = Image.new("RGBA", size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    rnd = int(hashlib.md5(f"{index}".encode()).hexdigest(), 16)
    hh, ll, ss = colorsys.rgb_to_hls(*(c / 255 for c in a))
    accent = tuple(int(c * 255) for c in colorsys.hls_to_rgb((hh + 0.5) % 1, 0.62, max(ss, 0.55)))
    for k in range(4):
        r = int(min(w, h) * (0.18 + 0.12 * ((rnd >> (k * 4)) % 4)))
        cx = int(w * (((rnd >> (k * 7)) % 100) / 100))
        cy = int(h * (((rnd >> (k * 9 + 3)) % 100) / 100))
        shade = (*accent, 110) if k % 2 == 0 else (255, 255, 255, 40)
        if k == 3:
            d.rounded_rectangle((cx - r, cy - r // 3, cx + r, cy + r // 3), radius=r // 4, fill=shade)
        else:
            d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=shade)
    layer = layer.filter(ImageFilter.GaussianBlur(min(w, h) // 120))
    return Image.alpha_composite(img.convert("RGBA"), layer).convert("RGB")


def cover(img: Image.Image, size: tuple[int, int]) -> Image.Image:
    return ImageOps.fit(img.convert("RGB"), size, Image.LANCZOS)


def photo_background(path: Path, size: tuple[int, int]) -> Image.Image:
    """The user's own photo, cropped to fill, slightly darkened so text stays readable."""
    img = cover(ImageOps.exif_transpose(Image.open(path)), size)
    shade = Image.new("RGB", size, (0, 0, 0))
    return Image.blend(img, shade, 0.18)


def stamp_sketch(img: Image.Image) -> Image.Image:
    """Mark local sketch images so nobody mistakes them for finished art (P6 two-tier rule)."""
    img = img.convert("RGB")
    w, _ = img.size
    lab = text_block(SKETCH_LABEL, max(14, w // 28), w, fill=(255, 255, 255),
                     box=(200, 30, 30, 220), pad=max(6, w // 90))
    if lab:
        img.paste(lab, (w - lab.width - w // 40, w // 40), lab)
    return img


def end_card(size: tuple[int, int], colours, *, title: str, line: str, cta: str,
             logo: Path | None) -> Image.Image:
    w, h = size
    img = _gradient(size, colours[1], colours[0]).convert("RGBA")
    unit = min(w, h)
    y = int(h * 0.30)
    if logo and logo.is_file():
        lg = ImageOps.contain(Image.open(logo).convert("RGBA"), (int(unit * 0.5), int(unit * 0.3)))
        img.alpha_composite(lg, ((w - lg.width) // 2, y - lg.height // 2))
        y += lg.height // 2 + unit // 20
    else:
        t = text_block(title, int(unit * 0.11), int(w * 0.86))
        if t:
            img.alpha_composite(t, ((w - t.width) // 2, y - t.height // 2))
            y += t.height // 2 + unit // 20
    if line:
        t = text_block(line, int(unit * 0.055), int(w * 0.84), max_lines=3)
        if t:
            img.alpha_composite(t, ((w - t.width) // 2, y))
            y += t.height + unit // 18
    if cta:
        t = text_block(cta, int(unit * 0.06), int(w * 0.8), fill=(20, 20, 24),
                       box=(255, 255, 255, 240), pad=int(unit * 0.03), max_lines=1,
                       radius=int(unit * 0.05))
        if t:
            img.alpha_composite(t, ((w - t.width) // 2, max(y, int(h * 0.62))))
    return img.convert("RGB")
