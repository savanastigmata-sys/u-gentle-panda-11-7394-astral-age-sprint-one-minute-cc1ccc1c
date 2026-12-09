#!/usr/bin/env python3
"""Astral Age Sprint v2 (iterasi R-14) — sandbox entrypoint, stdlib only.

Menyalin sheet milik entry ini, keyframes.jpg, ke /output/entry.png lalu
mencetak path-nya — persis seperti contoh di RULES.txt kit. Sheet itu dibuat
dari video.mp4 milik entry ini dengan perintah ffmpeg kit yang persis
(8 stills 248x441, tile 4x2, JPEG 1004x886).
"""

import os
import shutil


MAX_BYTES = 1048576  # gate kit: entry.png paling besar 1 MiB


def main():
    here = os.path.dirname(os.path.abspath(__file__))
    src = os.path.join(here, "keyframes.jpg")
    if not os.path.isfile(src):
        raise SystemExit("keyframes.jpg missing next to main.py")
    size = os.path.getsize(src)
    if size > MAX_BYTES:
        raise SystemExit("keyframes.jpg %d bytes exceeds the 1 MiB gate" % size)
    out = os.path.join(os.environ.get("MAKEFUN_OUTPUT_DIR", "/output"), "entry.png")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    shutil.copyfile(src, out)
    print(out)
    print("entry.png: %d bytes (gate <= %d)" % (size, MAX_BYTES))


if __name__ == "__main__":
    main()
