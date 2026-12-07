#!/usr/bin/env python3
"""Astral Age Sprint — procedural generator for the 60 s pilot video.

Renders 8 shots of an 80s New Age space magic fantasy pilot (nebula
skies, chrome geometry, glowing sigils, one hooded traveller who opens
the video and returns at the end), assembles them into video.mp4
(1080x1920, 60 s, H.264 + a synthesized synth-pad track) with ffmpeg,
and extracts keyframes.jpg with the kit's exact commands.

Everything is procedural: PIL + numpy + ffmpeg only, no borrowed art,
no photos, no real people. Deterministic per (palette, seed).
"""

import argparse
import math
import os
import random
import subprocess
import sys

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
WORK = os.path.join(ROOT, "work")

W, H = 1080, 1920          # final still size (vertical 9:16)
SHOT_SEC = 8.0             # each shot plays 8 s
FADE_SEC = 0.5             # dissolve between shots
FPS = 24

# ---------------------------------------------------------------- palettes
# Each palette: deep space top/bottom, 3 nebula cloud colours, accent
# (sigil / neon), chrome tones, traveller rim light.
PALETTES = {
    "A": {  # violet / magenta — classic 80s airbrush
        "sky_top": (26, 8, 54), "sky_bot": (4, 2, 14),
        "clouds": [(124, 58, 237), (217, 70, 239), (56, 189, 248)],
        "accent": (255, 110, 199), "accent2": (147, 197, 253),
        "chrome": [(226, 232, 240), (148, 163, 184), (51, 65, 85)],
        "rim": (255, 170, 220), "gold": (253, 224, 130),
    },
    "B": {  # teal / cyan chrome
        "sky_top": (4, 42, 54), "sky_bot": (2, 8, 18),
        "clouds": [(45, 212, 191), (56, 189, 248), (167, 139, 250)],
        "accent": (103, 232, 249), "accent2": (196, 141, 255),
        "chrome": [(224, 242, 254), (125, 211, 252), (12, 74, 110)],
        "rim": (165, 243, 252), "gold": (254, 240, 138),
    },
    "C": {  # warm gold / rose airbrush
        "sky_top": (54, 18, 32), "sky_bot": (12, 4, 10),
        "clouds": [(251, 146, 60), (244, 114, 182), (250, 204, 21)],
        "accent": (253, 186, 116), "accent2": (251, 113, 133),
        "chrome": [(254, 243, 199), (253, 186, 116), (120, 53, 15)],
        "rim": (254, 215, 170), "gold": (253, 230, 138),
    },
}


# ---------------------------------------------------------------- helpers
def lerp(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def vertical_gradient(w, h, top, bot):
    arr = np.zeros((h, w, 3), dtype=np.uint8)
    for y in range(h):
        arr[y, :, :] = lerp(top, bot, y / max(h - 1, 1))
    return Image.fromarray(arr, "RGB")


def radial_blob(layer, cx, cy, rx, ry, color, alpha):
    """Soft radial blob on an RGBA layer (concentric ellipses)."""
    draw = ImageDraw.Draw(layer)
    steps = 14
    for i in range(steps, 0, -1):
        t = i / steps
        a = int(alpha * (1 - t) * (1 - t))
        if a <= 0:
            continue
        draw.ellipse([cx - rx * t, cy - ry * t, cx + rx * t, cy + ry * t],
                     fill=color + (a,))


def add_glow(base, layer, blur=18):
    """Composite an RGBA layer onto base with a blurred glow halo."""
    glow = layer.filter(ImageFilter.GaussianBlur(blur))
    base.alpha_composite(glow)
    base.alpha_composite(layer)
    return base


def nebula_bg(w, h, pal, seed):
    rng = random.Random(seed)
    base = vertical_gradient(w, h, pal["sky_top"], pal["sky_bot"]).convert("RGBA")
    sw, sh = w // 4, h // 4
    clouds = Image.new("RGBA", (sw, sh), (0, 0, 0, 0))
    # huge soft colour washes first, then many small wispy elongated blobs
    for _ in range(8):
        cx, cy = rng.uniform(0, sw), rng.uniform(0, sh)
        col = rng.choice(pal["clouds"])
        radial_blob(clouds, cx, cy, rng.uniform(120, 200),
                    rng.uniform(60, 110), col, rng.randint(8, 16))
    for _ in range(110):
        cx, cy = rng.uniform(0, sw), rng.uniform(0, sh)
        r = rng.uniform(14, 70)
        col = rng.choice(pal["clouds"])
        radial_blob(clouds, cx, cy, r * rng.uniform(1.4, 2.2),
                    r * rng.uniform(0.35, 0.7), col, rng.randint(12, 38))
    clouds = clouds.resize((w, h), Image.BICUBIC).filter(ImageFilter.GaussianBlur(10))
    # screen-blend the clouds in by hand (PIL has no RGBA screen)
    base_rgb = ImageChops.screen(base.convert("RGB"), clouds.convert("RGB"))
    base = base_rgb.convert("RGBA")
    # stars
    stars = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(stars)
    for _ in range(420):
        x, y = rng.uniform(0, w), rng.uniform(0, h)
        b = rng.randint(90, 255)
        r = rng.choice([1, 1, 1, 2])
        d.ellipse([x - r, y - r, x + r, y + r], fill=(b, b, min(255, b + 20), b))
        if rng.random() < 0.06:  # flare cross
            ln = rng.randint(6, 14)
            d.line([x - ln, y, x + ln, y], fill=(255, 255, 255, 140), width=1)
            d.line([x, y - ln, x, y + ln], fill=(255, 255, 255, 140), width=1)
    base.alpha_composite(stars)
    # vignette
    vig = Image.new("L", (w, h), 0)
    dv = ImageDraw.Draw(vig)
    dv.ellipse([-w * 0.25, -h * 0.2, w * 1.25, h * 1.2], fill=255)
    vig = vig.filter(ImageFilter.GaussianBlur(120))
    black = Image.new("RGBA", (w, h), (0, 0, 0, 255))
    base = Image.composite(base, black, vig)
    return base


def draw_sigil(img, cx, cy, r, pal, seed, glow_blur=22, line=5):
    """Glowing rune circle: rings, radial ticks, inner star glyph."""
    rng = random.Random(seed)
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    col = pal["accent"] + (255,)
    col2 = pal["accent2"] + (220,)
    for rr, wd in ((r, line), (r * 0.82, 3), (r * 0.55, 3)):
        d.ellipse([cx - rr, cy - rr, cx + rr, cy + rr], outline=col, width=wd)
    for k in range(24):
        a = 2 * math.pi * k / 24
        x1, y1 = cx + r * 0.88 * math.cos(a), cy + r * 0.88 * math.sin(a)
        x2, y2 = cx + r * 1.02 * math.cos(a), cy + r * 1.02 * math.sin(a)
        d.line([x1, y1, x2, y2], fill=col, width=3)
    # inner star glyph
    pts = []
    for k in range(10):
        rr = r * 0.48 if k % 2 == 0 else r * 0.2
        a = -math.pi / 2 + k * math.pi / 5
        pts.append((cx + rr * math.cos(a), cy + rr * math.sin(a)))
    d.polygon(pts, outline=col2, width=4)
    # rune ticks around inner ring
    for k in range(12):
        a = 2 * math.pi * k / 12 + 0.26
        x1, y1 = cx + r * 0.6 * math.cos(a), cy + r * 0.6 * math.sin(a)
        x2, y2 = cx + r * 0.72 * math.cos(a), cy + r * 0.72 * math.sin(a)
        d.line([x1, y1, x2, y2], fill=col2, width=4)
    # small orbiting dots
    for k in range(5):
        a = rng.uniform(0, 2 * math.pi)
        rr = r * rng.uniform(1.08, 1.25)
        x, y = cx + rr * math.cos(a), cy + rr * math.sin(a)
        d.ellipse([x - 5, y - 5, x + 5, y + 5], fill=pal["gold"] + (255,))
    add_glow(img, layer, blur=glow_blur)
    return img


def chrome_sphere(img, cx, cy, r, pal):
    """Airbrushed chrome ball: banded metallic gradient + crescent."""
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    # vertical metallic bands clipped to the circle
    mask = Image.new("L", img.size, 0)
    dm = ImageDraw.Draw(mask)
    dm.ellipse([cx - r, cy - r, cx + r, cy + r], fill=255)
    bands = Image.new("RGBA", img.size, (0, 0, 0, 0))
    db = ImageDraw.Draw(bands)
    cols = [pal["chrome"][2], pal["chrome"][1], pal["chrome"][0],
            pal["chrome"][1], pal["chrome"][2], pal["accent2"]]
    n = len(cols)
    for i, c in enumerate(cols):
        y0 = cy - r + 2 * r * i / n
        y1 = cy - r + 2 * r * (i + 1) / n
        db.rectangle([cx - r, y0, cx + r, y1], fill=c + (255,))
    # airbrush the bands into each other before clipping to the circle
    bands = bands.filter(ImageFilter.GaussianBlur(max(3, r // 14)))
    bands.putalpha(mask)
    layer.alpha_composite(bands)
    # crescent highlight, upper left
    d.arc([cx - r * 0.72, cy - r * 0.72, cx + r * 0.72, cy + r * 0.72],
          start=150, end=300, fill=(255, 255, 255, 235), width=max(6, r // 12))
    # soft glow under the ball
    add_glow(img, layer, blur=10)
    return img


def ringed_planet(img, cx, cy, r, pal):
    """Banded chrome planet with a thin tilted ring."""
    d = ImageDraw.Draw(img)
    ring = Image.new("RGBA", img.size, (0, 0, 0, 0))
    dr = ImageDraw.Draw(ring)
    dr.ellipse([cx - r * 1.9, cy - r * 0.42, cx + r * 1.9, cy + r * 0.42],
               outline=pal["chrome"][0] + (200,), width=7)
    img.alpha_composite(ring)
    # planet disc with horizontal bands
    mask = Image.new("L", img.size, 0)
    dm = ImageDraw.Draw(mask)
    dm.ellipse([cx - r, cy - r, cx + r, cy + r], fill=255)
    bands = Image.new("RGBA", img.size, (0, 0, 0, 0))
    db = ImageDraw.Draw(bands)
    cols = [pal["chrome"][0], pal["accent2"], pal["chrome"][1],
            pal["clouds"][0], pal["chrome"][0], pal["chrome"][2]]
    n = len(cols)
    for i, c in enumerate(cols):
        y0 = cy - r + 2 * r * i / n
        y1 = cy - r + 2 * r * (i + 1) / n
        db.rectangle([cx - r, y0, cx + r, y1], fill=c + (235,))
    bands = bands.filter(ImageFilter.GaussianBlur(max(3, r // 14)))
    bands.putalpha(mask)
    img.alpha_composite(bands)
    # front arc of the ring over the planet
    front = Image.new("RGBA", img.size, (0, 0, 0, 0))
    df = ImageDraw.Draw(front)
    df.arc([cx - r * 1.9, cy - r * 0.42, cx + r * 1.9, cy + r * 0.42],
           start=8, end=172, fill=pal["gold"] + (230,), width=7)
    img.alpha_composite(front)
    return img


def crystal(img, x, y, wdt, hgt, pal, tilt=0.0):
    """One faceted floating crystal with neon edges."""
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    tip = (x + tilt * hgt, y - hgt)
    base_l = (x - wdt / 2, y)
    base_r = (x + wdt / 2, y)
    mid_l = (x - wdt / 2, y - hgt * 0.28)
    mid_r = (x + wdt / 2, y - hgt * 0.28)
    d.polygon([tip, mid_r, base_r, base_l, mid_l],
              fill=pal["accent2"] + (150,))
    d.polygon([tip, (x, y), base_r, mid_r], fill=pal["chrome"][0] + (170,))
    d.polygon([tip, mid_l, base_l, (x, y)], fill=pal["clouds"][0] + (170,))
    for a, b in ([tip, mid_r], [tip, mid_l], [mid_r, base_r],
                 [mid_l, base_l], [tip, (x, y)]):
        d.line([a, b], fill=(255, 255, 255, 230), width=3)
    add_glow(img, layer, blur=8)
    return img


def draw_traveller(img, cx, foot_y, s, pal, pose="back", seed=1):
    """The hooded traveller: dark airbrushed silhouette, glowing rim
    light, glowing eyes in the hood's shadow, sigil on the chest.
    s = figure height in px. Poses: back / walk / reach / front."""
    rng = random.Random(seed)
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    u = s / 100.0  # unit
    head_cy = foot_y - s * 0.86
    # cloak body
    shoulder_y = foot_y - s * 0.72
    hem_y = foot_y
    hem_w = s * 0.30
    pts = [(cx - s * 0.13, shoulder_y), (cx + s * 0.13, shoulder_y),
           (cx + hem_w, hem_y - s * 0.02),
           (cx + hem_w * 0.7, hem_y), (cx + hem_w * 0.35, hem_y - s * 0.015),
           (cx, hem_y + s * 0.01),
           (cx - hem_w * 0.35, hem_y - s * 0.015),
           (cx - hem_w * 0.7, hem_y), (cx - hem_w, hem_y - s * 0.02)]
    d.polygon(pts, fill=(10, 6, 22, 255))
    # hood: pointed arch over the head
    hood = [(cx - s * 0.115, shoulder_y + s * 0.02),
            (cx - s * 0.125, head_cy + s * 0.02),
            (cx - s * 0.085, head_cy - s * 0.09),
            (cx - s * 0.02, head_cy - s * 0.135),
            (cx + s * 0.015, head_cy - s * 0.16),   # hood peak
            (cx + s * 0.075, head_cy - s * 0.10),
            (cx + s * 0.125, head_cy + s * 0.02),
            (cx + s * 0.115, shoulder_y + s * 0.02)]
    d.polygon(hood, fill=(14, 8, 30, 255))
    # face void (darker) + glowing eyes
    face_cy = head_cy - s * 0.015
    d.ellipse([cx - s * 0.055, face_cy - s * 0.045,
               cx + s * 0.055, face_cy + s * 0.05], fill=(2, 1, 6, 255))
    if pose in ("front", "reach"):
        for dx in (-1, 1):
            d.ellipse([cx + dx * s * 0.022 - s * 0.008, face_cy - s * 0.008,
                       cx + dx * s * 0.022 + s * 0.008, face_cy + s * 0.008],
                      fill=pal["accent"] + (255,))
    # rim light: bright edge on one side
    rim = Image.new("RGBA", img.size, (0, 0, 0, 0))
    dr = ImageDraw.Draw(rim)
    dr.line([(cx + s * 0.115, shoulder_y), (cx + hem_w, hem_y - s * 0.02)],
            fill=pal["rim"] + (255,), width=max(3, int(u * 2)))
    dr.arc([cx - s * 0.125, head_cy - s * 0.16, cx + s * 0.125, head_cy + s * 0.03],
           start=-70, end=60, fill=pal["rim"] + (255,), width=max(3, int(u * 2)))
    layer.alpha_composite(rim.filter(ImageFilter.GaussianBlur(2)))
    # chest sigil (glows through the cloak)
    sig = Image.new("RGBA", img.size, (0, 0, 0, 0))
    ds = ImageDraw.Draw(sig)
    scy = foot_y - s * 0.55
    ds.ellipse([cx - s * 0.035, scy - s * 0.035, cx + s * 0.035, scy + s * 0.035],
               outline=pal["accent"] + (255,), width=max(2, int(u)))
    ds.ellipse([cx - s * 0.012, scy - s * 0.012, cx + s * 0.012, scy + s * 0.012],
               fill=pal["gold"] + (255,))
    layer.alpha_composite(sig.filter(ImageFilter.GaussianBlur(1)))
    # arms / staff per pose
    if pose == "reach":
        arm = Image.new("RGBA", img.size, (0, 0, 0, 0))
        da = ImageDraw.Draw(arm)
        da.line([(cx + s * 0.10, shoulder_y + s * 0.06),
                 (cx + s * 0.30, shoulder_y - s * 0.22)],
                fill=(10, 6, 22, 255), width=max(6, int(u * 7)))
        da.ellipse([cx + s * 0.30 - s * 0.02, shoulder_y - s * 0.24,
                    cx + s * 0.30 + s * 0.02, shoulder_y - s * 0.20],
                   fill=pal["gold"] + (255,))
        layer.alpha_composite(arm)
    if pose in ("reach", "front"):
        staff = Image.new("RGBA", img.size, (0, 0, 0, 0))
        dst = ImageDraw.Draw(staff)
        sx = cx - s * 0.20
        dst.line([(sx, foot_y - s * 0.02), (sx, foot_y - s * 0.95)],
                 fill=(24, 16, 40, 255), width=max(5, int(u * 5)))
        dst.ellipse([sx - s * 0.045, foot_y - s * 1.02,
                     sx + s * 0.045, foot_y - s * 0.93],
                    fill=pal["accent"] + (255,))
        layer.alpha_composite(staff)
    add_glow(img, layer, blur=6)
    # soft ground shadow
    sh = Image.new("RGBA", img.size, (0, 0, 0, 0))
    dsh = ImageDraw.Draw(sh)
    dsh.ellipse([cx - hem_w * 1.1, foot_y - s * 0.01,
                 cx + hem_w * 1.1, foot_y + s * 0.03], fill=(0, 0, 0, 160))
    img.alpha_composite(sh.filter(ImageFilter.GaussianBlur(8)))
    return img


def ground_ridge(img, y, pal):
    d = ImageDraw.Draw(img)
    d.polygon([(0, y + 60), (img.width * 0.3, y - 40),
               (img.width * 0.62, y + 10), (img.width, y - 60),
               (img.width, img.height), (0, img.height)],
              fill=(8, 5, 18, 255))
    d.line([(0, y + 60), (img.width * 0.3, y - 40),
            (img.width * 0.62, y + 10), (img.width, y - 60)],
           fill=pal["rim"] + (160,), width=3)
    return img


# ---------------------------------------------------------------- shots
def render_shot(i, pal, w, h, seed=11):
    """Shot i (0..7) of the pilot. Returns a PIL RGB image."""
    img = nebula_bg(w, h, pal, seed + i * 7)
    cx, cy = w // 2, h // 2
    if i == 0:
        # OPENING: traveller big, back to camera, ringed planet + sigil sky
        ringed_planet(img, cx + w // 5, h // 4, int(w * 0.30), pal)
        draw_sigil(img, cx - w // 4, h // 5, int(w * 0.13), pal, seed + 1)
        ground_ridge(img, int(h * 0.86), pal)
        draw_traveller(img, cx, int(h * 0.88), int(h * 0.42), pal,
                       pose="back", seed=seed)
    elif i == 1:
        # chrome causeway through the nebula
        d = ImageDraw.Draw(img)
        for k in range(7):
            t = k / 6
            y = int(h * (0.42 + 0.48 * t))
            ww = int(w * (0.06 + 0.44 * t))
            d.polygon([(cx - ww, y), (cx + ww, y),
                       (cx + ww * 0.82, y + 46), (cx - ww * 0.82, y + 46)],
                      outline=pal["chrome"][0] + (220,), width=4)
            d.line([(cx - ww, y), (cx + ww, y)],
                   fill=pal["accent"] + (200,), width=3)
        draw_traveller(img, cx, int(h * 0.62), int(h * 0.20), pal,
                       pose="walk", seed=seed + 2)
        # glow pool under the traveller's feet for depth
        pool = Image.new("RGBA", img.size, (0, 0, 0, 0))
        dp = ImageDraw.Draw(pool)
        dp.ellipse([cx - 90, int(h * 0.62) - 14, cx + 90, int(h * 0.62) + 22],
                   fill=pal["accent"] + (120,))
        add_glow(img, pool, blur=16)
        draw_sigil(img, cx, int(h * 0.30), int(w * 0.10), pal, seed + 3)
    elif i == 2:
        # giant sigil gate; traveller small before it
        draw_sigil(img, cx, int(h * 0.42), int(w * 0.42), pal, seed + 4,
                   glow_blur=30, line=8)
        ground_ridge(img, int(h * 0.88), pal)
        draw_traveller(img, cx, int(h * 0.90), int(h * 0.16), pal,
                       pose="front", seed=seed + 5)
    elif i == 3:
        # crystal forest; traveller reaching to a crystal
        for (x, y, wd, hg, tl) in [
                (w * 0.16, h * 0.86, 90, 420, -0.10),
                (w * 0.34, h * 0.90, 130, 620, 0.06),
                (w * 0.68, h * 0.88, 110, 520, -0.05),
                (w * 0.86, h * 0.84, 80, 360, 0.12)]:
            crystal(img, int(x), int(y), int(wd * w / 1080),
                    int(hg * h / 1920), pal, tilt=tl)
        draw_traveller(img, int(w * 0.52), int(h * 0.90), int(h * 0.24),
                       pal, pose="reach", seed=seed + 6)
    elif i == 4:
        # nebula storm: vortex + starburst, traveller reaching up
        draw_sigil(img, cx, int(h * 0.30), int(w * 0.20), pal, seed + 7)
        chrome_sphere(img, int(w * 0.78), int(h * 0.62), int(w * 0.14), pal)
        ground_ridge(img, int(h * 0.88), pal)
        draw_traveller(img, cx, int(h * 0.90), int(h * 0.26), pal,
                       pose="reach", seed=seed + 8)
    elif i == 5:
        # chrome planet rise over a striped synthwave sun
        sun = Image.new("RGBA", img.size, (0, 0, 0, 0))
        dsun = ImageDraw.Draw(sun)
        sun_cx, sun_cy, sun_r = cx, int(h * 0.66), 200
        for k in range(9):  # gold bars, gaps widening toward the bottom
            y0 = sun_cy - sun_r + k * 44
            gap = 4 + k * 3
            dsun.rectangle([sun_cx - sun_r, y0, sun_cx + sun_r,
                            y0 + 44 - gap], fill=pal["gold"] + (255,))
        smask = Image.new("L", img.size, 0)
        dsm = ImageDraw.Draw(smask)
        dsm.ellipse([sun_cx - sun_r, sun_cy - sun_r,
                     sun_cx + sun_r, sun_cy + sun_r], fill=255)
        sun.putalpha(ImageChops.multiply(sun.split()[3], smask))
        add_glow(img, sun, blur=14)
        ringed_planet(img, int(w * 0.72), int(h * 0.26), int(w * 0.22), pal)
        ground_ridge(img, int(h * 0.86), pal)
        draw_traveller(img, int(w * 0.30), int(h * 0.88), int(h * 0.20),
                       pal, pose="back", seed=seed + 9)
    elif i == 6:
        # rune constellation: traveller traces runes among the stars
        d = ImageDraw.Draw(img)
        pts = [(w * 0.2, h * 0.22), (w * 0.42, h * 0.14), (w * 0.66, h * 0.24),
               (w * 0.82, h * 0.16), (w * 0.74, h * 0.36), (w * 0.5, h * 0.30)]
        for a, b in zip(pts, pts[1:]):
            d.line([a, b], fill=pal["accent2"] + (220,), width=3)
        for (x, y) in pts:
            d.ellipse([x - 8, y - 8, x + 8, y + 8],
                      fill=pal["gold"] + (255,))
        draw_sigil(img, int(w * 0.30), int(h * 0.52), int(w * 0.12),
                   pal, seed + 10)
        ground_ridge(img, int(h * 0.88), pal)
        draw_traveller(img, int(w * 0.62), int(h * 0.90), int(h * 0.24),
                       pal, pose="reach", seed=seed + 11)
    else:
        # RETURN: same framing as the opening, traveller now holds the star
        ringed_planet(img, cx + w // 5, h // 4, int(w * 0.30), pal)
        draw_sigil(img, cx - w // 4, h // 5, int(w * 0.13), pal, seed + 12)
        ground_ridge(img, int(h * 0.86), pal)
        draw_traveller(img, cx, int(h * 0.88), int(h * 0.42), pal,
                       pose="front", seed=seed + 13)
        # the remembered star, held high on the staff's tip
        star = Image.new("RGBA", img.size, (0, 0, 0, 0))
        ds = ImageDraw.Draw(star)
        sx, sy = cx - int(h * 0.42 * 0.20), int(h * 0.88 - h * 0.42 * 0.98)
        for r, a in ((90, 90), (60, 160), (34, 255)):
            ds.ellipse([sx - r, sy - r, sx + r, sy + r],
                       fill=pal["gold"] + (a,))
        ds.line([sx - 130, sy, sx + 130, sy], fill=(255, 255, 255, 200), width=3)
        ds.line([sx, sy - 130, sx, sy + 130], fill=(255, 255, 255, 200), width=3)
        add_glow(img, star, blur=26)
    return img.convert("RGB")


# ---------------------------------------------------------------- sheet
def make_sheet(stills):
    """Tile 8 stills exactly like the kit: 248x441 each, 4 px padding,
    black, 4 across x 2 down -> 1004x886."""
    sheet = Image.new("RGB", (1004, 886), (0, 0, 0))
    for i, st in enumerate(stills):
        small = st.resize((248, 441), Image.LANCZOS)
        x = 4 + (i % 4) * (248 + 4)
        y = 4 + (i // 4) * (441 + 4)
        sheet.paste(small, (x, y))
    return sheet


# ---------------------------------------------------------------- audio
def synth_pad(path, duration):
    """60 s New Age synth pad: slow chord changes, detuned voices,
    soft attack/release, a sparse pentatonic sparkle on top."""
    sr = 22050
    n = int(sr * duration)
    t = np.arange(n) / sr
    chords = [  # (seconds, [freqs])
        (0.0, [110.00, 130.81, 164.81, 196.00, 246.94]),   # Am9
        (15.0, [87.31, 110.00, 130.81, 164.81, 220.00]),   # Fmaj7
        (30.0, [130.81, 164.81, 196.00, 246.94, 329.63]),  # Cmaj7
        (45.0, [98.00, 123.47, 146.83, 185.00, 246.94]),   # G add
    ]
    y = np.zeros(n)
    for start, freqs in chords:
        seg = np.zeros(n)
        for f in freqs:
            for det in (0.0, 0.004):
                ph = 2 * np.pi * f * (1 + det) * t
                seg += 0.16 * np.sin(ph) + 0.07 * np.sin(2 * ph) \
                    + 0.03 * np.sin(3 * ph)
        # slow attack / release envelope over the chord's 15 s
        env = np.zeros(n)
        i0 = int(start * sr)
        i1 = min(n, int((start + 15.5) * sr))
        m = i1 - i0
        attack = np.minimum(1.0, np.arange(m) / (4.0 * sr))
        release = np.minimum(1.0, np.arange(m)[::-1] / (3.0 * sr))
        env[i0:i1] = np.minimum(attack, release)
        y += seg * env
    # sparse pentatonic sparkle
    spark = [880.0, 1046.5, 1174.7, 1318.5, 1568.0, 1760.0]
    rng = random.Random(7)
    for at in np.arange(2.0, duration - 2.0, 3.7):
        f = rng.choice(spark)
        i0 = int(at * sr)
        m = int(2.2 * sr)
        i1 = min(n, i0 + m)
        tt = np.arange(i1 - i0) / sr
        env = np.exp(-tt * 1.8) * np.minimum(1.0, tt * 8)
        y[i0:i1] += 0.10 * env * np.sin(2 * np.pi * f * tt)
    # gentle echo for airiness
    echo = np.zeros(n)
    for delay, gain in ((0.45, 0.25), (0.9, 0.12)):
        d = int(delay * sr)
        echo[d:] += gain * y[:-d]
    y = y + echo
    y = 0.9 * y / np.max(np.abs(y))
    stereo = np.stack([y, y], axis=1)
    pcm = (stereo * 32767).astype(np.int16)
    import wave
    with wave.open(path, "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm.tobytes())


# ---------------------------------------------------------------- ffmpeg
def run(cmd, cwd=None):
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)
    if r.returncode != 0:
        print("FAILED:", " ".join(cmd))
        print(r.stdout[-2000:])
        print(r.stderr[-2000:])
        raise SystemExit(1)
    return r


def assemble_video(stills_dir, out_mp4, wav_path):
    """Slow push-in per shot (zoompan) + 0.5 s dissolves + pad audio."""
    seg_files = []
    for i in range(8):
        seg = os.path.join(stills_dir, "seg-%d.mp4" % i)
        run(["ffmpeg", "-v", "error", "-y", "-loop", "1", "-i",
             os.path.join(stills_dir, "still-%d.png" % i),
             "-vf", "zoompan=z='min(zoom+0.00045,1.12)':d=%d:x='iw/2-(iw/zoom/2)':"
                    "y='ih/2-(ih/zoom/2)':s=1080x1920:fps=24" % int(SHOT_SEC * FPS),
             "-t", str(SHOT_SEC), "-c:v", "libx264", "-pix_fmt", "yuv420p",
             "-preset", "veryfast", "-crf", "20", seg])
        seg_files.append(seg)
    # xfade chain
    filt = "[0:v][1:v]xfade=transition=fade:duration=%.1f:offset=%.1f[x1];" % (
        FADE_SEC, SHOT_SEC - FADE_SEC)
    last = "x1"
    off = SHOT_SEC - FADE_SEC
    for k in range(2, 8):
        off += SHOT_SEC - FADE_SEC
        filt += "[%s][%d:v]xfade=transition=fade:duration=%.1f:offset=%.1f[x%d];" % (
            last, k, FADE_SEC, off, k)
        last = "x%d" % k
    filt = filt[:-1]  # strip trailing ';' — last xfade output [x7] is final
    cmd = ["ffmpeg", "-v", "error", "-y"]
    for s in seg_files:
        cmd += ["-i", s]
    cmd += ["-i", wav_path, "-filter_complex", filt,
            "-map", "[x7]", "-map", "8:a", "-c:v", "libx264",
            "-preset", "veryfast", "-crf", "20", "-c:a", "aac",
            "-b:a", "128k", "-shortest", out_mp4]
    run(cmd)
    return out_mp4


def extract_keyframes(video, out_dir):
    """The kit's exact commands (see competition.yaml)."""
    r = run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
             "-of", "csv=p=0", video])
    dur = float(r.stdout.strip())
    for i in range(8):
        t = (i + 0.5) * dur / 8
        run(["ffmpeg", "-v", "error", "-y", "-ss", "%.3f" % t, "-i", video,
             "-frames:v", "1", "-vf",
             "scale=248:441:force_original_aspect_ratio=decrease,"
             "pad=248:441:(ow-iw)/2:(oh-ih)/2:black",
             os.path.join(out_dir, "still-%d.png" % i)])
    run(["ffmpeg", "-v", "error", "-y", "-i",
         os.path.join(out_dir, "still-%d.png"), "-vf",
         "tile=4x2:padding=4:color=black", "-frames:v", "1", "-q:v", "3",
         os.path.join(out_dir, "keyframes.jpg")])
    return dur


# ---------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--candidates", action="store_true",
                    help="render 3 palette-variant sheets for comparison")
    ap.add_argument("--final", action="store_true",
                    help="render the winning palette's full video + sheet")
    ap.add_argument("--palette", default="A", choices=list(PALETTES))
    ap.add_argument("--seed", type=int, default=11)
    args = ap.parse_args()

    os.makedirs(WORK, exist_ok=True)
    if args.candidates:
        for name, pal in PALETTES.items():
            stills = [render_shot(i, pal, 540, 960, args.seed)
                      for i in range(8)]
            sheet = make_sheet(stills)
            path = os.path.join(WORK, "cand-%s.jpg" % name)
            sheet.save(path, quality=88)
            print("candidate", name, path, os.path.getsize(path), "bytes")
        return

    if args.final:
        pal = PALETTES[args.palette]
        stills = [render_shot(i, pal, W, H, args.seed) for i in range(8)]
        for i, st in enumerate(stills):
            st.save(os.path.join(WORK, "still-%d.png" % i))
        print("stills rendered at %dx%d" % (W, H))
        wav = os.path.join(WORK, "pad.wav")
        synth_pad(wav, 8 * SHOT_SEC - 7 * FADE_SEC)
        video = os.path.join(ROOT, "video.mp4")
        assemble_video(WORK, video, wav)
        dur = extract_keyframes(video, WORK)
        import shutil
        shutil.copyfile(os.path.join(WORK, "keyframes.jpg"),
                        os.path.join(ROOT, "keyframes.jpg"))
        print("video: %s (%.2f s, %d bytes)" % (
            video, dur, os.path.getsize(video)))
        print("sheet: %s (%d bytes)" % (
            os.path.join(ROOT, "keyframes.jpg"),
            os.path.getsize(os.path.join(ROOT, "keyframes.jpg"))))
        return

    ap.print_help()
    return 2


if __name__ == "__main__":
    sys.exit(main())
