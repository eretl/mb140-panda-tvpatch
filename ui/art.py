"""Detailed flat-vector panda + matching icons, drawn supersampled with PIL."""
import math
from PIL import Image, ImageDraw, ImageFilter, ImageChops

SS = 4
BLACK = (22, 24, 29, 255)
WHITE = (252, 253, 255, 255)


class Canvas:
    def __init__(self, size):
        self.size = size
        self.S = size * SS
        self.k = self.S / 100.0
        self.im = Image.new('RGBA', (self.S, self.S), (0, 0, 0, 0))

    def P(self, *v):
        return [c * self.k for c in v]

    def mask_ellipse(self, cx, cy, rx, ry, angle=0):
        m = Image.new('L', (self.S, self.S), 0)
        if angle == 0:
            ImageDraw.Draw(m).ellipse(self.P(cx - rx, cy - ry, cx + rx, cy + ry), fill=255)
            return m
        w, h = int(2 * rx * self.k), int(2 * ry * self.k)
        e = Image.new('L', (w, h), 0)
        ImageDraw.Draw(e).ellipse([0, 0, w - 1, h - 1], fill=255)
        e = e.rotate(angle, expand=True, resample=Image.BICUBIC)
        m.paste(e, (int(cx * self.k - e.width / 2), int(cy * self.k - e.height / 2)), e)
        return m

    def mask_poly(self, pts):
        m = Image.new('L', (self.S, self.S), 0)
        ImageDraw.Draw(m).polygon([(x * self.k, y * self.k) for x, y in pts], fill=255)
        return m

    def fill(self, mask, color, clip=None):
        if clip is not None:
            mask = ImageChops.multiply(mask, clip)
        layer = Image.new('RGBA', (self.S, self.S), color[:3] + (255,))
        a = mask if len(color) == 3 or color[3] == 255 else mask.point(lambda v: v * color[3] // 255)
        layer.putalpha(a)
        self.im.alpha_composite(layer)

    def radial(self, mask, c_in, c_out, cx, cy, r, clip=None):
        g = Image.radial_gradient('L').resize((int(2 * r * self.k),) * 2)   # 0 centre -> 255 edge
        full = Image.new('L', (self.S, self.S), 255)
        full.paste(g, (int((cx - r) * self.k), int((cy - r) * self.k)))
        col = Image.composite(Image.new('RGBA', (self.S, self.S), c_out[:3] + (255,)),
                              Image.new('RGBA', (self.S, self.S), c_in[:3] + (255,)), full)
        if clip is not None:
            mask = ImageChops.multiply(mask, clip)
        col.putalpha(mask)
        self.im.alpha_composite(col)

    def soft(self, mask, color, blur, clip=None):
        m = mask.filter(ImageFilter.GaussianBlur(blur * self.k))
        self.fill(m, color, clip)

    def line(self, pts, color, width):
        ImageDraw.Draw(self.im).line([(x * self.k, y * self.k) for x, y in pts], fill=color,
                                     width=max(1, int(width * self.k)), joint='curve')

    def arc(self, box, a0, a1, color, width):
        ImageDraw.Draw(self.im).arc(self.P(*box), a0, a1, fill=color, width=max(1, int(width * self.k)))

    def done(self):
        return self.im.resize((self.size, self.size), Image.LANCZOS)


def badge(c, accent, dim):
    m = c.mask_ellipse(50, 50, 48, 48)
    if dim:
        c.radial(m, (78, 90, 106), (34, 41, 52), 38, 30, 80)
    else:
        lo = tuple(max(0, int(v * 0.55)) for v in accent)
        hi = tuple(min(255, int(v * 1.18 + 18)) for v in accent)
        c.radial(m, hi, lo, 36, 28, 82)
    ring = ImageChops.subtract(m, c.mask_ellipse(50, 50, 46.6, 46.6))
    c.fill(ring, (255, 255, 255, 60))
    # faint bamboo leaves decoration in the badge
    for (x, y, ang, s) in ((18, 70, -30, 1.0), (24, 80, 10, 0.8), (84, 30, 160, 0.9)):
        leaf(c, x, y, ang, 18 * s, 5 * s, (255, 255, 255, 34), clip=m)
    return m


def leaf(c, x, y, ang, L, W, color, clip=None, vein=None):
    a = math.radians(ang)
    dx, dy = math.cos(a), math.sin(a)
    nx, ny = -dy, dx
    pts = []
    for i in range(21):
        t = i / 20
        w = W * math.sin(math.pi * t) ** 0.8
        pts.append((x + dx * L * t + nx * w, y + dy * L * t + ny * w))
    for i in range(20, -1, -1):
        t = i / 20
        w = W * math.sin(math.pi * t) ** 0.8
        pts.append((x + dx * L * t - nx * w * 0.8, y + dy * L * t - ny * w * 0.8))
    c.fill(c.mask_poly(pts), color, clip)
    if vein:
        c.line([(x + dx * L * 0.1, y + dy * L * 0.1), (x + dx * L * 0.85, y + dy * L * 0.85)], vein, 0.6)


def bamboo(c, clip):
    # slanted stalk bottom-right
    x0, y0, x1, y1, w = 66, 104, 92, 34, 4.6
    a = math.atan2(y1 - y0, x1 - x0)
    nx, ny = -math.sin(a) * w, math.cos(a) * w
    stalk = c.mask_poly([(x0 + nx, y0 + ny), (x1 + nx, y1 + ny), (x1 - nx, y1 - ny), (x0 - nx, y0 - ny)])
    c.soft(stalk, (0, 0, 0, 90), 2.0, clip)
    c.fill(stalk, (150, 204, 84), clip)
    hl = c.mask_poly([(x0 + nx * 0.6, y0 + ny * 0.6), (x1 + nx * 0.6, y1 + ny * 0.6), (x1 + nx * 0.1, y1 + ny * 0.1), (x0 + nx * 0.1, y0 + ny * 0.1)])
    c.fill(hl, (205, 236, 150), clip)
    for t in (0.22, 0.52, 0.82):
        px, py = x0 + (x1 - x0) * t, y0 + (y1 - y0) * t
        c.line([(px + nx * 1.15, py + ny * 1.15), (px - nx * 1.15, py - ny * 1.15)], (86, 140, 52, 255), 1.4)
    # leaves from the top node
    px, py = x0 + (x1 - x0) * 0.82, y0 + (y1 - y0) * 0.82
    leaf(c, px, py, -150, 20, 4.2, (104, 176, 74, 255), clip, vein=(70, 130, 50, 255))
    leaf(c, px, py, -105, 16, 3.6, (126, 196, 84, 255), clip, vein=(80, 140, 56, 255))
    leaf(c, px, py, -40, 13, 3.2, (96, 166, 66, 255), clip, vein=(66, 120, 46, 255))


def panda_head(c, with_paw=True, clip=None):
    # drop shadow
    c.soft(c.mask_ellipse(50, 60, 34, 30), (0, 0, 0, 110), 3.5, clip)
    # ears
    for sx in (-1, 1):
        ex = 50 + sx * 25
        c.fill(c.mask_ellipse(ex, 27, 12.5, 12.5), BLACK, clip)
        c.fill(c.mask_ellipse(ex - sx * 1.2, 28.2, 6.6, 6.6), (58, 62, 72, 255), clip)
        c.fill(c.mask_ellipse(ex - sx * 4, 22, 3, 2), (255, 255, 255, 40), clip)
    # head with soft shading and cheek fluff
    head = c.mask_ellipse(50, 55, 33.5, 30)
    fluff = []
    for sx in (-1, 1):
        for i, (yy, d) in enumerate(((58, 3.2), (64, 3.6), (70, 3.0))):
            bx = 50 + sx * (33.5 * math.sqrt(max(0, 1 - ((yy - 55) / 30) ** 2)) - 1.5)
            fluff += [c.mask_poly([(bx, yy - 2.6), (bx + sx * d, yy + 0.8), (bx, yy + 2.6)])]
    for f in fluff:
        head = ImageChops.lighter(head, f)
    c.radial(head, (255, 255, 255), (196, 204, 216), 46, 46, 40, clip)
    # forehead tuft
    c.fill(c.mask_poly([(47, 25.6), (50, 22.6), (51.5, 26)]), (236, 240, 246, 255), clip)
    # eye patches (tilted teardrops)
    for sx in (-1, 1):
        p = c.mask_ellipse(50 + sx * 14.5, 54, 10.5, 7.6, angle=-sx * 38)
        p2 = c.mask_ellipse(50 + sx * 16.5, 58.5, 6, 5.2)
        c.fill(ImageChops.lighter(p, p2), BLACK, clip)
        c.fill(c.mask_ellipse(50 + sx * 11.5, 50, 3, 1.6, angle=-sx * 38), (255, 255, 255, 30), clip)
    # eyes
    for sx in (-1, 1):
        ex, ey = 50 + sx * 14, 53
        c.fill(c.mask_ellipse(ex, ey, 5.2, 5.4), WHITE, clip)
        c.fill(c.mask_ellipse(ex - sx * 0.8, ey + 0.6, 3.9, 4.1), (74, 50, 36, 255), clip)
        c.fill(c.mask_ellipse(ex - sx * 0.8, ey + 0.8, 2.4, 2.6), (8, 8, 10, 255), clip)
        c.fill(c.mask_ellipse(ex - sx * 0.8 - 1.3, ey - 0.9, 1.25, 1.25), WHITE, clip)
        c.fill(c.mask_ellipse(ex - sx * 0.8 + 1.1, ey + 2.0, 0.6, 0.6), (255, 255, 255, 200), clip)
    # muzzle
    mz = c.mask_ellipse(50, 69, 12.5, 8.6)
    c.soft(mz, (150, 160, 175, 70), 1.4, clip)
    c.fill(mz, (255, 255, 255, 255), clip)
    # blush
    for sx in (-1, 1):
        c.soft(c.mask_ellipse(50 + sx * 23, 67, 4.6, 2.8), (255, 128, 150, 150), 1.2, clip)
    # nose
    nose = c.mask_poly([(44.2, 63.2), (55.8, 63.2), (52.2, 68.6), (47.8, 68.6)])
    nose = ImageChops.lighter(nose, c.mask_ellipse(50, 64.2, 5.9, 2.9))
    c.fill(nose.filter(ImageFilter.GaussianBlur(0.4 * c.k)).point(lambda v: 255 if v > 110 else v * 2), BLACK, clip)
    c.fill(c.mask_ellipse(48.4, 63.6, 1.9, 0.9), (255, 255, 255, 150), clip)
    # mouth
    c.line([(50, 68.4), (50, 71.2)], BLACK, 1.1)
    c.arc((44.6, 67.2, 50.2, 74.2), 15, 165, BLACK, 1.1)
    c.arc((49.8, 67.2, 55.4, 74.2), 15, 165, BLACK, 1.1)
    c.fill(c.mask_ellipse(50, 73.6, 1.9, 1.3), (238, 110, 128, 255), clip)   # tiny tongue
    if with_paw:
        bamboo(c, clip)
        paw = c.mask_ellipse(77, 79, 9.2, 8)
        c.soft(paw, (0, 0, 0, 100), 1.6, clip)
        c.fill(paw, BLACK, clip)
        for dx in (-3.6, 0, 3.6):
            c.fill(c.mask_ellipse(77 + dx, 73.8, 2.4, 2.0), (82, 86, 98, 255), clip)
        c.fill(c.mask_ellipse(77, 81, 4.2, 3.2), (82, 86, 98, 255), clip)
        c.fill(c.mask_ellipse(74, 76, 3, 1.4), (255, 255, 255, 40), clip)


def panda(size, accent=(52, 199, 123), dim=False, bg=True):
    c = Canvas(size)
    clip = None
    if bg:
        clip = badge(c, accent, dim)
        # ears may leave the circle slightly -> no clip for head, clip only paw/bamboo
    panda_head(c, with_paw=bg, clip=None)
    if bg:
        # re-clip anything outside the badge except ears
        out = c.im
        keep = ImageChops.lighter(clip, ImageChops.lighter(c.mask_ellipse(25, 27, 13, 13), c.mask_ellipse(75, 27, 13, 13)))
        a = ImageChops.multiply(out.getchannel('A'), keep)
        out.putalpha(a)
    im = c.done()
    if dim:
        px = im.load()
        for y in range(im.height):
            for x in range(im.width):
                r, g, b, a = px[x, y]
                L = (r * 3 + g * 6 + b) // 10
                px[x, y] = (int(r * 0.35 + L * 0.45), int(g * 0.35 + L * 0.45), int(b * 0.35 + L * 0.5), a)
    return im


def store(size, accent=(52, 199, 123), dim=False):
    c = Canvas(size)
    badge(c, accent, dim)
    bag = c.mask_poly([(30, 40), (70, 40), (73, 76), (27, 76)])
    c.soft(bag, (0, 0, 0, 110), 2.5)
    c.fill(bag, WHITE)
    c.fill(c.mask_poly([(30, 40), (70, 40), (70.6, 46), (29.4, 46)]), (220, 226, 234, 255))
    c.arc((38, 26, 62, 52), 180, 360, WHITE, 3.2)
    for x in (39.5, 60.5):
        c.fill(c.mask_ellipse(x, 47, 1.8, 1.8), (60, 66, 78, 255))
    # panda-ish bamboo leaf on the bag
    leaf(c, 41, 66, -32, 20, 5, accent + (255,) if not dim else (110, 122, 138, 255), vein=(255, 255, 255, 140))
    leaf(c, 48, 62, -75, 12, 3.4, accent + (255,) if not dim else (110, 122, 138, 255))
    im = c.done()
    if dim:
        im = Image.blend(im, im.convert('LA').convert('RGBA'), 0.4)
    return im


def round_icon(size, color, glyph, glyph_color, symbol=False, scale=0.62):
    import fonts
    c = Canvas(size)
    m = c.mask_ellipse(50, 50, 47, 47)
    c.soft(m, (0, 0, 0, 90), 2)
    hi = tuple(min(255, int(v * 1.15 + 14)) for v in color)
    c.radial(m, hi, color, 40, 32, 70)
    f = (fonts.symbol if symbol else fonts.bold)(int(c.S * scale))
    d = ImageDraw.Draw(c.im)
    d.text((c.S / 2, c.S / 2 + c.S * 0.02), glyph, font=f, fill=glyph_color, anchor='mm')
    return c.done()