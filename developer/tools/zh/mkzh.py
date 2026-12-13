#!/usr/bin/env python3
"""zh-cn: the Chinese block of NOVALANG.BIN.

One block serves EVERY text font. Instead of the upstream per-font glyph packs, the block carries a native bitmap per
character PER TIER. A tier is "px:bits" -- the height of the em square and the grey levels packed per pixel: 1 bit =
black/white, 2 bits = 4 levels, 4 bits = 16 levels (anti-aliased). Each cell is cropped to its ink box; a 4 bpp cell
costs ~4x a 1 bpp one, so the tier list is where the size/quality trade is made (see the budget report tail).

The tiers are chosen from what the menu actually asks for (gfx.c: zh_em() = 7/8 of the font's ascent): F_SM 16 -> 14,
F_MD/F_MDB 20 -> 17, F_ROW 24 -> 21, F_LG 27 -> 23. Two masters cover the interface: 21 px for the characters that reach
a 21 px line (list rows, card titles, the help sheet) and 17 px for the ones that never do. tools/zh/em.txt says which
character belongs in which; a character drawn larger than its tier is resampled bilinearly by g_zh_rec() and goes soft,
one drawn smaller is fine.

Block layout ('LBLM', little endian):

  'LBLM' u32 nstr, u32 text bytes, u32 cells, u32 tiers
  ids[nstr] x {u32 fnv, u32 offset into texts}
  texts (padded)
  u16 cp[cells] (sorted, padded)
  tiers x {u32 px, u32 bits, u32 offset of its blob}
  tiers x u32 cell offset[cells]          (offset inside that tier's blob; 32-bit because a filled 24 px 4 bpp tier is > 64 KiB)
  tier blobs: cell = [w][h][top] + h rows of ceil(w*bits/8) bytes, bits per pixel, first pixel in the high bits. The
              ink box is centred on the px x px em square horizontally; [top] is how far its first row sits below the
              em's top row, so the caller puts the glyph back where the face drew it instead of on the baseline.

src/i18n.c reads it (i18n_zh_cell picks the tier nearest to the font's ascent, and reports the tier's depth), src/gfx.c
blits it (g_zh_rec: exact copy when the em matches, bilinear otherwise).

budget: the i18n arena is 0x90a800 - _end; it is 194816 B with S9=0 (the S9-style menu left out of the build, which is
what makes an anti-aliased pack possible at all).

usage:
  python3 tools/zh/mkzh.py                  # lang/zh.txt -> out/NOVALANG.BIN (other languages rebuilt first)
  python3 tools/zh/mkzh.py --tiers 24:4     # one anti-aliased 24 px master (4 bpp), every other size resampled
  python3 tools/zh/mkzh.py --tiers 16:1,20:2,24:4
  python3 tools/zh/mkzh.py --em-list tools/zh/em.txt   # which tier each character gets (default: tools/zh/em.txt)
  python3 tools/zh/mkzh.py --no-langs       # keep the existing out/NOVALANG.BIN, only replace the zh entry
  python3 tools/zh/mkzh.py --font PATH      # CJK face to rasterise (default: tools/zh/fonts/NotoSansSC-Regular.otf)
  python3 tools/zh/mkzh.py --allow-nonfree  # a Windows face for a local preview; refused otherwise
  python3 tools/zh/mkzh.py --thr 120        # coverage threshold used when quantising to 1 bpp
  python3 tools/zh/mkzh.py --arena 194816   # size the budget report against a different arena
  python3 tools/zh/mkzh.py --em-check /tmp/em.txt   # compare a sim "!em" dump against tools/zh/em.txt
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
ARENA = 194560                                                  # 0x90a800 - _end of the S9=0 payload (0x8db000, see out/nova_payload.sym)
# The firmware draws a hanzi at 7/8 of the font's ascent (gfx.c: zh_em), so for F_ROW
# (ascent 24) the cell should be authored at 21 px, not 24: a native 21 px cell is copied
# 1:1 and stays crisp, while a 24 px cell has to be resampled down and goes soft.
#
# Two masters, not one.  Only ~40% of the characters ever reach a 21 px line (list rows, card titles, the help sheet);
# the rest top out at 17 px, where a 21 px master would only be downscaled.  tools/zh/em.txt says which is which, and a
# character is rasterised at its own tier ONLY -- the other tier gets offset 0 (a 3 B empty cell sits at the top of every
# blob so 0 is never a real cell), and i18n_zh_cell() falls back to the nearest tier that has it.  Two tiers cost one more
# 12 B descriptor and one more offset table (4 B per character), and save the ~16 KB a 21 px copy of the small half costs.
TIERS = [(21, 4), (17, 4)]                                        # (em px, bits per pixel); see --tiers

# char -> px, read from tools/zh/em.txt.  A character absent from the list is built at the largest tier and named in the
# report, so new text can only cost space, never sharpness.
EMLIST = os.path.join(HERE, 'em.txt')

# The face that ships: tools/zh/fonts/NotoSansSC-Regular.otf rides along with the tree (OFL, see fonts/OFL.txt), so a
# clean clone rasterises the very bitmaps the released NOVALANG.BIN was made from.  Noto Sans SC is Google's build of
# Source Han Sans (思源黑体); its Regular matches SimHei's weight at 21 px (ink 150 vs 148 px per glyph), so the old
# contrast survives without going to Medium.  Everything after it is a fallback for a host without the committed face.
FONTS = [
    os.environ.get('NOVA_ZH_FONT', ''),
    os.path.join(HERE, 'fonts', 'NotoSansSC-Regular.otf'),
    os.path.join(HERE, 'fonts', 'NotoSansCJKsc-Regular.otf'),
    '/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc',
    '/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc',
    'C:/Windows/Fonts/Noto Sans SC (TrueType).otf',
    'C:/Windows/Fonts/msyh.ttc',
    'C:/Windows/Fonts/simsun.ttc',
    'C:/Windows/Fonts/simhei.ttf',
]

def fnv(b):
    h = 0x811c9dc5
    for c in b: h = ((h ^ c) * 0x01000193) & 0xffffffff
    return h

def unesc(s): return s.replace('\\n', '\n').replace('\\\\', '\\')

def read_ems(path=EMLIST):
    """em.txt -> {char: px}. Lines are '<char> TAB <px>' or '<char> <px>'; '#' starts a comment. A missing file means
    every character is built at the largest tier -- the single-master behaviour of the first release."""
    table = {}
    if not os.path.exists(path): return table
    for ln in open(path, encoding='utf-8'):
        ln = ln.split('#', 1)[0].strip()
        if not ln: continue
        p = ln.split()
        if len(p) != 2: sys.exit('%s: expected "<character> <px>", got %r' % (path, ln))
        try: px_ = int(p[1])
        except ValueError: sys.exit('%s: %r is not a pixel size' % (path, ln))
        table[p[0]] = px_
    return table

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

def ofl_note(path, allow):
    """A bitmap baked into a released firmware has to come from a face that permits it, and only the OFL ones do.  A
    Windows face therefore needs --allow-nonfree and stays a local preview: the empty string means 'safe to ship'."""
    if os.path.basename(path).lower().startswith(('noto', 'source', '思源')):
        return ''
    if not allow:
        sys.exit('%s is not an OFL face: refusing to bake it into the firmware bitmap.\n'
                 '  use tools/zh/fonts/NotoSansSC-Regular.otf (OFL, committed), or --allow-nonfree for a preview only'
                 % path)
    return '   [WARNING: not an OFL face - local preview only, do not ship the pack]'

def render_ink(f, ch, px):
    """one character at one tier -> (ink box, offset of its first row below the em's top), or None when no glyph.
    A face's nominal bbox includes ascender/descender space, so the ink is cropped first -- but where the glyph sits
    inside its em square has to survive.  Pinning every ink box's BOTTOM row to the baseline (the rule until today)
    lifts 实/时/国/了 by 2-3 px and the full-width ，。 by up to 4, so one line's hanzi no longer share a baseline with
    the faces they were drawn for; the offset is what g_zh_rec() restores."""
    try:
        bb = f.getbbox(ch, anchor='ls')
    except Exception:
        return None
    if not bb or bb[2] <= bb[0] or bb[3] <= bb[1]: return None
    W = px + 16
    im = Image.new('L', (W, W), 0); ox, oy = 8, 8 + px
    ImageDraw.Draw(im).text((ox, oy), ch, font=f, anchor='ls', fill=255)
    ink = im.crop((ox + bb[0], oy + bb[1], ox + bb[2], oy + bb[3]))
    off = px + bb[1]                                      # baseline is at oy, so the em's top row is px above it
    if ink.width > px or ink.height > px:                 # a broken metric, or a punctuation mark wider than the em
        k = px / float(max(ink.width, ink.height))
        ink = ink.resize((max(1, round(ink.width * k)), max(1, round(ink.height * k))), Image.LANCZOS)
        off = round(off * k)
    return ink, max(0, min(255, off))

def encode(ink, bits, thr):
    """ink box -> [rows, ink pixels]; bits = 1 (black/white, thresholded), 2 (4 levels), 4 (16 levels)"""
    w, h = ink.size
    rw = (w * bits + 7) // 8
    q = ink.load(); rows = bytearray(h * rw); n = 0
    if bits == 1:
        for y in range(h):
            for x in range(w):
                if q[x, y] >= thr: rows[y * rw + (x >> 3)] |= 1 << (7 - (x & 7)); n += 1
    else:
        top = (1 << bits) - 1
        for y in range(h):
            for x in range(w):
                v = (q[x, y] * top + 127) // 255
                if bits == 4: rows[y * rw + (x >> 1)] |= v << (4 if not (x & 1) else 0)
                else:         rows[y * rw + (x >> 2)] |= v << (6 - 2 * (x & 3))
                if q[x, y] >= thr: n += 1
    return bytes(rows), n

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
    if '--tiers' in args:
        TIERS = []
        for spec in args[args.index('--tiers') + 1].split(','):
            px_, _, bits_ = spec.partition(':')
            bits_ = int(bits_) if bits_ else 4
            if bits_ not in (1, 2, 4): sys.exit('--tiers: bits per pixel must be 1, 2 or 4 (%r)' % spec)
            TIERS.append((int(px_), bits_))
    if not os.path.exists(LANG): sys.exit('%s: missing (copy lang/en.txt and translate)' % LANG)

    meta, tr, unsure = parse_zh(LANG)
    EN = english(); ens = set(EN)
    stale = [k for k in tr if k not in ens]
    items = sorted((fnv(k.encode()), v.encode()) for k, v in tr.items() if k in ens)
    if len(set(i for i, _ in items)) != len(items): sys.exit('id collision in zh')

    font_file = pick_font(font_path)
    print('font %s%s' % (font_file, ofl_note(font_file, '--allow-nonfree' in args)))
    print('tiers %s' % ', '.join('%d px/%d bpp' % t for t in TIERS))

    ems = read_ems(args[args.index('--em-list') + 1] if '--em-list' in args else EMLIST)
    if ems: print('em list %s (%d characters)' % (args[args.index('--em-list') + 1] if '--em-list' in args else EMLIST, len(ems)))

    def tier_of(c):
        """(tier index, px asked for in em.txt or None). Not listed -> the largest tier."""
        want = ems.get(c)
        if want is None: return 0, None
        return min(range(len(TIERS)), key=lambda t: (abs(TIERS[t][0] - want), -TIERS[t][0])), want

    if '--em-check' in args:                      # report the characters a sim run drew above their own tier
        seen = {}
        for ln in open(args[args.index('--em-check') + 1], encoding='utf-8'):
            p = ln.split()
            if len(p) == 3 and p[0] == 'EM': seen[int(p[1], 16)] = max(seen.get(int(p[1], 16), 0), int(p[2]))
        over = [(chr(cp), e, ems[chr(cp)]) for cp, e in sorted(seen.items())
                if ems.get(chr(cp)) is not None and e > ems[chr(cp)] and not (ems[chr(cp)] >= 21 and e <= 23)]
        print('EM CHECK %d characters seen, %d drawn above their tier:' % (len(seen), len(over)))
        for c, e, want in over: print('  %s  drawn %d px, tier %d  -> raise its line in em.txt' % (c, e, want))
        sys.exit(1 if over else 0)

    # characters: everything non-ASCII in the translations, plus the language's own name (Interface > Language draws it
    # through i18n_lang_name() / can_draw(), so a missing 简 would silently fall back to "Chinese (Simplified)")
    chars = sorted({c for _, t in items for c in t.decode('utf-8') if ord(c) >= 0x100 and c != '\n'}
                   | {c for c in meta.get('name', '') if ord(c) >= 0x100})

    fonts = [ImageFont.truetype(font_file, px) for px, _ in TIERS]
    cells = {}                                  # char -> [ (w,h,top,rows,ink) per tier ] or None where it is not built
    missing, thin, newc, remapped = [], [], [], []
    for c in chars:
        t, want = tier_of(c)
        if want is None: newc.append(c)
        elif want != TIERS[t][0]: remapped.append((c, want, TIERS[t][0]))
        rec = [None] * len(TIERS)
        px, bits = TIERS[t]
        r = render_ink(fonts[t], c, px)
        if r is not None:
            ink, top = r
            rows, n = encode(ink, bits, thr)
            rec[t] = (ink.width, ink.height, top, rows, n)
        if rec[t] is None or rec[t][4] < 4: missing.append(c); continue
        if rec[t][4] < 12: thin.append(c)
        cells[c] = rec
    keep = sorted(cells)
    cps = [ord(c) for c in keep]
    per_tier = [sum(1 for c in keep if cells[c][t] is not None) for t in range(len(TIERS))]

    tiers_blob, tiers_off = [], []
    for t, (px, bits) in enumerate(TIERS):
        blob, offs = bytearray(b'\0\0\0'), []   # cell 0 is empty, so offset 0 is free to mean 'no glyph in this tier'
        for c in keep:
            if cells[c][t] is None: offs.append(0); continue
            w, h, top, rows, _ = cells[c][t]
            offs.append(len(blob))
            blob += bytes((w, h, top)) + rows
        if len(blob) >= (1 << 31): sys.exit('tier %d px/%d bpp: %d B is past the 2 GiB the block offsets can address' % (px, bits, len(blob)))
        tiers_blob.append(bytes(blob)); tiers_off.append(offs)

    text = bytearray(); table = bytearray()
    for h, v in items: table += struct.pack('<II', h, len(text)); text += v + b'\0'
    nt = len(TIERS)
    hdr = (20 + len(table) + len(pad4(bytes(text))) + len(pad4(struct.pack('<%dH' % len(cps), *cps)))
           + nt * 12 + len(pad4(b''.join(struct.pack('<%dI' % len(cps), *o) for o in tiers_off))))
    blob_off = []; acc = hdr
    for b in tiers_blob: blob_off.append(acc); acc += len(pad4(b))
    desc = b''.join(struct.pack('<III', px, bits, off) for (px, bits), off in zip(TIERS, blob_off))
    offs_all = pad4(b''.join(struct.pack('<%dI' % len(cps), *o) for o in tiers_off))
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
    for (px, bits), b, cnt in zip(TIERS, tiers_blob, per_tier):
        print('  %2d px/%d bpp tier: %6d B  (%d characters, %.1f B each)' % (px, bits, len(b), cnt, len(b) / float(cnt or 1)))
    print('zh: %d text B + %d cp B + %d offsets B + %d bitmaps B = %d B'
          % (len(text) + len(table), nt * len(cps) * 2, nt * len(cps) * 2, sum(len(b) for b in tiers_blob), len(blk)))
    if newc: print('NEW %d (not in em.txt, built at %d px -- add a line at 17 if it only ever shows small): %r'
                   % (len(newc), TIERS[0][0], ''.join(newc)[:60]))
    if remapped: print('REMAPPED %d (em.txt asks for a tier that does not exist): %r' % (len(remapped), remapped[:6]))
    if stale: print('STALE %d (English changed since the translation): %r' % (len(stale), stale[:4]))
    if missing: print('NO GLYPH %d (dropped from the pack, will draw as ?): %r' % (len(missing), ''.join(missing)[:60]))
    if thin: print('THIN %d (<=12 ink pixels at the smallest tier, may be unreadable): %r' % (len(thin), ''.join(thin)[:60]))
    if unsure: print('uncertain %d' % len(unsure))

if __name__ == '__main__': main()
