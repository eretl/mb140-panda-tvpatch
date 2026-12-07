"""Flat launcher icons (68x63) + GIF palette recolour."""
import math, colorsys
from PIL import Image, ImageDraw, ImageChops
from art import Canvas

ACCENT = (52, 199, 123)
FOCUS = ((30, 35, 44, 255), ACCENT + (255,))          # body, accent  (focused tile: dark like original)
IDLE = ((120, 129, 142, 255), (150, 160, 172, 255))   # grey like original _fi/_ufa


def _finish(c, w, h):
    im = c.done()
    top = (im.height - h) // 2
    return im.crop((0, top, w, top + h))


def gear(w, h, focus):
    body, acc = FOCUS if focus else IDLE
    c = Canvas(w)
    cx, cy = 50, 50
    teeth = 8
    pts = []
    for i in range(teeth * 4):
        a = 2 * math.pi * i / (teeth * 4) - math.pi / 2
        r = 33 if (i % 4) in (1, 2) else 26
        pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    g = ImageChops.lighter(c.mask_poly(pts), c.mask_ellipse(cx, cy, 27.5, 27.5))
    g = ImageChops.subtract(g, c.mask_ellipse(cx, cy, 11, 11))
    c.fill(g, body)
    ring = ImageChops.subtract(c.mask_ellipse(cx, cy, 17, 17), c.mask_ellipse(cx, cy, 13.4, 13.4))
    c.fill(ring, acc)
    return _finish(c, w, h)


def sources(w, h, focus):
    body, acc = FOCUS if focus else IDLE
    c = Canvas(w)
    # tray
    tray = c.mask_poly([(22, 58), (30, 58), (30, 68), (70, 68), (70, 58), (78, 58), (78, 76), (22, 76)])
    c.fill(tray, body)
    # arrow into tray
    arrow = c.mask_poly([(44, 20), (56, 20), (56, 44), (65, 44), (50, 61), (35, 44), (44, 44)])
    c.fill(arrow, acc)
    return _finish(c, w, h)


def livetv(w, h, focus):
    body, acc = FOCUS if focus else IDLE
    c = Canvas(w)
    from PIL import ImageDraw as D
    scr = Image.new('L', (c.S, c.S), 0)
    D.Draw(scr).rounded_rectangle(c.P(10, 22, 90, 72), radius=5 * c.k, fill=255)
    inner = Image.new('L', (c.S, c.S), 0)
    D.Draw(inner).rounded_rectangle(c.P(15.5, 27.5, 84.5, 66.5), radius=2 * c.k, fill=255)
    c.fill(ImageChops.subtract(scr, inner), body)
    c.fill(c.mask_poly([(44, 72), (56, 72), (58, 79), (42, 79)]), body)
    c.fill(c.mask_poly([(32, 78.5), (68, 78.5), (68, 82), (32, 82)]), body)
    c.fill(c.mask_poly([(44, 37), (44, 57), (60, 47)]), acc)
    return _finish(c, w, h)


def recolor_gif_bytes(data, accent=ACCENT):
    """Patch GIF colour tables in place (keeps frames, timing, disposal exactly)."""
    b = bytearray(data)
    ah, al, as_ = colorsys.rgb_to_hls(*[v / 255 for v in accent])

    def fix(off, n):
        for i in range(n):
            r, g, bb = b[off + 3 * i:off + 3 * i + 3]
            h, l, s = colorsys.rgb_to_hls(r / 255, g / 255, bb / 255)
            if s > 0.25 and 150 <= h * 360 <= 215:
                nr, ng, nb = colorsys.hls_to_rgb(ah, l, s)
                b[off + 3 * i:off + 3 * i + 3] = bytes(int(round(v * 255)) for v in (nr, ng, nb))
    p = 6
    flags = b[p + 4]
    p += 7
    if flags & 0x80:
        n = 2 << (flags & 7); fix(p, n); p += 3 * n
    while p < len(b):
        t = b[p]
        if t == 0x21:                      # extension
            p += 2
            while b[p]:
                p += b[p] + 1
            p += 1
        elif t == 0x2C:                    # image descriptor
            fl = b[p + 9]; p += 10
            if fl & 0x80:
                n = 2 << (fl & 7); fix(p, n); p += 3 * n
            p += 1                         # LZW min code size
            while b[p]:
                p += b[p] + 1
            p += 1
        elif t == 0x3B:
            break
        else:
            raise ValueError('bad gif block %x at %d' % (t, p))
    return bytes(b)
