# Tiny Robot Coffee Buddy — a cute little robot holding a cup of coffee.
# Pure Python 3.13 standard library (no PIL): a tiny software rasterizer
# renders the picture at 2x supersampling, downsamples it, and encodes a
# PNG by hand (zlib + struct). Deterministic: no clock, no randomness.
# Output: /output/entry.png, 1024x1024, chmod 0644.

import math
import os
import struct
import zlib

SS = 2            # supersampling factor
W = 1024          # output size (square)
SW = W * SS       # supersampled size
fb = bytearray(SW * SW * 3)


def _row(y, x0, x1, c):
    """Fill supersampled row y, columns x0..x1 inclusive, with RGB color c."""
    if y < 0 or y >= SW:
        return
    if x0 < 0:
        x0 = 0
    if x1 > SW - 1:
        x1 = SW - 1
    if x0 > x1:
        return
    n = x1 - x0 + 1
    base = (y * SW + x0) * 3
    fb[base:base + n * 3] = bytes(c) * n


def rect(x0, y0, x1, y1, c):
    x0 = int(x0 * SS)
    y0 = int(y0 * SS)
    x1 = int(x1 * SS)
    y1 = int(y1 * SS)
    for y in range(max(0, y0), min(SW - 1, y1) + 1):
        _row(y, x0, x1, c)


def disc(cx, cy, r, c):
    cx = int(cx * SS)
    cy = int(cy * SS)
    r = int(r * SS)
    r2 = r * r
    for y in range(max(0, cy - r), min(SW - 1, cy + r) + 1):
        dy = y - cy
        dx = math.isqrt(r2 - dy * dy)
        _row(y, cx - dx, cx + dx, c)


def ell(cx, cy, rx, ry, c):
    cx = int(cx * SS)
    cy = int(cy * SS)
    rx = int(rx * SS)
    ry = int(ry * SS)
    for y in range(max(0, cy - ry), min(SW - 1, cy + ry) + 1):
        dy = y - cy
        t = 1.0 - (dy * dy) / float(ry * ry)
        if t <= 0:
            continue
        dx = int(rx * math.sqrt(t))
        _row(y, cx - dx, cx + dx, c)


def rrect(x0, y0, x1, y1, r, c):
    rect(x0 + r, y0, x1 - r, y1, c)
    rect(x0, y0 + r, x1, y1 - r, c)
    disc(x0 + r, y0 + r, r, c)
    disc(x1 - r, y0 + r, r, c)
    disc(x0 + r, y1 - r, r, c)
    disc(x1 - r, y1 - r, r, c)


def poly(pts, c):
    pts = [(x * SS, y * SS) for x, y in pts]
    ys = [p[1] for p in pts]
    y0 = int(math.ceil(min(ys)))
    y1 = int(math.floor(max(ys)))
    n = len(pts)
    for y in range(max(0, y0), min(SW - 1, y1) + 1):
        xs = []
        for i in range(n):
            x1, y1p = pts[i]
            x2, y2p = pts[(i + 1) % n]
            if (y1p <= y < y2p) or (y2p <= y < y1p):
                xs.append(x1 + (y - y1p) * (x2 - x1) / (y2p - y1p))
        xs.sort()
        for i in range(0, len(xs) - 1, 2):
            _row(y, int(math.ceil(xs[i])), int(math.floor(xs[i + 1])), c)


def line(x0, y0, x1, y1, w, c):
    """Thick line as a capsule of width w."""
    dx = x1 - x0
    dy = y1 - y0
    L = math.hypot(dx, dy)
    if L < 0.001:
        disc(x0, y0, w / 2.0, c)
        return
    nx = -dy / L * w / 2.0
    ny = dx / L * w / 2.0
    poly([(x0 + nx, y0 + ny), (x1 + nx, y1 + ny),
          (x1 - nx, y1 - ny), (x0 - nx, y0 - ny)], c)
    disc(x0, y0, w / 2.0, c)
    disc(x1, y1, w / 2.0, c)


def arc(cx, cy, r, a0, a1, w, c):
    """Arc from angle a0 to a1 (degrees, y-down screen coords)."""
    n = max(2, int(abs(a1 - a0) / 4.0) + 1)
    px = py = None
    for i in range(n + 1):
        a = math.radians(a0 + (a1 - a0) * i / n)
        x = cx + r * math.cos(a)
        y = cy + r * math.sin(a)
        if px is not None:
            line(px, py, x, y, w, c)
        px, py = x, y


def heart(x, y, s, c):
    """Heart centered at (x, y), overall width about s."""
    r = s * 0.27
    disc(x - s * 0.26, y - s * 0.08, r, c)
    disc(x + s * 0.26, y - s * 0.08, r, c)
    poly([(x - s * 0.52, y + s * 0.02), (x + s * 0.52, y + s * 0.02),
          (x, y + s * 0.55)], c)


def vgrad(c0, c1):
    """Vertical gradient, c0 at top, c1 at bottom."""
    for y in range(SW):
        t = y / float(SW - 1)
        col = (int(c0[0] + (c1[0] - c0[0]) * t),
               int(c0[1] + (c1[1] - c0[1]) * t),
               int(c0[2] + (c1[2] - c0[2]) * t))
        _row(y, 0, SW - 1, col)


def downsample():
    """Average each 2x2 supersampled block into one output pixel."""
    out = bytearray(W * W * 3)
    f = fb
    s3 = SW * 3
    for y in range(W):
        sy = y * 2
        base0 = sy * s3
        base1 = (sy + 1) * s3
        obase = y * W * 3
        for x in range(W):
            sx = x * 6
            i0 = base0 + sx
            i1 = base1 + sx
            o = obase + x * 3
            out[o] = (f[i0] + f[i0 + 3] + f[i1] + f[i1 + 3] + 2) // 4
            out[o + 1] = (f[i0 + 1] + f[i0 + 4] + f[i1 + 1] + f[i1 + 4] + 2) // 4
            out[o + 2] = (f[i0 + 2] + f[i0 + 5] + f[i1 + 2] + f[i1 + 5] + 2) // 4
    return out


def write_png(path, rgb):
    def chunk(tag, data):
        body = tag + data
        return (struct.pack(">I", len(data)) + body +
                struct.pack(">I", zlib.crc32(body) & 0xFFFFFFFF))

    raw = b"".join(b"\x00" + rgb[y * W * 3:(y + 1) * W * 3]
                   for y in range(W))
    ihdr = struct.pack(">IIBBBBB", W, W, 8, 2, 0, 0, 0)
    data = (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) +
            chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))
    with open(path, "wb") as fh:
        fh.write(data)
    os.chmod(path, 0o644)
    return len(data)


# --- palette (warm and cozy) -------------------------------------------
CREAM = (255, 246, 230)      # robot body / head
CREAM_DK = (243, 217, 168)   # belly panel
OUTLINE = (122, 74, 43)      # warm dark brown outlines
TERRA = (224, 120, 86)       # terracotta accents
TERRA_DK = (201, 111, 74)    # cup body
FOOT = (168, 85, 56)         # feet
DARK = (58, 42, 30)          # eyes / smile
COFFEE = (90, 58, 40)        # coffee surface / beans
BEAN_LT = (200, 155, 106)    # bean center line
BLUSH = (242, 160, 136)      # cheek blush
BG_TOP = (251, 235, 206)
BG_BOT = (240, 190, 133)
GLOW = (253, 246, 228)       # spotlight behind the robot
RUG_OUT = (217, 123, 79)
RUG_MID = (232, 168, 124)
RUG_IN = (251, 238, 211)
SHADOW = (232, 168, 124)
STEAM = (232, 168, 124)
SLEEVE = (251, 238, 211)
WHITE = (255, 255, 255)


def bean(x, y, s):
    """A coffee bean: dark ellipse with a light curved center line."""
    ell(x, y, s, s * 0.68, COFFEE)
    arc(x - s * 0.25, y, s * 0.42, -70, 70, max(3, s * 0.12), BEAN_LT)


def draw():
    # --- background: warm vertical gradient + soft spotlight -----------
    vgrad(BG_TOP, BG_BOT)
    disc(512, 540, 430, GLOW)

    # --- round rug ------------------------------------------------------
    ell(512, 890, 400, 115, RUG_OUT)
    ell(512, 890, 330, 92, RUG_MID)
    ell(512, 890, 250, 68, RUG_IN)
    ell(512, 852, 220, 26, SHADOW)   # soft shadow under the robot

    # --- floating hearts + coffee beans ---------------------------------
    heart(185, 300, 34, TERRA)
    heart(845, 320, 30, TERRA)
    heart(862, 640, 24, TERRA)
    bean(140, 900, 32)
    bean(890, 905, 30)
    bean(850, 150, 26)

    # --- robot silhouette: one rounded capsule, outlined ----------------
    rrect(332, 292, 692, 828, 80, OUTLINE)
    rrect(340, 300, 684, 820, 72, CREAM)

    # --- ears: little terracotta knobs on the head sides ---------------
    disc(332, 440, 24, OUTLINE)
    disc(692, 440, 24, OUTLINE)
    disc(332, 440, 17, TERRA)
    disc(692, 440, 17, TERRA)

    # --- antenna with a heart tip ---------------------------------------
    line(512, 298, 512, 234, 10, OUTLINE)
    heart(512, 214, 44, OUTLINE)
    heart(512, 214, 36, TERRA)

    # --- face: big eyes, smile, blush -----------------------------------
    ell(452, 445, 33, 39, DARK)
    ell(572, 445, 33, 39, DARK)
    disc(442, 428, 13, WHITE)
    disc(562, 428, 13, WHITE)
    disc(463, 453, 5, WHITE)
    disc(583, 453, 5, WHITE)
    arc(512, 495, 58, 20, 160, 10, DARK)
    ell(402, 505, 27, 16, BLUSH)
    ell(622, 505, 27, 16, BLUSH)

    # --- arms reaching in to hold the cup --------------------------------
    line(348, 650, 462, 715, 42, OUTLINE)
    line(676, 650, 562, 715, 42, OUTLINE)
    line(348, 650, 462, 715, 30, CREAM)
    line(676, 650, 562, 715, 30, CREAM)

    # --- the coffee cup --------------------------------------------------
    disc(600, 715, 32, OUTLINE)          # handle (outer ring)
    disc(600, 715, 28, TERRA_DK)
    disc(600, 715, 14, CREAM)            # handle hole shows the body
    rrect(432, 652, 592, 783, 24, OUTLINE)
    rrect(440, 660, 584, 775, 20, TERRA_DK)
    rrect(440, 705, 584, 745, 12, SLEEVE)
    ell(512, 672, 62, 14, COFFEE)         # coffee surface
    heart(512, 670, 18, SLEEVE)          # latte-art heart

    # --- little hands gripping the cup -----------------------------------
    disc(448, 715, 24, OUTLINE)
    disc(576, 715, 24, OUTLINE)
    disc(448, 715, 18, CREAM)
    disc(576, 715, 18, CREAM)

    # --- steam: a wavy line and two rising hearts ------------------------
    line(492, 655, 484, 635, 7, STEAM)
    line(484, 635, 492, 615, 7, STEAM)
    line(492, 615, 486, 598, 7, STEAM)
    heart(478, 612, 24, TERRA)
    heart(548, 588, 18, TERRA)

    # --- feet -------------------------------------------------------------
    rrect(414, 800, 502, 856, 18, OUTLINE)
    rrect(522, 800, 610, 856, 18, OUTLINE)
    rrect(422, 808, 494, 848, 14, FOOT)
    rrect(530, 808, 602, 848, 14, FOOT)


def main():
    draw()
    rgb = downsample()
    os.makedirs("/output", exist_ok=True)
    size = write_png("/output/entry.png", rgb)
    print("wrote /output/entry.png (%d bytes)" % size)


if __name__ == "__main__":
    main()
