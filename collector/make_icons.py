"""docs/icon-180.png と icon-512.png を標準ライブラリだけで生成する（一度だけ実行すればよい）。"""
import math
import struct
import zlib
from pathlib import Path

DOCS = Path(__file__).resolve().parent.parent / "docs"
PINK, WHITE = (232, 80, 139), (255, 255, 255)


def star(cx, cy, ro, ri):
    pts = []
    for i in range(10):
        a = -math.pi / 2 + i * math.pi / 5
        r = ro if i % 2 == 0 else ri
        pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    return pts


def inside(x, y, poly):
    c = False
    j = len(poly) - 1
    for i in range(len(poly)):
        xi, yi = poly[i]
        xj, yj = poly[j]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi) + xi:
            c = not c
        j = i
    return c


def make(size):
    s = size / 512
    poly = star(256 * s, 270 * s, 170 * s, 72 * s)
    rows = []
    for y in range(size):
        row = bytearray([0])
        for x in range(size):
            row += bytes(WHITE if inside(x + .5, y + .5, poly) else PINK)
        rows.append(bytes(row))
    raw = zlib.compress(b"".join(rows), 9)

    def chunk(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)

    png = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 2, 0, 0, 0))
    png += chunk(b"IDAT", raw) + chunk(b"IEND", b"")
    (DOCS / f"icon-{size}.png").write_bytes(png)


for n in (180, 512):
    make(n)
print("ok")
