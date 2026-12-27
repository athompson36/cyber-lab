#!/usr/bin/env python3
"""
Generate native Windows installer & PE executable branding assets from Concept 1 icon:
  - installers/.generated/AppIcon.ico       (multi-res 16, 24, 32, 48, 64, 128, 256px)
  - installers/.generated/nsis-welcome.bmp  (164x314 24-bit BMP for NSIS MUI2 Welcome/Finish)
  - installers/.generated/nsis-header.bmp   (150x57  24-bit BMP for NSIS MUI2 Header)
"""
from __future__ import annotations

import os
import sys
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

REPO_ROOT = Path(__file__).resolve().parents[2]
SRC_ICON = REPO_ROOT / "clients" / "ios-watchos" / "Assets.xcassets" / "AppIcon.appiconset" / "AppIcon-1024.png"
OUT_DIR = REPO_ROOT / "installers" / ".generated"


def _load_font(size: int, bold: bool = False):
    candidates = [
        "/System/Library/Fonts/SFNS.ttf",
        "/System/Library/Fonts/Supplemental/Arial Bold.ttf" if bold else "/System/Library/Fonts/Supplemental/Arial.ttf",
        "/System/Library/Fonts/Helvetica.ttc",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ]
    for path in candidates:
        if os.path.isfile(path):
            try:
                return ImageFont.truetype(path, size)
            except OSError:
                continue
    return ImageFont.load_default()


def _gradient_bg(w: int, h: int, top_rgb: tuple[int, int, int], bot_rgb: tuple[int, int, int]) -> Image.Image:
    img = Image.new("RGB", (w, h))
    px = img.load()
    for y in range(h):
        t = y / max(1, h - 1)
        r = int(top_rgb[0] * (1 - t) + bot_rgb[0] * t)
        g = int(top_rgb[1] * (1 - t) + bot_rgb[1] * t)
        b = int(top_rgb[2] * (1 - t) + bot_rgb[2] * t)
        for x in range(w):
            px[x, y] = (r, g, b)
    return img


def _rounded_icon(src: Image.Image, size: int, radius: int) -> Image.Image:
    resized = src.convert("RGBA").resize((size, size), Image.Resampling.LANCZOS)
    mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, size - 1, size - 1), radius=radius, fill=255)
    out = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    out.paste(resized, (0, 0), mask)
    return out


def main() -> int:
    if not SRC_ICON.is_file():
        print(f"ERROR: Concept 1 icon not found at {SRC_ICON}", file=sys.stderr)
        return 1

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    src = Image.open(SRC_ICON).convert("RGBA")

    # 1. Multi-resolution Windows AppIcon.ico
    ico_path = OUT_DIR / "AppIcon.ico"
    sizes = [(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)]
    src.save(ico_path, format="ICO", sizes=sizes)

    # 2. NSIS Welcome / Finish sidebar bitmap (164x314, 24-bit RGB BMP)
    welcome = _gradient_bg(164, 314, (8, 16, 26), (7, 29, 36))
    draw_w = ImageDraw.Draw(welcome)
    # Subtle circuit trace accents
    draw_w.line([(16, 22), (148, 22)], fill=(16, 185, 129), width=1)
    draw_w.line([(16, 292), (148, 292)], fill=(6, 182, 212), width=1)
    for cx in (16, 148):
        draw_w.ellipse((cx - 2, 20, cx + 2, 24), fill=(52, 211, 153))
        draw_w.ellipse((cx - 2, 290, cx + 2, 294), fill=(34, 211, 238))

    icon_104 = _rounded_icon(src, 104, 22)
    welcome.paste(icon_104, (30, 58), icon_104)

    f_tag = _load_font(10, bold=True)
    f_title = _load_font(17, bold=True)
    f_sub = _load_font(10, bold=False)
    f_ver = _load_font(10, bold=True)

    draw_w.text((82, 34), "FS-TECH", fill=(52, 211, 153), font=f_tag, anchor="mm")
    draw_w.text((82, 184), "CYBER-LAB", fill=(241, 245, 249), font=f_title, anchor="mm")
    draw_w.text((82, 204), "v1.0.0-beta.1 x64", fill=(34, 211, 238), font=f_ver, anchor="mm")
    draw_w.text((82, 234), "Hardware Lab & Flash", fill=(148, 163, 184), font=f_sub, anchor="mm")
    draw_w.text((82, 250), "2D PCB  ·  3D CAD", fill=(148, 163, 184), font=f_sub, anchor="mm")
    draw_w.text((82, 266), "Vision AI  ·  EDU", fill=(148, 163, 184), font=f_sub, anchor="mm")

    welcome_path = OUT_DIR / "nsis-welcome.bmp"
    welcome.convert("RGB").save(welcome_path, format="BMP")

    # 3. NSIS Header bitmap (150x57, 24-bit RGB BMP)
    header = _gradient_bg(150, 57, (9, 20, 32), (8, 34, 40))
    draw_h = ImageDraw.Draw(header)
    draw_h.line([(0, 55), (150, 55)], fill=(16, 185, 129), width=2)
    icon_38 = _rounded_icon(src, 38, 8)
    header.paste(icon_38, (10, 9), icon_38)
    f_h1 = _load_font(13, bold=True)
    f_h2 = _load_font(9, bold=True)
    draw_h.text((56, 21), "CYBER-LAB", fill=(248, 250, 252), font=f_h1, anchor="lm")
    draw_h.text((56, 38), "FS-TECH  ·  x64", fill=(52, 211, 153), font=f_h2, anchor="lm")

    header_path = OUT_DIR / "nsis-header.bmp"
    header.convert("RGB").save(header_path, format="BMP")

    print(f"Generated Windows branding in {OUT_DIR}:")
    for p in (ico_path, welcome_path, header_path):
        print(f"  - {p.name} ({p.stat().st_size:,} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
