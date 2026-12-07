#!/usr/bin/env python3
"""Shrink /vendor/mb140_langprofile.bin to the UI languages you actually use.

The profile is an "EFSL" container. Its "Dictionary" blob holds every UI string as a
record of 38 NUL-terminated translations, one per language column, indexed by a
(string-id hash, offset) table. The string area starts with a header of the 38 language
codes (three times), which gives the column order (eng = 0, cze = 5, ...). At boot the app reads the 1.7 MB file and
builds the dictionary from it twice (UI and Novo layer, ~1.6 s on the MB140).

This tool keeps the structure and every column, but empties the translations of the
languages that are not kept. A string that has no text in any kept language keeps all of
its translations (e.g. names of languages written in that language). The parser sees the
same layout, the file shrinks about tenfold, and both dictionary builds get faster.

usage: trim_langprofile.py in.bin out.bin [--keep eng,cze]
"""
import argparse, struct


ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument('src'); ap.add_argument('dst')
ap.add_argument('--keep', default='eng,cze', help='comma separated column codes to keep (default eng,cze)')
a = ap.parse_args()

d = bytearray(open(a.src, 'rb').read())
u32 = lambda o: struct.unpack_from('<I', d, o)[0]
assert d[:4] == b'EFSL' and d[0x10:0x1b] == b'langprofile'
ESTART, NAMES = u32(0x24), u32(0x28)
# container entries: (name_off, hash, type, size, value) * n, from 0x40 to ESTART
ents = list(range(0x40, ESTART, 20))
dic = [o for o in ents if u32(o + 8) & 0xff == 4]
assert len(dic) == 1
DE = dic[0]
B, BSZ = u32(DE + 16), u32(DE + 12)
BEND = B + BSZ
nlang, nstr = u32(B), u32(B + 4)
SB = B + 8 + 8 * nstr
# language-code header: nlang codes, each three times
hdr = bytes(d[SB:BEND]).split(b'\0')[:3 * nlang]
COLS = [c.decode() for c in hdr[::3]]
assert all(hdr[3 * k] == hdr[3 * k + 1] == hdr[3 * k + 2] for k in range(nlang)) and len(COLS[0]) == 3, COLS
keep = [COLS.index(c) for c in a.keep.split(',')]
HLEN = sum(len(c) + 1 for c in hdr)
RB = SB + HLEN                               # base of the record offsets
tab = [struct.unpack_from('<II', d, B + 8 + 8 * i) for i in range(nstr)]
offs = [o for _, o in tab]
assert offs == sorted(offs) and offs[0] == 0

recs = []
for i, (h, off) in enumerate(tab):
    end = RB + offs[i + 1] if i + 1 < nstr else BEND
    raw = bytes(d[RB + off:end])
    parts = raw.split(b'\0')
    assert parts[-1] == b'' and len(parts) - 1 == nlang, (i, len(parts))
    cols = parts[:-1]
    if any(cols[k] for k in keep):
        cols = [c if k in keep else b'' for k, c in enumerate(cols)]
    recs.append(b'\0'.join(cols) + b'\0')

blob = bytearray(struct.pack('<II', nlang, nstr))
o = 0
for (h, _), r in zip(tab, recs):
    blob += struct.pack('<II', h, o); o += len(r)
blob += d[SB:RB] + b''.join(recs)
delta = BSZ - len(blob)

out = bytearray(d[:B]) + blob + d[BEND:]
w32 = lambda o, v: struct.pack_into('<I', out, o, v)
w32(DE + 12, len(blob))
for f in (0x08, 0x28):                       # total size, start of the (stripped) name table
    w32(f, u32(f) - delta)
for e in ents:                               # name offsets and string values behind the blob
    for f in (0, 16):
        v = u32(e + f)
        if v >= BEND and not (e == DE and f == 16):
            w32(e + f, v - delta)
open(a.dst, 'wb').write(out)
kept = sum(1 for r in recs if r.count(b'\0') == nlang)
print('%s: %d -> %d bytes, %d strings, kept columns %s' % (a.dst, len(d), len(out), nstr, a.keep))
