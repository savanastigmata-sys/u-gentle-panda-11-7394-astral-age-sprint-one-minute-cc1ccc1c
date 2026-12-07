"""Astral Age Sprint: One Minute of Star Magic — entrypoint.

The video (video.mp4) and its 8-still sheet (keyframes.jpg) were made
before entry by src/gen_video.py on the builder's own machine. This
program runs in make.fun's sandbox (standard library only, no network)
and hands the sheet in: it copies keyframes.jpg to /output/entry.png
and prints that path.
"""

import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
MAX_BYTES = 1_048_576


def main():
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    os.makedirs(out_dir, exist_ok=True)
    src = os.path.join(HERE, "keyframes.jpg")
    if not os.path.isfile(src):
        print("missing keyframes.jpg", file=sys.stderr)
        raise SystemExit(1)
    with open(src, "rb") as fh:
        magic = fh.read(3)
    if magic != b"\xff\xd8\xff":
        print("keyframes.jpg is not a JPEG", file=sys.stderr)
        raise SystemExit(1)
    size = os.path.getsize(src)
    if size > MAX_BYTES:
        print("keyframes.jpg over the 1 MiB gate: %d bytes" % size,
              file=sys.stderr)
        raise SystemExit(1)
    out = os.path.join(out_dir, "entry.png")
    shutil.copyfile(src, out)
    print("%s (%d bytes)" % (out, os.path.getsize(out)))


if __name__ == "__main__":
    main()
