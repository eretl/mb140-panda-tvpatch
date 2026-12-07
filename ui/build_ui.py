#!/usr/bin/env python3
""""Panda" theme for the Vestel MB140 dynamic_ui image bundle.

Reads   SRC/dali_img.txt + SRC/dali_img.bin   (index + concatenated PNG/GIF files, from your own firmware)
Writes  OUT/dali_img.txt + OUT/dali_img.bin   (same order/names/dimensions, new sizes)

usage: build_ui.py SRC_DYNAMIC_UI_DIR OUT_DIR [--dump DIR]   (--dump also writes every themed image as a file)
       build_ui.py --showcase OUT.png                         (renders only the original artwork of this project)
"""
import argparse, colorsys, io, os, re, sys
from PIL import Image, ImageDraw, ImageFilter
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import art, art2, fonts

ACCENT = (52, 199, 123)        # bamboo green
ACCENT_DARK = (24, 120, 72)
# luminance -> graphite palette (keeps brightness so text stays readable, adds a cool modern tint)
PAL = [(0.00, (10, 13, 18)), (0.35, (38, 46, 58)), (0.65, (120, 132, 148)), (0.88, (214, 222, 230)), (1.00, (248, 250, 252))]

KEEP = re.compile(r'(^(red|green|blue|yellow)_button|^button_(red|green|blue|yellow)|^source_(back_av|side_av|ypbpr|scart)'
                  r'|flag|^icon_keypad|\.gif$'
                  r'|_enabled\.png$|^img_.*logo|^bpi_|^icon_(dolby|dts|mb_dolby|mb_dts)\.png$'   # brand logos stay original
                  r'|^icon_record|^icon_play_disallowed)')                                       # red = record / forbidden
GIFS = ('icon_progress_animation.gif', 'wink_animation.gif')
SMOOTH = {'background_fullscreen.png': 18, 'background_transparent.png': 18, 'media_background.png': 10,
          'banner_legend.png': 6, 'extended_banner.png': 6, 'fosd_background.png': 4}


def lerp(a, b, t):
    return tuple(int(round(a[i] + (b[i] - a[i]) * t)) for i in range(3))


def _palmap(L):
    for (l0, c0), (l1, c1) in zip(PAL, PAL[1:]):
        if L <= l1:
            return lerp(c0, c1, (L - l0) / (l1 - l0) if l1 > l0 else 0)
    return PAL[-1][1]


LUT = [_palmap(i / 255) for i in range(256)]
AH = colorsys.rgb_to_hls(*[c / 255 for c in ACCENT])[0]


def recolor(im):
    """Neutral pixels -> graphite palette by luminance; cyan/red accents -> bamboo green."""
    im = im.convert('RGBA')
    px = im.load()
    for y in range(im.height):
        for x in range(im.width):
            r, g, b, a = px[x, y]
            if a == 0:
                continue
            if max(r, g, b) - min(r, g, b) < 40:
                nr, ng, nb = LUT[int(0.299 * r + 0.587 * g + 0.114 * b)]
            else:
                h, l, s = colorsys.rgb_to_hls(r / 255, g / 255, b / 255)
                hd = h * 360
                if 150 <= hd <= 215 or hd >= 330 or hd <= 20:
                    nr, ng, nb = [int(c * 255) for c in colorsys.hls_to_rgb(AH, min(0.85, max(0.2, l)), max(s, 0.55))]
                else:
                    nr, ng, nb = r, g, b
            px[x, y] = (nr, ng, nb, a)
    return im


def smooth(im, rad):
    """Blur away the glossy 'rays' of the big backgrounds, keep the alpha channel."""
    a = im.getchannel('A')
    out = im.convert('RGB').filter(ImageFilter.GaussianBlur(rad)).convert('RGBA')
    out.putalpha(a)
    return out


def welcome(W, H, text='VÍTEJTE'):
    im = Image.new('RGBA', (W, H), (0, 0, 0, 255))
    d = ImageDraw.Draw(im)
    for y in range(H):
        d.line([(0, y), (W, y)], fill=lerp((30, 37, 47), (10, 13, 18), y / H) + (255,))
    for i, (x, w, top) in enumerate(((800, 16, 40), (838, 12, 110), (870, 18, 0), (905, 10, 160))):
        d.rounded_rectangle([x, top, x + w, H + 10], radius=w // 2, fill=lerp(ACCENT_DARK, ACCENT, 0.3 + 0.2 * i) + (110,))
        for yy in range(top + 60, H, 90):
            d.line([(x - 2, yy), (x + w + 2, yy)], fill=(10, 13, 18, 140), width=3)
    im.alpha_composite(art.panda(200), (W // 2 - 100, 110))
    f = fonts.bold(54)
    d.text(((W - d.textlength(text, font=f)) / 2, 340), text, font=f, fill=(248, 250, 252, 255))
    d.rounded_rectangle([W / 2 - 40, 418, W / 2 + 40, 424], radius=3, fill=ACCENT + (255,))
    return im


def encode(im):
    buf = io.BytesIO()
    im.save(buf, 'PNG', optimize=True)
    best = buf.getvalue()
    if 4000 < im.width * im.height < 20000:          # small icons: palette PNG if clearly smaller
        b2 = io.BytesIO()
        im.quantize(256, method=Image.FASTOCTREE, dither=Image.FLOYDSTEINBERG).save(b2, 'PNG', optimize=True)
        if len(b2.getvalue()) < len(best) * 0.7:
            best = b2.getvalue()
    return best


def theme_one(name, w, h, raw, welcome_text):
    if name in GIFS:
        return art2.recolor_gif_bytes(raw)
    if raw[:4] != b'\x89PNG' or KEEP.search(name):
        return raw
    im = Image.open(io.BytesIO(raw))
    if name in ('icon_home_fa.png', 'icon_home_ufa.png'):
        out = art.panda(w, dim=name.endswith('ufa.png'))
    elif name in ('icon_store_fa.png', 'icon_store_ufa.png'):
        out = art.store(w, dim=name.endswith('ufa.png'))
    elif name.startswith('mymenu_'):
        out = Image.new('RGBA', (w, h), (0, 0, 0, 0))
        p = art.panda(min(w, h) - 4, bg=False)
        if name != 'mymenu_animated.png':
            p = Image.blend(p, p.convert('LA').convert('RGBA'), 0.5)
        out.alpha_composite(p, ((w - p.width) // 2, (h - p.height) // 2))
    elif name == 'icon_msg_question.png':
        out = art.round_icon(w, (58, 68, 84), '?', (255, 255, 255))
    elif name == 'icon_msg_warning.png':
        out = art.round_icon(w, (240, 160, 40), '!', (30, 30, 30))
    elif name == 'icon_nota.png':
        out = art.round_icon(w, (58, 68, 84), '♪', ACCENT, symbol=True, scale=0.6)
    elif name.startswith(('launcher_settings_', 'sources_', 'livetv_')) and (w, h) == (68, 63):
        fn = {'launcher_settings_': art2.gear, 'sources_': art2.sources, 'livetv_': art2.livetv}
        out = fn[next(k for k in fn if name.startswith(k))](w, h, name.endswith('_animated.png'))
    elif name.startswith('icon_mute_'):
        g = im.convert('LA').convert('RGBA')
        out = Image.blend(g, Image.new('RGBA', g.size, (255, 255, 255, 0)), 0.15)
        out.putalpha(im.convert('RGBA').getchannel('A'))
    elif name == 'welcome-screen-16-9.png':
        out = welcome(w, h, welcome_text)
    else:
        out = recolor(im)
        if name in SMOOTH:
            out = smooth(out, SMOOTH[name])
    assert out.size == (w, h), (name, out.size, (w, h))
    return encode(out)


def build(src, dst, dump=None, welcome_text='VÍTEJTE'):
    txt = open(os.path.join(src, 'dali_img.txt'), 'rb').read()
    blob = open(os.path.join(src, 'dali_img.bin'), 'rb').read()
    nl = b'\r\n' if b'\r\n' in txt else b'\n'
    lines = txt.split(nl)
    n = int(lines[0])
    off, out = 0, bytearray()
    for i in range(1, n + 1):
        p = lines[i].split(b' ')
        name, w, h, sz = p[1].decode(), int(p[3]), int(p[4]), int(p[5])
        raw = blob[off:off + sz]
        off += sz
        new = theme_one(name, w, h, raw, welcome_text)
        if dump:
            os.makedirs(dump, exist_ok=True)
            open(os.path.join(dump, name), 'wb').write(new)
        p[5] = str(len(new)).encode()
        lines[i] = b' '.join(p)
        out += new
        if i % 64 == 0:
            print('  %d/%d' % (i, n), flush=True)
    assert off == len(blob), 'index does not cover dali_img.bin exactly'
    os.makedirs(dst, exist_ok=True)
    open(os.path.join(dst, 'dali_img.bin'), 'wb').write(out)
    open(os.path.join(dst, 'dali_img.txt'), 'wb').write(nl.join(lines))
    print('dali_img.bin: %d -> %d bytes (%d images)' % (len(blob), len(out), n))


def showcase(path):
    """Only artwork drawn by this project (no firmware graphics)."""
    bg = (26, 31, 40, 255)
    sh = Image.new('RGBA', (1000, 820), bg)
    d = ImageDraw.Draw(sh)
    sh.alpha_composite(welcome(960, 540).resize((640, 360), Image.LANCZOS), (20, 20))
    sh.alpha_composite(art.panda(300), (680, 50))
    x = 20
    for im in (art.panda(180, dim=True), art.store(180), art.store(180, dim=True)):
        sh.alpha_composite(im, (x, 400)); x += 200
    tiles = [(214, 222, 230, 255), (44, 52, 64, 255)]
    x = 20
    for fn in (art2.gear, art2.sources, art2.livetv):
        for focus in (True, False):
            t = Image.new('RGBA', (84, 76), tiles[0] if focus else tiles[1])
            t.alpha_composite(fn(68, 63, focus), (8, 6))
            sh.alpha_composite(t, (x, 610)); x += 94
    for focus in (True, False):
        t = Image.new('RGBA', (84, 76), tiles[0] if focus else tiles[1])
        p = art.panda(59, bg=False)
        if not focus:
            p = Image.blend(p, p.convert('LA').convert('RGBA'), 0.5)
        t.alpha_composite(p, (12, 8)); sh.alpha_composite(t, (x, 610)); x += 94
    x = 20
    for im in (art.round_icon(60, (58, 68, 84), '?', (255, 255, 255)),
               art.round_icon(60, (240, 160, 40), '!', (30, 30, 30)),
               art.round_icon(60, (58, 68, 84), '♪', ACCENT, symbol=True, scale=0.6)):
        sh.alpha_composite(im, (x, 720)); x += 80
    d.text((660, 440), 'Panda theme for Vestel MB140', font=fonts.bold(22), fill=(240, 244, 248))
    d.text((660, 475), 'all artwork drawn in code (PIL)', font=fonts.bold(15), fill=(150, 160, 175))
    sh.convert('RGB').save(path)
    print('wrote', path)


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('src', nargs='?'); ap.add_argument('dst', nargs='?')
    ap.add_argument('--dump'); ap.add_argument('--showcase')
    ap.add_argument('--welcome-text', default='VÍTEJTE', help='text of the welcome screen (default: VITEJTE with accent)')
    a = ap.parse_args()
    if a.showcase:
        showcase(a.showcase)
    elif a.src and a.dst:
        build(a.src, a.dst, a.dump, a.welcome_text)
    else:
        ap.print_help()
