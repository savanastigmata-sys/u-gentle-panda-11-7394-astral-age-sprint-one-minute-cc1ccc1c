"""Astral Age Sprint: One Minute of Star Magic — entrypoint.

Runs in make.fun's sandbox (standard library only, no network). The video
and its 8-still sheet were made before entry by src/gen_video.py on the
builder's own machine. This program hands the sheet in: it copies
keyframes.jpg to /output/entry.png and prints that path.
"""

import os
import shutil
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
MAX_BYTES = 1_048_576


def _jpeg_dimensions(path):
    """Parse JPEG SOF markers for (width, height); None if unparseable."""
    with open(path, "rb") as fh:
        data = fh.read()
    if data[:2] != b"\xff\xd8":
        return None
    i = 2
    while i + 9 < len(data):
        if data[i] != 0xFF:
            i += 1
            continue
        marker = data[i + 1]
        if marker in (0xD8, 0xD9) or 0xD0 <= marker <= 0xD7:
            i += 2
            continue
        size = struct.unpack(">H", data[i + 2:i + 4])[0]
        if marker in (0xC0, 0xC1, 0xC2):
            height, width = struct.unpack(">HH", data[i + 5:i + 9])
            return width, height
        i += 2 + size
    return None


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
    dims = _jpeg_dimensions(src)
    if dims is None:
        print("keyframes.jpg dimensions unreadable", file=sys.stderr)
        raise SystemExit(1)
    if dims[0] > 1024 or dims[1] > 1024:
        print("keyframes.jpg over the 1024x1024 gate: %dx%d" % dims,
              file=sys.stderr)
        raise SystemExit(1)
    out = os.path.join(out_dir, "entry.png")
    shutil.copyfile(src, out)
    # Post-copy integrity check: the handed-in file must be the same JPEG.
    with open(out, "rb") as fh:
        out_magic = fh.read(3)
    out_size = os.path.getsize(out)
    if out_magic != b"\xff\xd8\xff" or out_size != size:
        print("entry.png failed integrity check after copy", file=sys.stderr)
        raise SystemExit(1)
    print("%s (%d bytes)" % (out, out_size))


if __name__ == "__main__":
    main()
