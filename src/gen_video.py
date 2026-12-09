#!/usr/bin/env python3
"""Astral Age Sprint v2 (iterasi R-14) — generator pilot 60 detik.

Satu program yang membuat semuanya sendiri dari spesifikasi: 8 shot vertikal
1080x1920 bergaya 80s New Age space magic fantasy (nebula, geometri chrome,
sigil menyala, traveller berkerudung), dirangkai jadi video.mp4 60 detik
(H.264 + synth pad AAC) dengan gerakan zoom lambat per shot, lalu mengambil
sheet 8 stills keyframes.jpg dengan perintah kit yang persis.

Cerita 60 detik, "The Traveller Wakes the Star" — traveller berkerudung yang
sama muncul di shot pertama dan kembali di shot terakhir, memegang bintang:
  1. The Waking     — traveller BESAR, mata amber, planet bercincin, halo sigil
  2. The Chrome Stair — piramida chrome + gerbang cahaya, palet teal/cyan
  3. The Sigil      — sigil bintang pink raksasa, tongkat meresonansi
  4. Crystal Spires — menara kristal cyan, berkas cahaya
  5. The Sun Gate   — matahari synthwave amber raksasa, traveller mengangkat tongkat
  6. The Star Map   — peta bintang raksasa, traveller menyentuh satu bintang
  7. The Casting    — tongkat meledakkan cahaya, cincin sigil mengembang
  8. The Dawn       — bookend shot 1: traveller besar memegang bintang, fajar emas

Semua visual prosedural (PIL + numpy), seed tetap -> deterministik.
Tidak ada aset pinjaman, orang asli, logo, atau karakter properti lain.
"""

import math
import os
import random
import struct
import subprocess
import sys
import wave

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

SEED = 20261209
W, H = 1080, 1920
SHOT_SECONDS = 7.5
N_SHOTS = 8
FPS = 25

# Palet 80s New Age: indigo dalam + neon magenta/cyan + emas.
INK = (10, 5, 26)          # langit paling gelap
DEEP = (26, 11, 46)        # indigo
VIOLET = (58, 20, 92)
MAGENTA = (255, 47, 136)
PINK = (255, 93, 162)
GOLD = (255, 209, 102)
AMBER = (255, 176, 32)
CYAN = (34, 211, 238)
ICE = (127, 247, 255)
TEAL = (16, 185, 165)
CREAM = (255, 244, 214)
CLOAK = (16, 8, 34)        # jubah traveller (nyaris hitam, ungu gelap)
FACE = (5, 2, 12)          # bayangan wajah di balik tudung

rng = random.Random(SEED)
np_rng = np.random.default_rng(SEED)


# ---------------------------------------------------------------- helpers
def lerp(a, b, t):
    return tuple(int(round(a[i] + (b[i] - a[i]) * t)) for i in range(3))


def vgrad(size, top, mid, bottom):
    """Gradien vertikal 3 titik -> Image RGB."""
    w, h = size
    top = np.array(top, dtype=np.float32)
    mid = np.array(mid, dtype=np.float32)
    bottom = np.array(bottom, dtype=np.float32)
    ys = np.linspace(0.0, 1.0, h, dtype=np.float32)
    cols = np.empty((h, 3), dtype=np.float32)
    upper = ys <= 0.55
    cols[upper] = top[None, :] + (mid - top)[None, :] * (ys[upper] / 0.55)[:, None]
    cols[~upper] = mid[None, :] + (bottom - mid)[None, :] * ((ys[~upper] - 0.55) / 0.45)[:, None]
    arr = np.repeat(cols[:, None, :], w, axis=1).astype(np.uint8)
    return Image.fromarray(arr, "RGB").convert("RGBA")


def nebula(base, blobs):
    """Awan nebula lembut: gambar blob warna di layer kecil, blur besar, naikkan.

    blobs: list (cx_frac, cy_frac, radius_frac, color, alpha).
    """
    small = Image.new("RGB", (270, 480), (0, 0, 0))
    d = ImageDraw.Draw(small)
    for cx, cy, r, color, _a in blobs:
        x, y, rr = cx * 270, cy * 480, r * 270
        d.ellipse([x - rr, y - rr * 1.6, x + rr, y + rr * 1.6], fill=color)
    small = small.filter(ImageFilter.GaussianBlur(28))
    small = small.resize((W, H), Image.BILINEAR).convert("RGBA")
    lit = np.minimum(np.asarray(base, dtype=np.uint16)
                     + np.asarray(small, dtype=np.uint16) * 3 // 4, 255).astype(np.uint8)
    lit[:, :, 3] = 255
    return Image.blend(base, Image.fromarray(lit, "RGBA"), 0.55)


def starfield(base, count, bright=1.0):
    """Bintang acak (seed tetap) + beberapa bintang besar bersinar."""
    d = ImageDraw.Draw(base, "RGBA")
    for _ in range(count):
        x = rng.uniform(0, W)
        y = rng.uniform(0, H * 0.92)
        r = rng.choice([1, 1, 1, 2, 2, 3])
        b = int(rng.uniform(120, 255) * bright)
        col = (b, b, min(255, b + 20))
        d.ellipse([x - r, y - r, x + r, y + r], fill=col + (255,))
    for _ in range(14):
        x = rng.uniform(0, W)
        y = rng.uniform(0, H * 0.85)
        r = rng.uniform(4, 9)
        glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        gd = ImageDraw.Draw(glow)
        gd.ellipse([x - r * 3, y - r * 3, x + r * 3, y + r * 3],
                   fill=(255, 255, 255, 60))
        glow = glow.filter(ImageFilter.GaussianBlur(6))
        base.alpha_composite(glow)
        d = ImageDraw.Draw(base, "RGBA")
        d.ellipse([x - r, y - r, x + r, y + r], fill=(255, 255, 255, 255))
        d.line([x - r * 2.4, y, x + r * 2.4, y], fill=(255, 255, 255, 200), width=2)
        d.line([x, y - r * 2.4, x, y + r * 2.4], fill=(255, 255, 255, 200), width=2)
    return base


def glow_layer(size, draw_fn, blur=18):
    """Layer cahaya: gambar bentuk terang di hitam, blur, kembalikan RGB."""
    layer = Image.new("RGB", size, (0, 0, 0))
    d = ImageDraw.Draw(layer)
    draw_fn(d)
    return layer.filter(ImageFilter.GaussianBlur(blur))


def screen(base, layer, strength=1.0):
    """Screen blend: cahaya menumpuk di atas gambar (RGBA aman)."""
    if layer.mode != "RGBA":
        layer = layer.convert("RGBA")
    a = np.asarray(base, dtype=np.float32)
    b = np.asarray(layer, dtype=np.float32) * strength
    out = 255.0 - (255.0 - a) * (255.0 - b) / 255.0
    out[:, :, 3] = 255
    return Image.fromarray(np.clip(out, 0, 255).astype(np.uint8), "RGBA")


def vignette(img, strength=0.42):
    """Gelapkan tepi secara radial (fokus ke tengah)."""
    arr = np.asarray(img, dtype=np.float32)
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    cx, cy = W / 2, H * 0.46
    dist = np.sqrt(((xx - cx) / (W * 0.62)) ** 2 + ((yy - cy) / (H * 0.62)) ** 2)
    mask = np.clip(1.0 - strength * np.clip(dist - 0.55, 0, 1) ** 1.5, 0, 1)
    return Image.fromarray((arr * mask[:, :, None]).astype(np.uint8))


def grain(img, amount=7):
    arr = np.asarray(img, dtype=np.int16)
    noise = np_rng.integers(-amount, amount + 1, size=(H, W, 1), dtype=np.int16)
    return Image.fromarray(np.clip(arr + noise, 0, 255).astype(np.uint8))


def ground(img, y, color=(8, 4, 20)):
    """Tanah gelap di bawah horizon."""
    d = ImageDraw.Draw(img)
    d.rectangle([0, y, W, H], fill=color)
    return img


# ---------------------------------------------------------------- elements
def draw_planet(img, cx, cy, r, bands=True, ring=True, tint=(235, 228, 255)):
    """Planet pucat bergaris + cincin miring."""
    d = ImageDraw.Draw(img, "RGBA")
    glow = glow_layer((W, H), lambda g: g.ellipse(
        [cx - r, cy - r, cx + r, cy + r], fill=(200, 190, 255)), blur=30)
    img2 = screen(img, glow, 0.8)
    d = ImageDraw.Draw(img2, "RGBA")
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=tint + (255,))
    if bands:
        for k in range(-3, 4):
            yy = cy + k * r * 0.24
            half = math.sqrt(max(0, r * r - (k * r * 0.24) ** 2))
            shade = 225 - abs(k) * 14
            d.rectangle([cx - half, yy - 3, cx + half, yy + 3],
                        fill=(shade, shade - 6, min(255, shade + 18), 90))
    if ring:
        ring_layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        rd = ImageDraw.Draw(ring_layer)
        rd.ellipse([cx - r * 1.75, cy - r * 0.34, cx + r * 1.75, cy + r * 0.34],
                   outline=(255, 255, 255, 220), width=5)
        rd.ellipse([cx - r * 1.55, cy - r * 0.26, cx + r * 1.55, cy + r * 0.26],
                   outline=(255, 255, 255, 130), width=3)
        ring_layer = ring_layer.rotate(8, center=(cx, cy), resample=Image.BICUBIC)
        img2.alpha_composite(ring_layer)
    return img2


def draw_sigil(img, cx, cy, r, color=PINK, gold=GOLD, with_star=True):
    """Sigil: cincin ganda + bintang 5 + centang jam, dengan cahaya."""
    def _shape(g):
        g.ellipse([cx - r, cy - r, cx + r, cy + r], outline=color, width=7)
        g.ellipse([cx - r * 0.72, cy - r * 0.72, cx + r * 0.72, cy + r * 0.72],
                  outline=gold, width=4)
        for k in range(12):
            a = math.pi * 2 * k / 12
            x0 = cx + math.cos(a) * r * 1.06
            y0 = cy + math.sin(a) * r * 1.06
            x1 = cx + math.cos(a) * r * 1.2
            y1 = cy + math.sin(a) * r * 1.2
            g.line([x0, y0, x1, y1], fill=color, width=5)
        if with_star:
            pts = []
            for k in range(10):
                ang = -math.pi / 2 + k * math.pi / 5
                rr = r * 0.66 if k % 2 == 0 else r * 0.27
                pts.append((cx + math.cos(ang) * rr, cy + math.sin(ang) * rr))
            g.polygon(pts, outline=color, width=6)
    glow = glow_layer((W, H), _shape, blur=22)
    img2 = screen(img, glow, 0.9)
    d = ImageDraw.Draw(img2, "RGBA")
    _shape(d)
    return img2


def draw_crystals(img, spikes, color=CYAN):
    """Menara kristal: segitiga tinggi dengan isi gradasi + tepi terang."""
    d = ImageDraw.Draw(img, "RGBA")
    for (x0, base_y, wdt, hgt, shade) in spikes:
        top = (x0, base_y - hgt)
        left = (x0 - wdt / 2, base_y)
        right = (x0 + wdt / 2, base_y)
        body = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        bd = ImageDraw.Draw(body)
        bd.polygon([top, right, left], fill=(color[0], color[1], color[2], shade))
        body = body.filter(ImageFilter.GaussianBlur(1))
        img.alpha_composite(body)
        d = ImageDraw.Draw(img, "RGBA")
        d.line([top, left], fill=(255, 255, 255, 230), width=4)
        d.line([top, right], fill=(180, 245, 255, 200), width=3)
        d.line([left, (x0, base_y - hgt * 0.55)], fill=(255, 255, 255, 90), width=3)
    glow = glow_layer((W, H), lambda g: [
        g.polygon([(x0, base_y - hgt), (x0 + wdt / 2, base_y), (x0 - wdt / 2, base_y)],
                  fill=(color[0] // 2, color[1] // 2, color[2] // 2))
        for (x0, base_y, wdt, hgt, _s) in spikes], blur=26)
    return screen(img, glow, 0.7)


def draw_sun(img, cx, cy, r, top=AMBER, bottom=MAGENTA):
    """Matahari synthwave: cakram gradasi + garis potong horizontal."""
    sun = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(sun)
    steps = 48
    for k in range(steps):
        t = k / steps
        col = lerp(top, bottom, t)
        y0 = cy - r + 2 * r * k / steps
        y1 = cy - r + 2 * r * (k + 1) / steps
        half = math.sqrt(max(0, r * r - ((y0 + y1) / 2 - cy) ** 2))
        d.rectangle([cx - half, y0, cx + half, y1], fill=col + (255,))
    gap = 10
    y = cy + r * 0.05
    while y < cy + r:
        thick = 4 + (y - cy) / r * 16
        d.rectangle([cx - r, y, cx + r, y + thick], fill=(0, 0, 0, 0))
        y += gap + thick
        gap *= 1.35
    sun = sun.filter(ImageFilter.GaussianBlur(1))
    glow = glow_layer((W, H), lambda g: g.ellipse(
        [cx - r, cy - r, cx + r, cy + r], fill=(255, 150, 60)), blur=42)
    img2 = screen(img, glow, 0.9)
    img2.alpha_composite(sun)
    d = ImageDraw.Draw(img2, "RGBA")
    y = cy + r * 0.05
    gap = 10
    while y < cy + r:
        thick = 4 + (y - cy) / r * 16
        half = math.sqrt(max(0, r * r - (y - cy) ** 2))
        d.rectangle([cx - half, y, cx + half, y + thick], fill=(26, 11, 46, 255))
        y += gap + thick
        gap *= 1.35
    return img2


def draw_constellation(img, cx, cy, span, n=14, color=ICE):
    """Rasi bintang: titik-titik terang terhubung garis, membentuk spiral."""
    pts = []
    for k in range(n):
        a = k * 2.4
        rr = span * (0.15 + 0.85 * k / n)
        pts.append((cx + math.cos(a) * rr, cy + math.sin(a) * rr * 0.62))
    glow = glow_layer((W, H), lambda g: [
        g.ellipse([x - 8, y - 8, x + 8, y + 8], fill=(180, 230, 255))
        for (x, y) in pts], blur=14)
    img2 = screen(img, glow, 0.9)
    d = ImageDraw.Draw(img2, "RGBA")
    for i in range(len(pts) - 1):
        d.line([pts[i], pts[i + 1]], fill=(color[0], color[1], color[2], 170), width=3)
    for (x, y) in pts:
        r = 5 if pts.index((x, y)) % 4 == 0 else 3
        d.ellipse([x - r, y - r, x + r, y + r], fill=(255, 255, 255, 255))
    return img2


# ---------------------------------------------------------------- traveller
def _cloak_poly(cx, gy, fh):
    """Siluet jubah: bahu sempit, mengembang ke bawah, tepi bergelombang."""
    return [
        (cx - 0.085 * fh, gy - 0.80 * fh),
        (cx - 0.105 * fh, gy - 0.62 * fh),
        (cx - 0.100 * fh, gy - 0.45 * fh),
        (cx - 0.135 * fh, gy - 0.22 * fh),
        (cx - 0.175 * fh, gy - 0.02 * fh),
        (cx - 0.150 * fh, gy),
        (cx + 0.150 * fh, gy),
        (cx + 0.175 * fh, gy - 0.02 * fh),
        (cx + 0.135 * fh, gy - 0.22 * fh),
        (cx + 0.100 * fh, gy - 0.45 * fh),
        (cx + 0.105 * fh, gy - 0.62 * fh),
        (cx + 0.085 * fh, gy - 0.80 * fh),
    ]


def draw_traveller(img, cx, gy, fh, rim=MAGENTA, pose="stand", light_dir=1):
    """Traveller berkerudung dengan identitas: mata amber, rim light, trim emas.

    pose: 'stand' (tongkat tertancap), 'raise' (tongkat terangkat),
          'reach' (tangan menjangkau), 'hold' (tangan menadah bintang).
    light_dir: +1 cahaya dari kanan, -1 dari kiri (arah rim light).
    """
    hx, hy = cx, gy - 0.88 * fh          # pusat tudung
    hr = 0.105 * fh                       # radius tudung
    # --- rim light: siluet digeser ke arah cahaya, lalu figur menutupinya
    rim_layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    rd = ImageDraw.Draw(rim_layer)
    shift = 7 * light_dir
    rd.polygon([(x + shift, y) for (x, y) in _cloak_poly(cx, gy, fh)],
               fill=rim + (255,))
    rd.ellipse([hx - hr + shift, hy - hr, hx + hr + shift, hy + hr],
               fill=rim + (255,))
    rim_layer = rim_layer.filter(ImageFilter.GaussianBlur(2))
    img.alpha_composite(rim_layer)
    # --- jubah + tudung
    d = ImageDraw.Draw(img, "RGBA")
    d.polygon(_cloak_poly(cx, gy, fh), fill=CLOAK + (255,))
    d.ellipse([hx - hr, hy - hr, hx + hr, hy + hr], fill=CLOAK + (255,))
    d.polygon([(hx - 0.09 * fh, hy - 0.02 * fh), (hx + 0.02 * fh, hy - 0.19 * fh),
               (hx + 0.10 * fh, hy - 0.03 * fh)], fill=CLOAK + (255,))
    # --- trim emas di tepi tudung (sisi cahaya)
    d.arc([hx - hr, hy - hr, hx + hr, hy + hr], start=200, end=330,
          fill=GOLD + (255,), width=max(3, int(fh * 0.012)))
    # --- wajah: bayangan + dua mata amber menyala
    d.ellipse([hx - 0.058 * fh, hy - 0.055 * fh, hx + 0.058 * fh, hy + 0.06 * fh],
              fill=FACE + (255,))
    eye_y = hy - 0.012 * fh
    eye_dx = 0.024 * fh
    eye_r = max(3, 0.009 * fh)
    glow = glow_layer((W, H), lambda g: [
        g.ellipse([hx - eye_dx - eye_r * 2, eye_y - eye_r * 2,
                   hx - eye_dx + eye_r * 2, eye_y + eye_r * 2], fill=(255, 176, 32)),
        g.ellipse([hx + eye_dx - eye_r * 2, eye_y - eye_r * 2,
                   hx + eye_dx + eye_r * 2, eye_y + eye_r * 2], fill=(255, 176, 32)),
    ], blur=10)
    img2 = screen(img, glow, 0.9)
    d = ImageDraw.Draw(img2, "RGBA")
    for ex in (hx - eye_dx, hx + eye_dx):
        d.ellipse([ex - eye_r, eye_y - eye_r, ex + eye_r, eye_y + eye_r],
                  fill=(255, 214, 110, 255))
        d.ellipse([ex - eye_r * 0.4, eye_y - eye_r * 0.4,
                   ex + eye_r * 0.4, eye_y + eye_r * 0.4], fill=(255, 255, 255, 255))
    # --- lengan + tongkat sesuai pose
    shoulder = (cx + 0.07 * fh * light_dir, gy - 0.74 * fh)
    staff_x = cx + 0.17 * fh * light_dir
    if pose == "stand":
        hand = (staff_x, gy - 0.60 * fh)
        d.line([shoulder, hand], fill=CLOAK + (255,), width=max(6, int(fh * 0.03)))
        img2 = _staff(d, img2, staff_x, gy - 0.04 * fh, gy - 1.04 * fh, fh)
    elif pose == "raise":
        hand = (cx + 0.24 * fh * light_dir, gy - 1.02 * fh)
        d.line([shoulder, hand], fill=CLOAK + (255,), width=max(6, int(fh * 0.03)))
        img2 = _staff(d, img2, hand[0], hand[1] + 0.10 * fh, hand[1] - 0.22 * fh, fh,
                      tilt=0.35 * light_dir)
    elif pose == "reach":
        hand = (cx + 0.26 * fh * light_dir, gy - 1.08 * fh)
        d.line([shoulder, hand], fill=CLOAK + (255,), width=max(6, int(fh * 0.03)))
        img2 = _staff(d, img2, cx - 0.17 * fh * light_dir, gy - 0.04 * fh,
                      gy - 1.00 * fh, fh)
    elif pose == "hold":
        for hx2 in (cx - 0.03 * fh, cx + 0.11 * fh):
            d.line([(cx + 0.06 * fh, gy - 0.72 * fh), (hx2, gy - 0.62 * fh)],
                   fill=CLOAK + (255,), width=max(6, int(fh * 0.03)))
        img2 = _staff(d, img2, cx - 0.19 * fh, gy - 0.04 * fh, gy - 0.98 * fh, fh)
    return img2


def _staff(d, img, x_top_x, y_bottom, y_top, fh, tilt=0.0):
    """Tongkat + orb cyan menyala di ujungnya."""
    x0 = x_top_x
    x1 = x_top_x + tilt * fh
    d.line([(x0, y_bottom), (x1, y_top)], fill=(122, 88, 40, 255),
           width=max(4, int(fh * 0.014)))
    d.line([(x0, y_bottom), (x1, y_top)], fill=(212, 164, 84, 255),
           width=max(2, int(fh * 0.006)))
    ox, oy = x1, y_top - 0.02 * fh
    or_ = 0.038 * fh
    glow = glow_layer((W, H), lambda g: g.ellipse(
        [ox - or_ * 2.4, oy - or_ * 2.4, ox + or_ * 2.4, oy + or_ * 2.4],
        fill=(120, 230, 255)), blur=16)
    img2 = screen(img, glow, 1.0)
    d = ImageDraw.Draw(img2, "RGBA")
    d.ellipse([ox - or_, oy - or_, ox + or_, oy + or_], fill=(190, 250, 255, 255))
    d.ellipse([ox - or_ * 0.45, oy - or_ * 0.45, ox + or_ * 0.45, oy + or_ * 0.45],
              fill=(255, 255, 255, 255))
    return img2


def draw_star4(img, cx, cy, r, color=GOLD):
    """Bintang 4 titik (kilau) + cahaya."""
    def _shape(g):
        pts = [(cx, cy - r), (cx + r * 0.22, cy - r * 0.22), (cx + r, cy),
               (cx + r * 0.22, cy + r * 0.22), (cx, cy + r),
               (cx - r * 0.22, cy + r * 0.22), (cx - r, cy),
               (cx - r * 0.22, cy - r * 0.22)]
        g.polygon(pts, fill=color)
    glow = glow_layer((W, H), _shape, blur=20)
    img2 = screen(img, glow, 1.0)
    d = ImageDraw.Draw(img2, "RGBA")
    _shape(d)
    d.ellipse([cx - r * 0.2, cy - r * 0.2, cx + r * 0.2, cy + r * 0.2],
              fill=(255, 255, 255, 255))
    return img2


# ---------------------------------------------------------------- 8 shots
def _finish(img):
    return grain(vignette(img.convert("RGB"), 0.40), 6)


def shot_1():
    """The Waking — HOOK: traveller BESAR, mata amber, planet bercincin,
    halo sigil di belakang kepala. Cahaya dari kanan (planet)."""
    img = vgrad((W, H), (12, 6, 30), (46, 16, 80), (24, 10, 44))
    img = nebula(img, [(0.75, 0.2, 0.55, MAGENTA, 1), (0.2, 0.55, 0.5, VIOLET, 1),
                       (0.6, 0.75, 0.45, (255, 150, 80), 1)])
    img = starfield(img, 260)
    img = draw_planet(img, 830, 330, 215)
    img = draw_sigil(img, 430, 640, 150, color=PINK, gold=GOLD, with_star=False)
    img = ground(img, 1740)
    img = draw_traveller(img, 430, 1745, 1150, rim=MAGENTA, pose="stand", light_dir=1)
    return _finish(img)


def shot_2():
    """The Chrome Stair — lantai grid chrome menuju gerbang cahaya, palet teal."""
    img = vgrad((W, H), (6, 18, 34), (10, 52, 72), (8, 26, 44))
    img = nebula(img, [(0.5, 0.15, 0.5, TEAL, 1), (0.15, 0.6, 0.45, (20, 90, 120), 1)])
    img = starfield(img, 200)
    horizon = 1080
    # lantai grid perspektif
    d = ImageDraw.Draw(img, "RGBA")
    for k in range(1, 9):
        y = horizon + int((H - horizon) * (k / 9) ** 1.7)
        d.line([0, y, W, y], fill=(34, 211, 238, 110), width=2)
    for k in range(-6, 7):
        x0 = W / 2 + k * 46
        d.line([(x0, horizon), (W / 2 + k * 260, H)], fill=(34, 211, 238, 90), width=2)
    # piramida chrome di tengah horizon
    d.polygon([(540, 560), (300, 1080), (780, 1080)], outline=(160, 240, 255, 255), width=5)
    d.line([(540, 560), (540, 1080)], fill=(160, 240, 255, 160), width=3)
    d.line([(420, 820), (660, 820)], fill=(160, 240, 255, 160), width=3)
    # gerbang cahaya
    glow = glow_layer((W, H), lambda g: g.rectangle(
        [470, 830, 610, 1080], fill=(190, 250, 255)), blur=34)
    img = screen(img, glow, 0.9)
    d = ImageDraw.Draw(img, "RGBA")
    d.rectangle([500, 880, 580, 1080], fill=(230, 252, 255, 255))
    img = ground(img, 1740, color=(6, 14, 24))
    img = draw_traveller(img, 540, 1745, 640, rim=CYAN, pose="stand", light_dir=1)
    return _finish(img)


def shot_3():
    """The Sigil — sigil bintang pink raksasa; tongkat meresonansi ke pusatnya."""
    img = vgrad((W, H), (16, 6, 36), (64, 14, 84), (30, 10, 50))
    img = nebula(img, [(0.5, 0.3, 0.6, MAGENTA, 1), (0.85, 0.7, 0.4, VIOLET, 1)])
    img = starfield(img, 220)
    img = draw_sigil(img, 540, 700, 430, color=PINK, gold=GOLD, with_star=True)
    img = ground(img, 1740)
    img = draw_traveller(img, 540, 1745, 620, rim=PINK, pose="raise", light_dir=-1)
    # berkas cahaya orb -> pusat sigil
    d = ImageDraw.Draw(img, "RGBA")
    ox, oy = 540 + 0.24 * 620 * -1 + 0.35 * -1 * 620, 1745 - 1.02 * 620 - 0.22 * 620
    beam = glow_layer((W, H), lambda g: g.line(
        [(ox, oy), (540, 700)], fill=(140, 240, 255), width=10), blur=12)
    img = screen(img, beam, 0.9)
    return _finish(img)


def shot_4():
    """Crystal Spires — menara kristal cyan + berkas cahaya vertikal."""
    img = vgrad((W, H), (8, 10, 38), (16, 48, 88), (10, 22, 48))
    img = nebula(img, [(0.3, 0.25, 0.5, (30, 120, 160), 1),
                       (0.8, 0.6, 0.45, TEAL, 1)])
    img = starfield(img, 210)
    spikes = [(150, 1750, 150, 900, 200), (330, 1750, 110, 620, 170),
              (520, 1750, 190, 1150, 210), (760, 1750, 130, 780, 180),
              (950, 1750, 170, 1020, 200)]
    img = draw_crystals(img, spikes, color=CYAN)
    d = ImageDraw.Draw(img, "RGBA")
    for x in (240, 620, 860):
        d.line([(x, 700), (x, 1750)], fill=(140, 240, 255, 70), width=8)
    img = ground(img, 1740, color=(6, 12, 26))
    img = draw_traveller(img, 620, 1745, 640, rim=CYAN, pose="stand", light_dir=-1)
    return _finish(img)


def shot_5():
    """The Sun Gate — matahari synthwave amber raksasa; traveller mengangkat tongkat."""
    img = vgrad((W, H), (20, 8, 40), (70, 22, 70), (40, 14, 52))
    img = nebula(img, [(0.5, 0.2, 0.55, (200, 60, 120), 1),
                       (0.15, 0.65, 0.45, MAGENTA, 1)])
    img = starfield(img, 150, bright=0.7)
    img = draw_sun(img, 540, 1150, 400)
    img = ground(img, 1740)
    img = draw_traveller(img, 540, 1745, 780, rim=AMBER, pose="raise", light_dir=1)
    return _finish(img)


def shot_6():
    """The Star Map — rasi bintang spiral raksasa; traveller menyentuh satu bintang."""
    img = vgrad((W, H), (10, 6, 32), (40, 18, 86), (22, 10, 46))
    img = nebula(img, [(0.7, 0.3, 0.5, VIOLET, 1), (0.25, 0.65, 0.45, (90, 40, 140), 1)])
    img = starfield(img, 280)
    img = draw_constellation(img, 540, 750, 430, n=16, color=ICE)
    img = draw_sigil(img, 540, 1560, 120, color=GOLD, gold=PINK, with_star=False)
    img = ground(img, 1740)
    img = draw_traveller(img, 540, 1745, 640, rim=ICE, pose="reach", light_dir=1)
    return _finish(img)


def shot_7():
    """The Casting — tongkat meledak cahaya: sinar radial + cincin sigil mengembang."""
    img = vgrad((W, H), (14, 5, 32), (58, 14, 88), (28, 10, 48))
    img = nebula(img, [(0.5, 0.25, 0.6, MAGENTA, 1), (0.2, 0.7, 0.45, (255, 120, 80), 1)])
    img = starfield(img, 200)
    img = ground(img, 1740)
    img = draw_traveller(img, 470, 1745, 1020, rim=GOLD, pose="raise", light_dir=1)
    # sinar radial dari orb
    ox = 470 + 0.24 * 1020 + 0.35 * 1020
    oy = 1745 - 1.02 * 1020 - 0.22 * 1020
    rays = glow_layer((W, H), lambda g: [
        g.line([(ox, oy), (ox + math.cos(a) * 700, oy + math.sin(a) * 700)],
               fill=(255, 220, 150), width=9) for a in
        [i * math.pi / 9 for i in range(18)]], blur=10)
    img = screen(img, rays, 0.85)
    d = ImageDraw.Draw(img, "RGBA")
    for rr in (150, 260, 380):
        d.ellipse([ox - rr, oy - rr, ox + rr, oy + rr], outline=(255, 93, 162, 220),
                  width=5)
    # percikan
    for _ in range(90):
        a = rng.uniform(0, math.pi * 2)
        rr = rng.uniform(60, 620)
        x = ox + math.cos(a) * rr
        y = oy + math.sin(a) * rr * 0.8
        if 0 <= x < W and 0 <= y < H:
            r = rng.uniform(2, 5)
            d.ellipse([x - r, y - r, x + r, y + r], fill=(255, 220, 150, 255))
    return _finish(img)


def shot_8():
    """The Dawn — bookend shot 1: traveller BESAR memegang bintang, fajar emas."""
    img = vgrad((W, H), (64, 22, 72), (190, 80, 110), (90, 40, 90))
    img = nebula(img, [(0.3, 0.25, 0.5, (255, 150, 110), 1),
                       (0.75, 0.55, 0.45, (255, 93, 162), 1)])
    img = starfield(img, 160, bright=0.8)
    img = draw_planet(img, 850, 300, 150, tint=(255, 230, 200))
    img = ground(img, 1740, color=(30, 12, 32))
    img = draw_traveller(img, 430, 1745, 1150, rim=GOLD, pose="hold", light_dir=1)
    img = draw_star4(img, 505, 935, 55, color=GOLD)
    return _finish(img)


SHOTS = [shot_1, shot_2, shot_3, shot_4, shot_5, shot_6, shot_7, shot_8]


# ---------------------------------------------------------------- assembly
def render_shots(out_dir):
    """Render 8 shot 1080x1920 -> shot-0.png .. shot-7.png (deterministik)."""
    os.makedirs(out_dir, exist_ok=True)
    paths = []
    for i, fn in enumerate(SHOTS):
        img = fn()
        p = os.path.join(out_dir, "shot-%d.png" % i)
        img.save(p, "PNG")
        paths.append(p)
        print("shot %d ok: %s" % (i, p), flush=True)
    return paths


def _run(cmd, cwd=None):
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError("command failed: %s\n%s" % (" ".join(cmd), r.stderr[-2000:]))
    return r


def build_video(shot_paths, out_dir):
    """8 shot -> segmen zoom lambat 7,5 dtk -> concat -> mux audio synth."""
    segs = []
    for i, sp in enumerate(shot_paths):
        seg = os.path.join(out_dir, "seg-%d.mp4" % i)
        _run(["ffmpeg", "-v", "error", "-y", "-loop", "1", "-i", sp,
              "-vf", "zoompan=z='min(zoom+0.00045,1.09)':d=187:s=1080x1920:fps=25",
              "-t", "7.5", "-c:v", "libx264", "-pix_fmt", "yuv420p",
              "-metadata", "creation_time=", seg])
        segs.append(seg)
        print("segment %d ok" % i, flush=True)
    concat_list = os.path.join(out_dir, "concat.txt")
    with open(concat_list, "w") as f:
        for s in segs:
            f.write("file '%s'\n" % s)
    silent = os.path.join(out_dir, "video_nosound.mp4")
    _run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0",
          "-i", concat_list, "-c", "copy", "-metadata", "creation_time=", silent])
    wav = os.path.join(out_dir, "pad.wav")
    synth_pad(wav)
    video = os.path.join(out_dir, "video.mp4")
    _run(["ffmpeg", "-v", "error", "-y", "-i", silent, "-i", wav,
          "-c:v", "copy", "-c:a", "aac", "-b:a", "128k", "-shortest",
          "-metadata", "creation_time=", video])
    return video


def synth_pad(path, seconds=60.0, sr=44100):
    """Synth pad orisinal: progresi 4 chord Am9-Fmaj7-Cmaj7-Gadd9 + arpeggio."""
    freq = lambda n: 440.0 * 2.0 ** ((n - 69) / 12.0)  # MIDI -> Hz
    chords = [[57, 60, 64, 67, 71], [53, 57, 60, 64], [60, 64, 67, 71], [55, 59, 62, 69]]
    n = int(seconds * sr)
    t = np.arange(n, dtype=np.float64) / sr
    sig = np.zeros(n, dtype=np.float64)
    chord_len = seconds / 4
    for ci, chord in enumerate(chords):
        start = int(ci * chord_len * sr)
        end = int(min((ci + 1) * chord_len, seconds) * sr)
        seg = np.zeros(end - start, dtype=np.float64)
        tt = np.arange(end - start, dtype=np.float64) / sr
        for m in chord:
            f = freq(m)
            seg += 0.20 * np.sin(2 * np.pi * f * tt)
            seg += 0.07 * np.sin(2 * np.pi * f * 2 * tt)
            seg += 0.03 * np.sin(2 * np.pi * f * 3.01 * tt)
        env = np.ones(end - start)
        fade = int(2.0 * sr)
        env[:fade] = np.linspace(0, 1, fade)
        env[-fade:] = np.linspace(1, 0, fade)
        sig[start:end] += seg * env
    # arpeggio pentatonik A minor, tiap 0,75 dtk, gema 0,375 dtk
    penta = [69, 72, 74, 76, 79, 81]
    note_t = 0.0
    k = 0
    while note_t < seconds - 1.0:
        f = freq(penta[k % len(penta)])
        s0 = int(note_t * sr)
        dur = int(1.4 * sr)
        tt = np.arange(dur, dtype=np.float64) / sr
        note = 0.10 * np.sin(2 * np.pi * f * tt) * np.exp(-tt * 2.2)
        e0 = min(s0 + dur, n)
        sig[s0:e0] += note[:e0 - s0]
        echo0 = int((note_t + 0.375) * sr)
        ee = min(echo0 + dur, n)
        if echo0 < n:
            sig[echo0:ee] += 0.3 * note[:ee - echo0]
        note_t += 0.75
        k += 1
    sig += 0.05 * np.sin(2 * np.pi * freq(33) * t)  # drone A1
    peak = np.max(np.abs(sig))
    sig = sig / peak * 0.5
    pcm = (sig * 32767).astype(np.int16)
    stereo = np.column_stack([pcm, pcm])
    with wave.open(path, "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(stereo.tobytes())
    print("audio ok: %s" % path, flush=True)


def extract_keyframes(video_path, out_dir):
    """Sheet keyframes.jpg dengan perintah kit yang PERSIS (RULES.txt).

    D dari ffprobe; T=(i+0.5)*D/8; tiap still scale 248:441 + pad hitam;
    tile 4x2 padding 4 -> JPEG 1004x886, -q:v 3.
    """
    r = _run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
              "-of", "csv=p=0", video_path])
    dur = float(r.stdout.strip())
    for i in range(8):
        t = (i + 0.5) * dur / 8
        _run(["ffmpeg", "-v", "error", "-y", "-ss", "%.3f" % t, "-i", video_path,
              "-frames:v", "1", "-vf",
              "scale=248:441:force_original_aspect_ratio=decrease,"
              "pad=248:441:(ow-iw)/2:(oh-ih)/2:black",
              os.path.join(out_dir, "still-%d.png" % i)])
    sheet = os.path.join(out_dir, "keyframes.jpg")
    _run(["ffmpeg", "-v", "error", "-y", "-i", os.path.join(out_dir, "still-%d.png"),
          "-vf", "tile=4x2:padding=4:color=black", "-frames:v", "1", "-q:v", "3", sheet])
    return sheet, dur


def main():
    out_dir = os.path.dirname(os.path.abspath(__file__))
    repo_dir = os.path.dirname(out_dir)
    work = os.path.join(repo_dir, "work")
    os.makedirs(work, exist_ok=True)
    shots = render_shots(work)
    video = build_video(shots, work)
    sheet, dur = extract_keyframes(video, repo_dir)
    import hashlib
    import shutil
    shutil.copy(video, os.path.join(repo_dir, "video.mp4"))
    print("video: %s (%.2f s)" % (os.path.join(repo_dir, "video.mp4"), dur))
    print("sheet: %s sha256=%s bytes=%d" % (
        sheet, hashlib.sha256(open(sheet, "rb").read()).hexdigest(),
        os.path.getsize(sheet)))
    print("video sha256=%s bytes=%d" % (
        hashlib.sha256(open(os.path.join(repo_dir, "video.mp4"), "rb").read()).hexdigest(),
        os.path.getsize(os.path.join(repo_dir, "video.mp4"))))


if __name__ == "__main__":
    main()
