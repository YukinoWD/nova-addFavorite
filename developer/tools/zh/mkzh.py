#!/usr/bin/env python3
"""zh-cn: the Chinese block of NOVALANG.BIN.

Route A: one 16x16 1 bpp bitmap pack serves EVERY text font. The block therefore has no per-font glyph packs and no
glyph structs -- just the sorted code point table and 32 raw bytes per character -- so Chinese costs 34 B per
character instead of 8 B + 12 B + ~60 B (4-bit RLE) per font. src/i18n.c reads the block ('LBLZ') and src/gfx.c
scales the bitmap to the ascent of the font that draws it (glyph_draw_bw).

budget: the i18n arena is 0x90a800 - _end (48640 B today); a block = 16 + 8*nstr + texts + 2*ncp + 32*ncp, padded.

usage:
  python3 tools/zh/mkzh.py                  # lang/zh.txt -> out/NOVALANG.BIN (other languages rebuilt first)
  python3 tools/zh/mkzh.py --no-langs       # keep the existing out/NOVALANG.BIN, only replace the zh entry
  python3 tools/zh/mkzh.py --font PATH      # CJK face to rasterise (default: first of FONTS that exists)
  python3 tools/zh/mkzh.py --thr 120        # coverage threshold (0-255) for the 1 bpp bitmap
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
ARENA = 48640                                                   # 0x90a800 - _end, see mklang.py's check
PX = 16                                                         # bitmap size, also the advance in 1/16 px
COLS = 16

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

def render_bw(f, ch, thr):
    """one character -> 16x16 1 bpp (32 bytes, row-major, MSB = left), or None when the face has no glyph.
    The ink box is cropped, scaled down only if it does not fit, then placed on the cell: centred, bottom row = baseline.
    Cropping first keeps every hanzi (a face's nominal bbox often includes ascender/descender space)."""
    try:
        bb = f.getbbox(ch, anchor='ls')
    except Exception:
        return None
    if not bb or bb[2] <= bb[0] or bb[3] <= bb[1]: return None
    W = 28                                          # room for 16 px hanzi plus a negative left bearing
    im = Image.new('L', (W, W), 0); ox, oy = 8, 22
    ImageDraw.Draw(im).text((ox, oy), ch, font=f, anchor='ls', fill=255)
    ink = im.crop((ox + bb[0], oy + bb[1], ox + bb[2], oy + bb[3]))
    if ink.width > PX or ink.height > PX:
        s = PX / float(max(ink.width, ink.height))
        ink = ink.resize((max(1, round(ink.width * s)), max(1, round(ink.height * s))), Image.LANCZOS)
    cell = Image.new('L', (PX, PX), 0)
    cell.paste(ink, ((PX - ink.width) // 2, PX - ink.height))
    px = cell.load(); bits = bytearray(PX * PX // 8)
    n = 0
    for yy in range(PX):
        for xx in range(PX):
            if px[xx, yy] >= thr:
                bits[yy * 2 + (xx >> 3)] |= 1 << (7 - (xx & 7)); n += 1
    return bytes(bits), n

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
    args = sys.argv[1:]
    no_langs = '--no-langs' in args
    font_path = ''
    thr = 120
    if '--font' in args: font_path = args[args.index('--font') + 1]
    if '--thr' in args: thr = int(args[args.index('--thr') + 1])
    if not os.path.exists(LANG): sys.exit('%s: missing (copy lang/en.txt and translate)' % LANG)

    meta, tr, unsure = parse_zh(LANG)
    EN = english(); ens = set(EN)
    stale = [k for k in tr if k not in ens]
    items = sorted((fnv(k.encode()), v.encode()) for k, v in tr.items() if k in ens)
    if len(set(i for i, _ in items)) != len(items): sys.exit('id collision in zh')

    font_file = pick_font(font_path)
    f = ImageFont.truetype(font_file, PX)
    ofl = os.path.basename(font_file).lower().startswith(('noto', 'source', '思源'))
    print('font %s%s' % (font_file, '' if ofl else '   [WARNING: not an OFL face - local preview only, do not ship the pack]'))

    # characters: everything non-ASCII in the translations, plus the language's own name (Interface > Language draws it
    # through i18n_lang_name() / can_draw(), so a missing 简 would silently fall back to "Chinese (Simplified)")
    chars = sorted({c for _, t in items for c in t.decode('utf-8') if ord(c) >= 0x100 and c != '\n'}
                   | {c for c in meta.get('name', '') if ord(c) >= 0x100})
    bitmaps, missing, thin = {}, [], []
    for c in chars:
        r = render_bw(f, c, thr)
        if not r: missing.append(c); continue
        b, ink = r
        if ink < 4: missing.append(c); continue
        if ink < 12: thin.append(c)
        bitmaps[c] = b
    cps = sorted(ord(c) for c in bitmaps)

    text = bytearray(); table = bytearray()
    for h, v in items: table += struct.pack('<II', h, len(text)); text += v + b'\0'
    blk = (b'LBLZ' + struct.pack('<IIII', len(items), len(text), len(cps), PX)
           + bytes(table) + pad4(bytes(text))
           + pad4(struct.pack('<%dH' % len(cps), *cps))
           + pad4(b''.join(bitmaps[chr(c)] for c in cps)))

    others = read_langs()
    others = [e for e in others if e[0] != 'zh']
    entries = others + [('zh', meta.get('name', '简体中文'), blk)]
    hdr = b'NLNG' + struct.pack('<HH', 1, len(entries))
    off = len(hdr) + 44 * len(entries); d = bytearray(); data = bytearray()
    for code, name, b in entries:
        d += code.encode()[:3].ljust(4, b'\0') + struct.pack('<II', off + len(data), len(b)) + name.encode()[:31].ljust(32, b'\0')
        data += pad4(b)
    open(OUT, 'wb').write(hdr + bytes(d) + bytes(data))

    worst = max(len(e[2]) for e in entries)
    print('zh: %d/%d strings (%d%%), %d characters, %d bitmaps, block %d B, file %d B'
          % (len(items), len(EN), 100 * len(items) // max(1, len(EN)), len(chars), len(cps), len(blk), os.path.getsize(OUT)))
    print('arena %d B: %s' % (ARENA, 'fits (%d B spare)' % (ARENA - worst) if worst <= ARENA else 'DOES NOT FIT (largest block %s %d B)' % (max(entries, key=lambda e: len(e[2]))[0], worst)))
    if stale: print('STALE %d (English changed since the translation): %r' % (len(stale), stale[:4]))
    if missing: print('NO GLYPH %d (dropped from the pack, will draw as ?): %r' % (len(missing), ''.join(missing)[:60]))
    if thin: print('THIN %d (<=12 ink pixels, may be unreadable): %r' % (len(thin), ''.join(thin)[:60]))
    if unsure: print('uncertain %d' % len(unsure))
    print('zh: %d text B + %d cp B + %d bitmap B = %d B'
          % (len(text) + len(table), len(cps) * 2, len(cps) * 32, 16 + len(table) + len(pad4(bytes(text))) + len(pad4(struct.pack('<%dH' % len(cps), *cps))) + len(pad4(b''.join(bitmaps[chr(c)] for c in cps)))))

if __name__ == '__main__': main()
