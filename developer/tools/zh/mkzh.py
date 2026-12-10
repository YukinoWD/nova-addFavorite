#!/usr/bin/env python3
"""zh-cn: the Chinese block of NOVALANG.BIN.

One block serves EVERY text font. Instead of the upstream per-font glyph packs (8 B + 12 B + ~60 B of 4-bit RLE per
character per font), the block carries a native 1 bpp bitmap per character PER TIER: 16, 20, 24 and 27 px -- the ascent
of F_SM, F_MD/F_MDB, F_ROW and F_LG, so the four sizes the NOVA menu actually draws are pixel-exact and never scaled.
Each cell is cropped to its ink box, which is what makes four tiers affordable: 32/53/65/82 B per character instead of
32/60/72/108. F_XS (13 px) borrows the 16 tier scaled down; F_XL (50 px) only draws numerals.

Block layout ('LBLM', little endian):

  'LBLM' u32 nstr, u32 text bytes, u32 cells, u32 tiers
  ids[nstr] x {u32 fnv, u32 offset into texts}
  texts (padded)
  u16 cp[cells] (sorted, padded)
  tiers x {u32 px, u32 offset of its blob}
  tiers x u16 cell offset[cells]          (offset inside that tier's blob; each tier blob stays < 64 KiB)
  tier blobs: cell = [w][h][xoff][yoff] + h rows of ceil(w/8) bytes, 1 bpp, MSB = left,
              placed on a px x px em square with the ink bottom on the baseline

src/i18n.c reads it (i18n_zh_cell picks the tier nearest to the font's ascent), src/gfx.c blits it (g_zh_rec: 1:1 when
the sizes match, nearest-neighbour otherwise).

budget: the i18n arena is 0x90a800 - _end; it is 195584 B with S9=0 (the S9-style menu left out of the build, which is
what makes a multi-tier pack possible at all) and 47616 B with S9 in -- single tier only.

usage:
  python3 tools/zh/mkzh.py                  # lang/zh.txt -> out/NOVALANG.BIN (other languages rebuilt first)
  python3 tools/zh/mkzh.py --no-langs       # keep the existing out/NOVALANG.BIN, only replace the zh entry
  python3 tools/zh/mkzh.py --font PATH      # CJK face to rasterise (default: first of FONTS that exists)
  python3 tools/zh/mkzh.py --thr 120        # coverage threshold (0-255) for the 1 bpp bitmaps
  python3 tools/zh/mkzh.py --arena 195584   # size the budget report against a different arena
"""
import os, sys, struct, subprocess
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
MOD = os.path.abspath(os.path.join(HERE, '..', '..'))          # developer/
GEN = os.path.join(MOD, 'gen')
sys.path.insert(0, GEN)

LANG = os.path.join(MOD, 'lang', 'zh.txt')
EN = os.path.join(MOD, 'lang', 'en.txt')
OUT = os.path.join(MOD, 'out', 'NOVALANG.BIN')
ARENA = 195584                                                  # 0x90a800 - _end with S9=0 (see build.sh)
TIERS = [16, 20, 24, 27]                                        # = the ascent of F_SM, F_MD, F_ROW, F_LG

# OFL faces first (a bitmap baked into a released firmware has to come from a font that allows it), then the Windows
# faces that are only meant for local preview.
FONTS = [
    os.environ.get('NOVA_ZH_FONT', ''),
    os.path.join(HERE, 'fonts', 'NotoSansSC-Regular.otf'),
    os.path.join(HERE, 'fonts', 'NotoSansCJKsc-Regular.otf'),
    '/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc',
    '/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc',
    'C:/Windows/Fonts/msyh.ttc',
    'C:/Windows/Fonts/simsun.ttc',
    'C:/Windows/Fonts/simhei.ttf',
]

def fnv(b):
    h = 0x811c9dc5
    for c in b: h = ((h ^ c) * 0x01000193) & 0xffffffff
    return h

def unesc(s): return s.replace('\\n', '\n').replace('\\\\', '\\')

def parse_zh(path):
    """lang/zh.txt -> (meta, {english: translation}, unsure)"""
    meta, tr, unsure, key = {}, {}, [], None
    for raw in open(path, encoding='utf-8'):
        line = raw.rstrip('\n')
        if not line.strip(): key = None; continue
        if line.startswith('#'): continue
        if line.startswith('@'):
            k, _, v = line[1:].partition(' '); meta[k] = v.strip(); continue
        if line.startswith('= ') or line.startswith('=? '):
            if key is None: sys.exit('%s: translation without an English line: %r' % (path, line))
            t = unesc(line.split(' ', 1)[1])
            if t: tr[key] = t
            if line.startswith('=?'): unsure.append(key)
            key = None; continue
        key = unesc(line)
    return meta, tr, unsure

def english():
    out = []
    for line in open(EN, encoding='utf-8'):
        line = line.rstrip('\n')
        if line and not line.startswith('#'): out.append(unesc(line))
    return out

def pad4(b): return b + b'\0' * ((-len(b)) % 4)

def pick_font(path):
    for p in ([path] if path else []) + FONTS:
        if p and os.path.exists(p):
            return p
    sys.exit('no CJK font found: pass --font PATH (Noto Sans SC / Source Han Sans are OFL, Windows faces are not)')

def render_cell(f, ch, px, thr):
    """one character at one tier -> (w, h, xoff, yoff, rows, ink) or None when the face has no glyph.
    The ink box is cropped first (a face's nominal bbox includes ascender/descender space), centred on the em, and its
    bottom row is put on the baseline -- the same anchor g_zh_rec() assumes."""
    try:
        bb = f.getbbox(ch, anchor='ls')
    except Exception:
        return None
    if not bb or bb[2] <= bb[0] or bb[3] <= bb[1]: return None
    W = px + 16
    im = Image.new('L', (W, W), 0); ox, oy = 8, 8 + px
    ImageDraw.Draw(im).text((ox, oy), ch, font=f, anchor='ls', fill=255)
    ink = im.crop((ox + bb[0], oy + bb[1], ox + bb[2], oy + bb[3]))
    if ink.width > px or ink.height > px:
        s = px / float(max(ink.width, ink.height))
        ink = ink.resize((max(1, round(ink.width * s)), max(1, round(ink.height * s))), Image.LANCZOS)
    w, h = ink.size
    xo, yo = (px - w) // 2, max(0, px - h)
    q = ink.load(); rw = (w + 7) // 8
    rows = bytearray(h * rw); n = 0
    for y in range(h):
        for x in range(w):
            if q[x, y] >= thr:
                rows[y * rw + (x >> 3)] |= 1 << (7 - (x & 7)); n += 1
    return w, h, xo, yo, bytes(rows), n

def read_langs():
    """other languages: rebuild with gen/mklang.py, then read its directory (keeps one code path for the block format).
    A build host without the reference Noto faces cannot rasterise Cyrillic/Greek: then the file keeps only the zh block."""
    if not os.path.exists(OUT):
        try:
            subprocess.run([sys.executable, os.path.join(GEN, 'mklang.py'), OUT], check=True)
        except subprocess.CalledProcessError:
            print('mklang.py failed (no reference Noto face for Cyrillic/Greek?): writing the zh block alone')
            return []
    d = open(OUT, 'rb').read()
    if d[:4] != b'NLNG': sys.exit('%s: not a NOVALANG.BIN (regenerate with gen/mklang.py)' % OUT)
    n = d[6] | d[7] << 8; ents = []
    for i in range(n):
        e = d[8 + 44 * i: 8 + 44 * (i + 1)]
        code = e[:4].rstrip(b'\0').decode()
        off, size = struct.unpack('<II', e[4:12])
        name = e[12:44].rstrip(b'\0').decode()
        ents.append((code, name, d[off:off + size]))
    return ents

def main():
    global ARENA, TIERS
    args = sys.argv[1:]
    no_langs = '--no-langs' in args
    font_path, thr = '', 120
    if '--font' in args: font_path = args[args.index('--font') + 1]
    if '--thr' in args: thr = int(args[args.index('--thr') + 1])
    if '--arena' in args: ARENA = int(args[args.index('--arena') + 1])
    if '--tiers' in args: TIERS = [int(t) for t in args[args.index('--tiers') + 1].split(',')]
    if not os.path.exists(LANG): sys.exit('%s: missing (copy lang/en.txt and translate)' % LANG)

    meta, tr, unsure = parse_zh(LANG)
    EN = english(); ens = set(EN)
    stale = [k for k in tr if k not in ens]
    items = sorted((fnv(k.encode()), v.encode()) for k, v in tr.items() if k in ens)
    if len(set(i for i, _ in items)) != len(items): sys.exit('id collision in zh')

    font_file = pick_font(font_path)
    ofl = os.path.basename(font_file).lower().startswith(('noto', 'source', '思源'))
    print('font %s%s' % (font_file, '' if ofl else '   [WARNING: not an OFL face - local preview only, do not ship the pack]'))
    print('tiers %s' % ', '.join('%d px' % t for t in TIERS))

    # characters: everything non-ASCII in the translations, plus the language's own name (Interface > Language draws it
    # through i18n_lang_name() / can_draw(), so a missing 简 would silently fall back to "Chinese (Simplified)")
    chars = sorted({c for _, t in items for c in t.decode('utf-8') if ord(c) >= 0x100 and c != '\n'}
                   | {c for c in meta.get('name', '') if ord(c) >= 0x100})

    fonts = [ImageFont.truetype(font_file, px) for px in TIERS]
    cells = {}                                  # char -> [ (w,h,xo,yo,rows,ink) per tier ]
    missing, thin = [], []
    for c in chars:
        rec = [render_cell(f, c, px, thr) for f, px in zip(fonts, TIERS)]
        if any(r is None or r[5] < 4 for r in rec): missing.append(c); continue
        if min(r[5] for r in rec) < 12: thin.append(c)
        cells[c] = rec
    keep = sorted(cells)
    cps = [ord(c) for c in keep]

    tiers_blob, tiers_off = [], []
    for t, px in enumerate(TIERS):
        blob, offs = bytearray(), []
        for c in keep:
            w, h, xo, yo, rows, _ = cells[c][t]
            offs.append(len(blob))
            blob += bytes((w, h, xo & 0xff, yo & 0xff)) + rows
        if len(blob) >= 65536: sys.exit('tier %d px: %d B > 64 KiB, the u16 cell offsets overflow' % (px, len(blob)))
        tiers_blob.append(bytes(blob)); tiers_off.append(offs)

    text = bytearray(); table = bytearray()
    for h, v in items: table += struct.pack('<II', h, len(text)); text += v + b'\0'
    nt = len(TIERS)
    hdr = (20 + len(table) + len(pad4(bytes(text))) + len(pad4(struct.pack('<%dH' % len(cps), *cps)))
           + nt * 8 + len(pad4(b''.join(struct.pack('<%dH' % len(cps), *o) for o in tiers_off))))
    blob_off = []; acc = hdr
    for b in tiers_blob: blob_off.append(acc); acc += len(pad4(b))
    desc = b''.join(struct.pack('<II', px, off) for px, off in zip(TIERS, blob_off))
    offs_all = pad4(b''.join(struct.pack('<%dH' % len(cps), *o) for o in tiers_off))
    blk = (b'LBLM' + struct.pack('<IIII', len(items), len(text), len(cps), nt)
           + bytes(table) + pad4(bytes(text)) + pad4(struct.pack('<%dH' % len(cps), *cps))
           + desc + offs_all + b''.join(pad4(b) for b in tiers_blob))
    if len(blk) != acc: sys.exit('internal: block size %d != planned %d' % (len(blk), acc))

    others = [] if no_langs else read_langs()
    others = [e for e in others if e[0] != 'zh']
    entries = others + [('zh', meta.get('name', '简体中文'), blk)]
    hdr2 = b'NLNG' + struct.pack('<HH', 1, len(entries))
    off = len(hdr2) + 44 * len(entries); d = bytearray(); data = bytearray()
    for code, name, b in entries:
        d += code.encode()[:3].ljust(4, b'\0') + struct.pack('<II', off + len(data), len(b)) + name.encode()[:31].ljust(32, b'\0')
        data += pad4(b)
    open(OUT, 'wb').write(hdr2 + bytes(d) + bytes(data))

    worst = max(len(e[2]) for e in entries)
    print('zh: %d/%d strings (%d%%), %d characters, %d cells x %d tiers, block %d B, file %d B'
          % (len(items), len(EN), 100 * len(items) // max(1, len(EN)), len(chars), len(cps), nt, len(blk), os.path.getsize(OUT)))
    print('arena %d B: %s' % (ARENA, 'fits (%d B spare)' % (ARENA - worst) if worst <= ARENA else 'DOES NOT FIT (largest block %s %d B)' % (max(entries, key=lambda e: len(e[2]))[0], worst)))
    for px, b in zip(TIERS, tiers_blob):
        print('  %2d px tier: %6d B  (%.1f B per character)' % (px, len(b), len(b) / float(len(cps) or 1)))
    print('zh: %d text B + %d cp B + %d offsets B + %d bitmaps B = %d B'
          % (len(text) + len(table), nt * len(cps) * 2, nt * len(cps) * 2, sum(len(b) for b in tiers_blob), len(blk)))
    if stale: print('STALE %d (English changed since the translation): %r' % (len(stale), stale[:4]))
    if missing: print('NO GLYPH %d (dropped from the pack, will draw as ?): %r' % (len(missing), ''.join(missing)[:60]))
    if thin: print('THIN %d (<=12 ink pixels at the smallest tier, may be unreadable): %r' % (len(thin), ''.join(thin)[:60]))
    if unsure: print('uncertain %d' % len(unsure))

if __name__ == '__main__': main()
