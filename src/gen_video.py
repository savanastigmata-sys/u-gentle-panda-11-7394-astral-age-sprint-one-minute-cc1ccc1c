#!/usr/bin/env python3
"""Astral Age Sprint — procedural 80s New Age space-magic video generator.

Fresh authoring for the v2 rebuild (post-open session). Everything is made
from scratch with PIL + numpy + ffmpeg: wispy nebula skies, chrome geometry,
glowing sigils, a hooded traveller who appears in shot 1 and returns in
shot 8, and a synthesised synth-pad soundtrack. No borrowed assets, no real
people, no text, no watermarks.

Modes:
  sheet     render the 8 shots at 248x441 for one palette and tile them
            into a 1004x886 comparison sheet (same geometry as keyframes.jpg)
  video     render the full 1080x1920, 60.5 s video (MP4, H.264 + AAC)
  keyframes rebuild keyframes.jpg from video.mp4 with the EXACT commands
            from the kit RULES.txt
  audio     synthesise the synth-pad WAV only
"""

import argparse
import math
import os
import random
import struct
import subprocess
import sys
import wave

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

FPS = 24
SHOT_S = 8
FRAMES_PER_SHOT = FPS * SHOT_S          # 192
DISSOLVE = 12                            # 0.5 s cross-dissolve
W, H = 1080, 1920                        # output frame
BASE_W, BASE_H = 1296, 2304              # shot base (1.2x, headroom for push-in)
DURATION = 60.5

PALETTES = {
    "violet": {
        "sky_top": "#160a2e", "sky_mid": "#2c0f52", "sky_bot": "#4a1a6e",
        "neb1": "#ff4fd8", "neb2": "#37e6ff", "neb3": "#b26bff",
        "chrome_hi": "#e8ecff", "chrome_lo": "#5a5f8a",
        "sigil": "#ff7ad9", "rim": "#ff8ae2",
        "staff_glow": "#8ef2ff", "eyes": "#ffd76a", "star_gold": "#ffd76a",
        "sun_top": "#ffe66d", "sun_bot": "#ff5e8a",
        "crystal": "#7df9ff", "crystal_tip": "#e0fbff",
    },
    "teal": {
        "sky_top": "#04222e", "sky_mid": "#07384a", "sky_bot": "#0a5568",
        "neb1": "#2ee6ff", "neb2": "#4dffe0", "neb3": "#2a9fd8",
        "chrome_hi": "#e6fbff", "chrome_lo": "#4a7a8a",
        "sigil": "#54f0ff", "rim": "#6ff2ff",
        "staff_glow": "#a5ffe9", "eyes": "#ffe9a0", "star_gold": "#ffd76a",
        "sun_top": "#fff3a0", "sun_bot": "#2ee6a8",
        "crystal": "#5ef2d6", "crystal_tip": "#d8fff4",
    },
    "gold": {
        "sky_top": "#230d1e", "sky_mid": "#4a1e28", "sky_bot": "#6e3a1e",
        "neb1": "#ffc95e", "neb2": "#ff7a6e", "neb3": "#ff9e5e",
        "chrome_hi": "#fff3d6", "chrome_lo": "#8a6a4a",
        "sigil": "#ffc95e", "rim": "#ffbe6e",
        "staff_glow": "#ffe9a0", "eyes": "#ffd76a", "star_gold": "#ffd76a",
        "sun_top": "#fff0a0", "sun_bot": "#ff7a3c",
        "crystal": "#ffd27d", "crystal_tip": "#fff6dd",
    },
}


def _hex(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def _star_points(cx, cy, r_out, r_in, n=5, rot=-90.0):
    pts = []
    for i in range(2 * n):
        r = r_out if i % 2 == 0 else r_in
        a = math.radians(rot + i * 180.0 / n)
        pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    return pts


def _line_loop(draw, pts, fill, width):
    draw.line(pts + [pts[0]], fill=fill, width=width, joint="curve")


def nebula(size, pal, seed, density=1.0):
    """Wispy airbrushed nebula: vertical gradient + soft elongated blobs."""
    w, h = size
    hw, hh = max(8, w // 2), max(8, h // 2)
    top = np.array(_hex(pal["sky_top"]), float)
    mid = np.array(_hex(pal["sky_mid"]), float)
    bot = np.array(_hex(pal["sky_bot"]), float)
    col = np.zeros((hh, 3))
    for y in range(hh):
        t = y / max(1, hh - 1)
        col[y] = top + (mid - top) * (t / 0.55) if t < 0.55 else \
            mid + (bot - mid) * ((t - 0.55) / 0.45)
    g = np.zeros((hh, hw, 3), dtype=np.uint8)
    g[:] = col[:, None, :]
    base = Image.fromarray(g, "RGB").convert("RGBA")
    ov = Image.new("RGBA", (hw, hh), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)
    rng = random.Random(seed)
    neb_cols = [pal["neb1"], pal["neb2"], pal["neb3"]]
    for _ in range(6):  # large soft washes
        cx, cy = rng.uniform(0, hw), rng.uniform(0, hh)
        rx, ry = rng.uniform(140, 320), rng.uniform(70, 180)
        d.ellipse([cx - rx, cy - ry, cx + rx, cy + ry],
                  fill=_hex(rng.choice(neb_cols)) + (rng.randint(10, 22),))
    for _ in range(int(110 * density)):  # small wispy blobs, stretched flat
        cx, cy = rng.uniform(0, hw), rng.uniform(0, hh)
        rx, ry = rng.uniform(25, 120), rng.uniform(8, 34)
        d.ellipse([cx - rx, cy - ry, cx + rx, cy + ry],
                  fill=_hex(rng.choice(neb_cols)) + (rng.randint(8, 30),))
    ov = ov.filter(ImageFilter.GaussianBlur(9))
    base.alpha_composite(ov)
    base = base.resize((w, h), Image.BICUBIC).filter(ImageFilter.GaussianBlur(1.2))
    d2 = ImageDraw.Draw(base)
    rng2 = random.Random(seed + 999)
    for _ in range(130):
        x, y = rng2.uniform(0, w), rng2.uniform(0, h)
        r = rng2.choice([1, 1, 1, 2])
        c = rng2.choice([(255, 255, 255), (190, 240, 255), (255, 210, 240)])
        d2.ellipse([x - r, y - r, x + r, y + r],
                   fill=c + (rng2.randint(90, 235),))
    return base


def chrome_disc(base, cx, cy, r, pal):
    """Airbrushed chrome disc: radial light + soft horizontal bands."""
    s = int(r * 2)
    yy, xx = np.mgrid[0:s, 0:s]
    yy = yy.astype(np.float64)
    xx = xx.astype(np.float64)
    dx = (xx - r) / r
    dy = (yy - r) / r
    light = np.clip(0.75 - 0.25 * (dx + dy) / 1.414, 0.2, 1.0)
    bands = 0.88 + 0.12 * np.sin(yy * 0.16)
    hi = np.array(_hex(pal["chrome_hi"]), float)
    lo = np.array(_hex(pal["chrome_lo"]), float)
    img = lo[None, None, :] + (hi - lo)[None, None, :] * \
        light[..., None] * bands[..., None]
    disc = Image.fromarray(np.clip(img, 0, 255).astype(np.uint8), "RGB")
    disc = disc.filter(ImageFilter.GaussianBlur(3)).convert("RGBA")
    mask = Image.new("L", (s, s), 0)
    ImageDraw.Draw(mask).ellipse([3, 3, s - 3, s - 3], fill=255)
    disc.putalpha(mask.filter(ImageFilter.GaussianBlur(3)))
    base.alpha_composite(disc, (int(cx - r), int(cy - r)))


def ringed_planet(base, cx, cy, r, pal):
    ring_rx, ring_ry = r * 1.6, r * 0.34
    ring = Image.new("RGBA", base.size, (0, 0, 0, 0))
    rd = ImageDraw.Draw(ring)
    rd.ellipse([cx - ring_rx, cy - ring_ry, cx + ring_rx, cy + ring_ry],
               outline=_hex(pal["chrome_hi"]) + (200,),
               width=max(3, int(r * 0.03)))
    base.alpha_composite(ring.filter(ImageFilter.GaussianBlur(1.2)))
    chrome_disc(base, cx, cy, r, pal)
    front = Image.new("RGBA", base.size, (0, 0, 0, 0))
    ImageDraw.Draw(front).arc(
        [cx - ring_rx, cy - ring_ry, cx + ring_rx, cy + ring_ry], 0, 180,
        fill=_hex(pal["chrome_hi"]) + (255,), width=max(3, int(r * 0.035)))
    base.alpha_composite(front.filter(ImageFilter.GaussianBlur(1.0)))


def sigil(base, cx, cy, r, pal):
    col = _hex(pal["sigil"]) + (255,)
    glow = Image.new("RGBA", base.size, (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    for rr, wdt in ((r, 4), (int(r * 0.72), 3), (int(r * 0.45), 3)):
        gd.ellipse([cx - rr, cy - rr, cx + rr, cy + rr],
                   outline=col, width=max(2, wdt))
    _line_loop(gd, _star_points(cx, cy, int(r * 0.72), int(r * 0.30)),
               col, max(2, int(r * 0.02)))
    for px, py in _star_points(cx, cy, int(r * 0.72), int(r * 0.72), n=5):
        gd.ellipse([px - 4, py - 4, px + 4, py + 4], fill=col)
    for k in range(12):
        a = math.radians(k * 30)
        gd.line([cx + r * 0.98 * math.cos(a), cy + r * 0.98 * math.sin(a),
                 cx + r * 1.10 * math.cos(a), cy + r * 1.10 * math.sin(a)],
                fill=col, width=3)
    soft = glow.filter(ImageFilter.GaussianBlur(max(2, r // 14)))
    alpha = soft.split()[3].point(lambda v: v * 2 // 3)
    soft.putalpha(alpha)
    base.alpha_composite(soft)
    base.alpha_composite(glow)


def traveller(base, x, y_feet, h, pal, facing="back", staff=True,
              star_tip=False, reach=None):
    """Hooded traveller silhouette, same drawing at every scale."""
    w, ht = base.size
    cloak = (11, 7, 22, 255)
    rim = _hex(pal["rim"]) + (255,)
    sh = Image.new("RGBA", base.size, (0, 0, 0, 0))
    ImageDraw.Draw(sh).ellipse(
        [x - 0.36 * h, y_feet - 0.02 * h, x + 0.36 * h, y_feet + 0.06 * h],
        fill=(0, 0, 0, 140))
    base.alpha_composite(sh.filter(ImageFilter.GaussianBlur(max(2, int(0.03 * h)))))
    d = ImageDraw.Draw(base)
    pts = [(x - 0.30 * h, y_feet), (x + 0.30 * h, y_feet),
           (x + 0.20 * h, y_feet - 0.35 * h), (x + 0.13 * h, y_feet - 0.78 * h),
           (x + 0.10 * h, y_feet - 0.86 * h), (x - 0.10 * h, y_feet - 0.86 * h),
           (x - 0.13 * h, y_feet - 0.78 * h), (x - 0.20 * h, y_feet - 0.35 * h)]
    d.polygon(pts, fill=cloak)
    hx, hy, hr = x, y_feet - 0.92 * h, 0.15 * h
    d.ellipse([hx - hr, hy - hr, hx + hr, hy + hr], fill=cloak)
    fx, fy = x, y_feet - 0.90 * h
    d.ellipse([fx - 0.085 * h, fy - 0.10 * h, fx + 0.085 * h, fy + 0.10 * h],
              fill=(0, 0, 0, 255))
    if facing == "front":
        eye = _hex(pal["eyes"]) + (255,)
        for ex in (x - 0.032 * h, x + 0.032 * h):
            d.ellipse([ex - 0.011 * h, fy - 0.012 * h, ex + 0.011 * h,
                       fy + 0.012 * h], fill=eye)
        gl = Image.new("RGBA", base.size, (0, 0, 0, 0))
        gld = ImageDraw.Draw(gl)
        for ex in (x - 0.032 * h, x + 0.032 * h):
            gld.ellipse([ex - 0.03 * h, fy - 0.03 * h, ex + 0.03 * h,
                         fy + 0.03 * h], fill=_hex(pal["eyes"]) + (160,))
        base.alpha_composite(gl.filter(ImageFilter.GaussianBlur(max(2, int(0.02 * h)))))
    rim_layer = Image.new("RGBA", base.size, (0, 0, 0, 0))
    rd = ImageDraw.Draw(rim_layer)
    wdt = max(2, int(0.018 * h))
    rd.line([(x + 0.13 * h, y_feet - 0.78 * h), (x + 0.30 * h, y_feet)],
            fill=rim, width=wdt)
    rd.arc([hx - hr, hy - hr, hx + hr, hy + hr], -70, 60, fill=rim, width=wdt)
    base.alpha_composite(rim_layer.filter(ImageFilter.GaussianBlur(max(1, int(0.008 * h)))))
    if reach is not None:
        tx, ty = reach
        shx, shy = x + 0.12 * h, y_feet - 0.70 * h
        ImageDraw.Draw(base).line([(shx, shy), (tx, ty)], fill=cloak,
                                  width=max(2, int(0.03 * h)))
        gl3 = Image.new("RGBA", base.size, (0, 0, 0, 0))
        ImageDraw.Draw(gl3).ellipse(
            [tx - 0.03 * h, ty - 0.03 * h, tx + 0.03 * h, ty + 0.03 * h],
            fill=_hex(pal["staff_glow"]) + (170,))
        base.alpha_composite(gl3.filter(ImageFilter.GaussianBlur(max(2, int(0.02 * h)))))
    if staff:
        sx = x + 0.40 * h
        ImageDraw.Draw(base).line([(sx, y_feet), (sx, y_feet - 0.98 * h)],
                                  fill=(26, 16, 38, 255),
                                  width=max(2, int(0.016 * h)))
        if star_tip:
            tip = _star_points(sx, y_feet - 1.04 * h, 0.07 * h, 0.028 * h,
                               n=4, rot=-90)
            ImageDraw.Draw(base).polygon(tip, fill=_hex(pal["star_gold"]) + (255,))
            gl2 = Image.new("RGBA", base.size, (0, 0, 0, 0))
            ImageDraw.Draw(gl2).ellipse(
                [sx - 0.10 * h, y_feet - 1.14 * h, sx + 0.10 * h,
                 y_feet - 0.94 * h], fill=_hex(pal["star_gold"]) + (120,))
            base.alpha_composite(gl2.filter(ImageFilter.GaussianBlur(max(2, int(0.03 * h)))))
        else:
            ox, oy, orr = sx, y_feet - 1.02 * h, 0.045 * h
            gl2 = Image.new("RGBA", base.size, (0, 0, 0, 0))
            ImageDraw.Draw(gl2).ellipse(
                [ox - orr * 2, oy - orr * 2, ox + orr * 2, oy + orr * 2],
                fill=_hex(pal["staff_glow"]) + (130,))
            base.alpha_composite(gl2.filter(ImageFilter.GaussianBlur(max(2, int(0.025 * h)))))
            ImageDraw.Draw(base).ellipse(
                [ox - orr, oy - orr, ox + orr, oy + orr],
                fill=_hex(pal["staff_glow"]) + (255,))


def ground(base, y_top):
    w, h = base.size
    d = ImageDraw.Draw(base)
    pts = [(0, h), (w, h), (w, y_top + 30)]
    for x in range(w, -1, -120):
        pts.append((x, y_top + int(40 * math.sin(x / w * math.pi))))
    pts.append((0, y_top + 30))
    d.polygon(pts, fill=(5, 3, 12, 255))


def crystal(base, x, base_y, wdt, hgt, pal):
    pts = [(x - wdt / 2, base_y), (x + wdt / 2, base_y), (x, base_y - hgt)]
    d = ImageDraw.Draw(base)
    d.polygon(pts, fill=_hex(pal["crystal"]) + (255,))
    inner = [(x - wdt * 0.22, base_y), (x + wdt * 0.22, base_y),
             (x, base_y - hgt * 0.92)]
    d.polygon(inner, fill=_hex(pal["crystal_tip"]) + (200,))
    gl = Image.new("RGBA", base.size, (0, 0, 0, 0))
    ImageDraw.Draw(gl).ellipse([x - 18, base_y - hgt - 18, x + 18,
                                base_y - hgt + 18],
                               fill=_hex(pal["crystal_tip"]) + (150,))
    base.alpha_composite(gl.filter(ImageFilter.GaussianBlur(8)))


def synth_sun(base, cx, cy, r, pal):
    s = int(r * 2)
    top = np.array(_hex(pal["sun_top"]), float)
    bot = np.array(_hex(pal["sun_bot"]), float)
    ys = np.linspace(0, 1, s)[:, None, None]
    grad = (top + (bot - top) * ys).astype(np.uint8)
    grad = np.repeat(grad, s, axis=1)
    disc = Image.fromarray(grad, "RGB").convert("RGBA")
    mask = Image.new("L", (s, s), 0)
    md = ImageDraw.Draw(mask)
    md.ellipse([0, 0, s, s], fill=255)
    y = int(s * 0.52)
    gap = 3
    while y < s:
        md.rectangle([0, y, s, y + gap], fill=0)
        y += gap + int(s * 0.055)
        gap += 2
    disc.putalpha(mask)
    base.alpha_composite(disc, (int(cx - r), int(cy - r)))


def constellation(base, pal, seed):
    w, h = base.size
    rng = random.Random(seed)
    pts = [(rng.uniform(0.08 * w, 0.92 * w), rng.uniform(0.06 * h, 0.55 * h))
           for _ in range(12)]
    pts.sort(key=lambda p: p[0])
    layer = Image.new("RGBA", base.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    col = _hex(pal["staff_glow"]) + (220,)
    d.line(pts, fill=col, width=2, joint="curve")
    for i in range(0, len(pts) - 2, 3):
        d.line([pts[i], pts[i + 2]], fill=col, width=2)
    for px, py in pts:
        r = rng.choice([3, 3, 4, 5])
        d.ellipse([px - r, py - r, px + r, py + r], fill=col)
    base.alpha_composite(layer.filter(ImageFilter.GaussianBlur(1.5)))
    base.alpha_composite(layer)


def causeway(base, pal):
    w, h = base.size
    vpx, vpy = 0.50 * w, 0.42 * h
    layer = Image.new("RGBA", base.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    col = _hex(pal["chrome_hi"]) + (190,)
    for x0 in range(60, w, 80):
        d.line([(x0, h), (vpx, vpy)], fill=col, width=2)
    for j, y in enumerate([1050, 1200, 1360, 1530, 1700, 1860]):
        yy = y / 1920 * h
        d.line([(0, yy), (w, yy)], fill=col, width=2 + j)
    base.alpha_composite(layer.filter(ImageFilter.GaussianBlur(1.0)))
    pool = Image.new("RGBA", base.size, (0, 0, 0, 0))
    ImageDraw.Draw(pool).ellipse(
        [0.50 * w - 0.24 * w, 0.78 * h - 0.03 * h, 0.50 * w + 0.24 * w,
         0.78 * h + 0.03 * h], fill=_hex(pal["sigil"]) + (110,))
    base.alpha_composite(pool.filter(ImageFilter.GaussianBlur(18)))


def render_shot(shot, pal, size, seed_base=1000):
    """Render one shot's base frame (no motion). All layout is relative."""
    w, h = size
    seed = seed_base + shot * 17
    density = 1.4 if shot == 4 else 1.0
    base = nebula((w, h), pal, seed, density=density)
    if shot == 0:
        ringed_planet(base, 0.70 * w, 0.22 * h, 0.19 * w, pal)
        sigil(base, 0.20 * w, 0.16 * h, 0.10 * w, pal)
        ground(base, 0.88 * h)
        traveller(base, 0.40 * w, 0.91 * h, 0.49 * h, pal, facing="back")
    elif shot == 1:
        sigil(base, 0.50 * w, 0.18 * h, 0.08 * w, pal)
        causeway(base, pal)
        ground(base, 0.86 * h)
        traveller(base, 0.50 * w, 0.78 * h, 0.27 * h, pal, facing="back")
    elif shot == 2:
        sigil(base, 0.50 * w, 0.39 * h, 0.35 * w, pal)
        ground(base, 0.86 * h)
        traveller(base, 0.50 * w, 0.875 * h, 0.135 * h, pal, facing="back")
    elif shot == 3:
        for fx, fh, fw in ((0.11, 0.42, 0.13), (0.28, 0.30, 0.11),
                           (0.44, 0.47, 0.15), (0.61, 0.36, 0.12),
                           (0.78, 0.44, 0.14), (0.93, 0.28, 0.10)):
            crystal(base, fx * w, 0.88 * h, fw * w, fh * h, pal)
        ground(base, 0.86 * h)
        traveller(base, 0.65 * w, 0.83 * h, 0.25 * h, pal, facing="back",
                  reach=(0.61 * w, 0.55 * h))
    elif shot == 4:
        chrome_disc(base, 0.31 * w, 0.65 * h, 0.24 * w, pal)
        gl = Image.new("RGBA", base.size, (0, 0, 0, 0))
        ImageDraw.Draw(gl).ellipse(
            [0.31 * w - 0.30 * w, 0.65 * h - 0.30 * w, 0.31 * w + 0.30 * w,
             0.65 * h + 0.30 * w], fill=_hex(pal["staff_glow"]) + (70,))
        base.alpha_composite(gl.filter(ImageFilter.GaussianBlur(30)))
        ground(base, 0.86 * h)
        traveller(base, 0.74 * w, 0.86 * h, 0.27 * h, pal, facing="back",
                  reach=(0.45 * w, 0.55 * h))
    elif shot == 5:
        synth_sun(base, 0.50 * w, 0.60 * h, 0.28 * w, pal)
        ringed_planet(base, 0.72 * w, 0.22 * h, 0.16 * w, pal)
        ground(base, 0.88 * h)
        traveller(base, 0.50 * w, 0.91 * h, 0.16 * h, pal, facing="back")
    elif shot == 6:
        constellation(base, pal, seed + 5)
        sigil(base, 0.50 * w, 0.55 * h, 0.16 * w, pal)
        ground(base, 0.86 * h)
        traveller(base, 0.50 * w, 0.885 * h, 0.22 * h, pal, facing="back",
                  reach=(0.50 * w, 0.45 * h))
    elif shot == 7:
        ringed_planet(base, 0.70 * w, 0.22 * h, 0.19 * w, pal)
        sigil(base, 0.20 * w, 0.16 * h, 0.10 * w, pal)
        ground(base, 0.88 * h)
        traveller(base, 0.40 * w, 0.91 * h, 0.49 * h, pal, facing="front",
                  star_tip=True)
    return base.convert("RGB")


def shot_frames(base, n=FRAMES_PER_SHOT, zoom=1.10):
    """Slow push-in: crop a shrinking window, resize to output frame."""
    bw, bh = base.size
    for f in range(n):
        t = f / max(1, n - 1)
        s = 1.0 + (zoom - 1.0) * t
        cw, ch = bw / s, bh / s
        cx = bw / 2 + 24 * t
        cy = bh / 2 - 16 * t
        left = min(max(0.0, cx - cw / 2), bw - cw)
        top = min(max(0.0, cy - ch / 2), bh - ch)
        yield base.crop((left, top, left + cw, top + ch)).resize(
            (W, H), Image.BILINEAR)


def synth_audio(duration, out_path, sr=44100):
    """Synth pad: Am9 - Fmaj7 - Cmaj7 - G, + pentatonic sparkle. All numpy."""
    chords = [
        [110.00, 130.81, 164.81, 196.00, 246.94],   # Am9
        [87.31, 110.00, 130.81, 164.81],           # Fmaj7
        [130.81, 164.81, 196.00, 246.94],          # Cmaj7
        [98.00, 123.47, 146.83, 196.00],           # G
    ]
    chord_len = duration / 4.0
    total = int(duration * sr)
    mix = np.zeros(total, dtype=np.float64)
    seg_len = chord_len + 2.0
    seg_n = int(seg_len * sr)
    tt = np.arange(seg_n) / sr
    env = np.ones(seg_n)
    atk = int(2.0 * sr)
    env[:atk] = 0.5 - 0.5 * np.cos(np.pi * np.arange(atk) / atk)
    env[-atk:] = 0.5 + 0.5 * np.cos(np.pi * np.arange(atk) / atk)
    lfo = 1.0 + 0.18 * np.sin(2 * np.pi * 0.05 * tt)
    for ci, notes in enumerate(chords):
        seg = np.zeros(seg_n)
        for fq in notes:
            seg += np.sin(2 * np.pi * fq * tt) \
                + 0.4 * np.sin(2 * np.pi * 2 * fq * tt) \
                + 0.15 * np.sin(2 * np.pi * 3 * fq * tt)
        seg *= 0.10 * env * lfo
        off = 0 if ci == 0 else int((ci * chord_len - 2.0) * sr)
        end = min(total, off + seg_n)
        mix[off:end] += seg[:end - off]
    rng = np.random.default_rng(7)
    pent = [440.00, 523.25, 587.33, 659.25, 783.99, 880.00, 1046.50]
    for _ in range(36):
        t0 = rng.uniform(1.0, duration - 2.0)
        fq = float(rng.choice(pent))
        ln = int(1.2 * sr)
        st = int(t0 * sr)
        en = min(total, st + ln)
        t = np.arange(en - st) / sr
        pluck = (np.sin(2 * np.pi * fq * t)
                 + 0.3 * np.sin(2 * np.pi * 2 * fq * t)) \
            * np.exp(-t / 0.5) * float(rng.uniform(0.08, 0.15))
        mix[st:en] += pluck
    peak = np.max(np.abs(mix))
    if peak > 0:
        mix *= 0.75 / peak
    pcm = (mix * 32767).astype(np.int16)
    stereo = np.repeat(pcm[:, None], 2, axis=1)
    with wave.open(out_path, "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(stereo.tobytes())
    print("audio: %s (%.1f s)" % (out_path, duration))


def render_video(palette_name, out_mp4, workdir):
    pal = PALETTES[palette_name]
    os.makedirs(workdir, exist_ok=True)
    print("rendering 8 shot bases (%s) ..." % palette_name)
    bases = [render_shot(i, pal, (BASE_W, BASE_H),
                         seed_base=1000 + list(PALETTES).index(palette_name) * 101)
             for i in range(8)]
    audio_path = os.path.join(workdir, "pad.wav")
    synth_audio(DURATION, audio_path)
    cmd = ["ffmpeg", "-y",
           "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "%dx%d" % (W, H),
           "-r", str(FPS), "-i", "pipe:0",
           "-i", audio_path,
           "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "20",
           "-preset", "medium",
           "-c:a", "aac", "-b:a", "128k", "-shortest",
           "-movflags", "+faststart", out_mp4]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    total = 0
    tail = None
    for si, base in enumerate(bases):
        gen = shot_frames(base)
        if si == 0:
            for _ in range(FRAMES_PER_SHOT - DISSOLVE):
                proc.stdin.write(next(gen).tobytes())
                total += 1
            tail = [np.asarray(next(gen)) for _ in range(DISSOLVE)]
        else:
            head = [np.asarray(next(gen)) for _ in range(DISSOLVE)]
            for k in range(DISSOLVE):
                a = (k + 1) / (DISSOLVE + 1)
                bl = (tail[k].astype(np.float32) * (1 - a)
                      + head[k].astype(np.float32) * a).astype(np.uint8)
                proc.stdin.write(bl.tobytes())
                total += 1
            for _ in range(FRAMES_PER_SHOT - 2 * DISSOLVE):
                proc.stdin.write(next(gen).tobytes())
                total += 1
            tail = [np.asarray(next(gen)) for _ in range(DISSOLVE)]
    for fr in tail:
        proc.stdin.write(np.asarray(fr).tobytes())
        total += 1
    proc.stdin.close()
    rc = proc.wait()
    print("video: %s (%d frames, ffmpeg rc=%d)" % (out_mp4, total, rc))
    if rc != 0:
        raise SystemExit("ffmpeg failed")


def make_keyframes(video_path, out_jpg):
    """Rebuild keyframes.jpg with the EXACT commands from the kit RULES.txt."""
    import json
    probe = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "csv=p=0", video_path], capture_output=True, text=True)
    dur = float(probe.stdout.strip())
    print("duration: %.3f s" % dur)
    workdir = os.path.dirname(os.path.abspath(out_jpg))
    for i in range(8):
        t = (i + 0.5) * dur / 8
        still = os.path.join(workdir, "still-%d.png" % i)
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", "%.3f" % t,
                        "-i", video_path, "-frames:v", "1", "-vf",
                        "scale=248:441:force_original_aspect_ratio=decrease,"
                        "pad=248:441:(ow-iw)/2:(oh-ih)/2:black",
                        still], check=True)
    q = 3
    while True:
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i",
                        os.path.join(workdir, "still-%d.png"),
                        "-vf", "tile=4x2:padding=4:color=black",
                        "-frames:v", "1", "-q:v", str(q), out_jpg], check=True)
        size = os.path.getsize(out_jpg)
        print("keyframes: %s (%d bytes, q=%d)" % (out_jpg, size, q))
        if size <= 1048576 or q >= 8:
            break
        q = 8
    im = Image.open(out_jpg)
    print("keyframes size: %dx%d" % im.size)


def make_sheet(palette_name, out_jpg):
    """Comparison sheet: 8 shots at 248x441, tiled 4x2 (same geometry)."""
    pal = PALETTES[palette_name]
    seed_base = 1000 + list(PALETTES).index(palette_name) * 101
    sheet = Image.new("RGB", (1004, 886), (0, 0, 0))
    for i in range(8):
        still = render_shot(i, pal, (248, 441), seed_base=seed_base)
        col, row = i % 4, i // 4
        sheet.paste(still, (col * 252, row * 445))
    sheet.save(out_jpg, quality=85)
    print("sheet: %s (%d bytes)" % (out_jpg, os.path.getsize(out_jpg)))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["sheet", "video", "keyframes", "audio"])
    ap.add_argument("--palette", choices=list(PALETTES), default="violet")
    ap.add_argument("--out", required=True)
    ap.add_argument("--workdir", default="work")
    ap.add_argument("--video", default="")
    args = ap.parse_args()
    if args.mode == "sheet":
        make_sheet(args.palette, args.out)
    elif args.mode == "video":
        render_video(args.palette, args.out, args.workdir)
    elif args.mode == "keyframes":
        if not args.video:
            raise SystemExit("keyframes mode needs --video <video.mp4>")
        make_keyframes(args.video, args.out)
    elif args.mode == "audio":
        synth_audio(DURATION, args.out)


if __name__ == "__main__":
    main()
