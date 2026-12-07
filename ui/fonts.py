"""Locate a bold sans font (text) and a font with the music-note glyph, on Windows, WSL or Linux.
Override with env FONT_BOLD / FONT_SYMBOL."""
import os
from PIL import ImageFont

_BOLD = ['C:/Windows/Fonts/segoeuib.ttf', '/mnt/c/Windows/Fonts/segoeuib.ttf',
         '/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf', '/usr/share/fonts/TTF/DejaVuSans-Bold.ttf',
         '/Library/Fonts/Arial Bold.ttf', '/System/Library/Fonts/Supplemental/Arial Bold.ttf']
_SYMBOL = ['C:/Windows/Fonts/seguisym.ttf', '/mnt/c/Windows/Fonts/seguisym.ttf',
           '/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf', '/usr/share/fonts/TTF/DejaVuSans.ttf']


def _find(env, cands):
    p = os.environ.get(env)
    if p:
        return p
    for c in cands:
        if os.path.exists(c):
            return c
    raise SystemExit('No suitable font found; set %s=/path/to/font.ttf' % env)


def bold(size):
    return ImageFont.truetype(_find('FONT_BOLD', _BOLD), size)


def symbol(size):
    return ImageFont.truetype(_find('FONT_SYMBOL', _SYMBOL), size)
