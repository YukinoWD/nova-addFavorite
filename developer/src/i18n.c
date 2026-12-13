/* i18n.c -- NOVA's languages (phase 4).
 *
 * Strings: NOVA keeps its English text in the code (the fallback: no file = English). The id of a string is the 32-bit
 * FNV-1a hash of its English UTF-8 bytes (gen/mkstrings.py computes the same). tr(english) hashes the text it is about to
 * draw and looks the id up in the current language's table; gfx.c and s9menu.c call it in every text primitive, so item
 * tables, choices, titles, toasts and help lines need no changes. A string that is not in the table (numbers, film names,
 * file names, a text changed since it was translated) is drawn as it is.
 * Card file a:\NOVALANG.BIN (gen/mklang.py from lang/<code>.txt): a directory and one block per language; only the block of
 * the current language is read, into the free RAM between NOVA's image and 0x90f800 (no fixed buffer: the payload build
 * has ~48 KiB more there than NOVA.BIN). A block = the sorted id table + UTF-8 texts + glyph packs for the letters the
 * language needs that the built-in fonts do not have (Cyrillic, Greek), one pack per text font (FONTS[] order).
 * Language: cfg.lang 0 = follow the camera (its language byte 0x3c64e70, mapped in CAM[]), else LANGS[cfg.lang]. */
#include "i18n.h"
#include "feat.h"
#include "gfx.h"
#include "natmenu.h"
typedef struct { const char *code, *name, *ename; } lang_t;
/* fixed list: cfg.lang indexes it (stable in NOVA.CFG whatever the card file holds); 0 = Auto */
static const lang_t LANGS[] = { {"", "Auto (camera)", "Auto (camera)"}, {"en", "English", "English"}, {"it", "Italiano", "Italian"}, {"de", "Deutsch", "German"},
    {"fr", "Fran\xc3\xa7" "ais", "French"}, {"es", "Espa\xc3\xb1ol", "Spanish"}, {"pt", "Portugu\xc3\xaas", "Portuguese"}, {"nl", "Nederlands", "Dutch"},
    {"sv", "Svenska", "Swedish"}, {"da", "Dansk", "Danish"}, {"nb", "Norsk", "Norwegian"}, {"fi", "Suomi", "Finnish"}, {"pl", "Polski", "Polish"},
    {"cs", "\xc4\x8c" "e\xc5\xa1tina", "Czech"}, {"hu", "Magyar", "Hungarian"}, {"ro", "Rom\xc3\xa2n\xc4\x83", "Romanian"}, {"tr", "T\xc3\xbcrk\xc3\xa7" "e", "Turkish"},
    {"ru", "\xd0\xa0\xd1\x83\xd1\x81\xd1\x81\xd0\xba\xd0\xb8\xd0\xb9", "Russian"}, {"uk", "\xd0\xa3\xd0\xba\xd1\x80\xd0\xb0\xd1\x97\xd0\xbd\xd1\x81\xd1\x8c\xd0\xba\xd0\xb0", "Ukrainian"},
    {"el", "\xce\x95\xce\xbb\xce\xbb\xce\xb7\xce\xbd\xce\xb9\xce\xba\xce\xac", "Greek"},
    {"zh", "\xe7\xae\x80\xe4\xbd\x93\xe4\xb8\xad\xe6\x96\x87", "Chinese (Simplified)"} };   /* zh-cn: block 'LBLZ' */
#define NL (int)(sizeof LANGS / sizeof LANGS[0])
/* camera language index (Setup > Language, 28 values; read from the firmware's string tables, see README) -> LANGS[] */
static const signed char CAM[28] = { 1, 1, 3, 4, 5, 2, 20, 20, 17, 12, 13, 14, 7, 1, 1, 16, 6, 6, 1, 1, 4, 11, 9, 8, 19, 1, 1, 15 };
/* 0 ja 1 en 2 de 3 fr 4 es 5 it 6/7 zh 8 ru 9 pl 10 cs 11 hu 12 nl 13 th 14 ko 15 tr 16 pt 17 pt-BR 18 ar 19 fa 20 fr-CA 21 fi
 * 22 da 23 sv 24 el 25 vi 26 hi 27 ro; no firmware language for Norwegian and Ukrainian (choose them by hand) */
static u32 fnv(const char *s) { u32 h = 0x811c9dc5u; while (*s) h = (h ^ (u8)*s++) * 0x01000193u; return h; }
typedef struct { u32 id, off; } ent_t;
typedef struct { u32 n, blob; const u16 *cp; const glyph *g; const u8 *data; } pack_t;
static const ent_t *ents; static u32 nents; static const char *pool; static pack_t packs[I18N_NFONTS];
/* zh-cn: the Chinese block ('LBLM') carries a native bitmap per character PER TIER, shared by every font (no glyph structs:
 * a cell is 3 B ([w][h][top], the ink's offset below the em's top) + ink rows). A tier is an em height and a depth
 * (1/2/4 bits per pixel); i18n_zh_cell() returns the tier nearest to the requested em plus that tier's depth, and
 * src/gfx.c blits it 1:1 or resamples it. A character is packed at one tier only (tools/zh/em.txt says which): the other
 * tiers hold offset 0, and the lookup walks to the nearest tier that does have it rather than returning an empty cell. */
#define I18N_ZT 4
static const u16 *zh_cp; static u32 zh_n;
static const u8 *zh_tier[I18N_ZT]; static const u32 *zh_toff[I18N_ZT]; static u8 zh_tpx[I18N_ZT], zh_tbits[I18N_ZT]; static u32 zh_nt;
#define MAGIC(a, b, c, d) ((u32)(a) | (u32)(b) << 8 | (u32)(c) << 16 | (u32)(d) << 24)
static int loaded = 1;                                  /* LANGS index of what is in RAM: 1 = English (nothing loaded) */
static int want_last = -1; static u32 gen_no = 1;
volatile u32 i18n_stats[6];                             /* loads, load failures (no file / no block / too big), strings, arena bytes, block bytes, lookups */
int i18n_lang(void) { return loaded; }
u32 i18n_generation(void) { return gen_no; }
const char *tr(const char *en)
{
    if (!nents || !en || !*en) return en;
    u32 h = fnv(en), lo = 0, hi = nents;
    while (lo < hi) { u32 m = (lo + hi) >> 1; u32 v = ents[m].id; if (v == h) return pool + ents[m].off; if (v < h) lo = m + 1; else hi = m; }
    return en;
}
/* glyph packs: FONTS[i] is the font whose letters pack i extends (identified by its glyph table: the F_SMALL-style aliases share it) */
extern const font F_XS, F_SM, F_MD, F_MDB, F_LG, F_ROW, F_XL, F_S9L;
static const glyph *font_key(int i) { static const font *const F[I18N_NFONTS] = { &F_XS, &F_SM, &F_MD, &F_MDB, &F_LG, &F_ROW, &F_XL, &F_S9L }; return F[i]->g; }
const glyph *i18n_glyph(const font *f, unsigned cp, const u8 **blob)
{
    if (cp < 0x100) return 0;
    if (f->g == F_XL.g && !packs[6].n) f = &F_LG;                     /* b25: no F_XL pack (mklang): the F_LG letter instead */
    if (f->g == F_MDB.g && !packs[3].n) f = &F_MD;                    /* rc1: no F_MDB pack (mklang): the F_MD letter (same 20 px) */
    for (int i = 0; i < I18N_NFONTS; i++) {
        const pack_t *p = &packs[i]; if (!p->n || font_key(i) != f->g) continue;
        u32 lo = 0, hi = p->n;
        while (lo < hi) { u32 m = (lo + hi) >> 1; if (p->cp[m] == cp) { *blob = p->data; return &p->g[m]; } if (p->cp[m] < cp) lo = m + 1; else hi = m; }
        return 0;
    }
    return 0;
}
/* zh-cn: the cell for cp on the tier nearest to em (the ascent of the font about to draw it); *src_em = that tier's size */
#include "zh_rom.h"                                       /* 简体中文 for the picker: see tools/zh/mkrom.py */
/* the tier whose em is nearest to what the font asks for; the card pack and the built-in table use the same rule */
static int zh_nearest(const u8 *px, u32 n, int em)
{
    int t = 0, bd = 1 << 20;
    for (u32 i = 0; i < n; i++) { int d = (int)px[i] - em; if (d < 0) d = -d; if (d < bd) { bd = d; t = (int)i; } }
    return t;
}
const u8 *i18n_zh_cell(unsigned cp, int em, int *src_em, int *bits)
{
    if (cp < 0x100) return 0;
    if (zh_n && zh_nt) {
        u32 lo = 0, hi = zh_n;
        for (;;) {
            if (lo >= hi) break;
            u32 k = (lo + hi) >> 1;
            if (zh_cp[k] == cp) {
                int t = zh_nearest(zh_tpx, zh_nt, em);
                u32 o = zh_toff[t][k];
                if (!o) {                              /* each character is packed at its own tier only (tools/zh/em.txt):
                                                          offset 0 means "not in this one", so take the nearest tier that is */
                    int bd = 1 << 20, bt = -1;
                    for (u32 j = 0; j < zh_nt; j++) {
                        if (!zh_toff[j][k]) continue;
                        int d = (int)zh_tpx[j] - em; if (d < 0) d = -d;
                        if (d < bd) { bd = d; bt = (int)j; }
                    }
                    if (bt < 0) return 0;
                    t = bt; o = zh_toff[t][k];
                }
                *src_em = zh_tpx[t]; *bits = zh_tbits[t];
                return zh_tier[t] + o;
            }
            if (zh_cp[k] < cp) lo = k + 1; else hi = k;
        }
    }
    /* Built-in fallback: Interface > Language has to read 简体中文 even when the card has no Chinese block (or has not
     * loaded it yet). 4 characters, 2 sizes, 4 bpp -- see tools/zh/mkrom.py. A translated cell always wins over this. */
    for (u32 i = 0; i < ZH_ROM_N; i++) if (zh_rom_cp[i] == cp) {
        int t = zh_nearest(zh_rom_px, ZH_ROM_NT, em);
        *src_em = zh_rom_px[t]; *bits = zh_rom_bits[t];
        return zh_rom_blob + zh_rom_off[t][i];
    }
    return 0;
}
int i18n_zh_px(void) { return zh_nt ? zh_tpx[zh_nt - 1] : 0; }
/* ---- loading ---- */
static const char LANG_PATH[] = "a:\\NOVALANG.BIN";
#ifdef __arm__
extern char _end[];
#define I18N_ARENA_END 0x0090a800u   /* b25: up to the warm-restart journal (unhook.h NJ_AT). Until b24 it ran to 0x90f800 and a
                                        large block (ru, 74 KB) overwrote the journal at 0x90a000 */
static u8 *arena(u32 *len) { u32 a = ((u32)_end + 63) & ~63u; *len = I18N_ARENA_END > a ? I18N_ARENA_END - a : 0; return (u8 *)a; }
#else
static u8 sim_arena[194560] __attribute__((aligned(64)));           /* PC simulator: the payload's free RAM with S9=0 (_end 0x8db000, see out/nova_payload.sym) */
static u8 *arena(u32 *len) { *len = sizeof sim_arena; return sim_arena; }
#endif
static u32 rd32(const u8 *p) { return (u32)p[0] | (u32)p[1] << 8 | (u32)p[2] << 16 | (u32)p[3] << 24; }
static void unload(void) { nents = 0; ents = 0; pool = 0; zh_cp = 0; zh_n = 0; zh_nt = 0; for (int i = 0; i < I18N_ZT; i++) { zh_tier[i] = 0; zh_toff[i] = 0; zh_tpx[i] = 0; zh_tbits[i] = 0; } for (int i = 0; i < I18N_NFONTS; i++) packs[i].n = 0; loaded = 1; gen_no++; }
static int load(int li)                                 /* 0 = ok; English needs nothing */
{
    unload(); if (li <= 1) return 0;
    u8 hd[8]; if (p_fopen(LANG_PATH)) { i18n_stats[1]++; return -1; }
    int r = -2; u32 al; u8 *A = arena(&al);
    if (p_fread(hd, 8) == 8 && hd[0] == 'N' && hd[1] == 'L' && hd[2] == 'N' && hd[3] == 'G') {
        u32 n = hd[6] | hd[7] << 8, off = 0, size = 0; u8 d[I18N_DIRENT];
        for (u32 i = 0; i < n && i < 64; i++) { if (p_fread(d, I18N_DIRENT) != I18N_DIRENT) break;
            const char *c = LANGS[li].code; if (d[0] == (u8)c[0] && d[1] == (u8)c[1] && d[2] == 0) { off = rd32(d + 4); size = rd32(d + 8); } }
        if (!off) r = -3;
        else if (size > al || size < 16) r = -4;            /* does not fit the free RAM (NOVA.BIN builds have less than the payload) */
        else if (p_fseek(off) == 0 && p_fread(A, size) == (int)size && rd32(A) == MAGIC('L', 'B', 'L', 'K')) {
            u32 ns = rd32(A + 4), np = rd32(A + 8), sb = rd32(A + 12); const u8 *q = A + 16;
            ents = (const ent_t *)q; q += ns * 8; pool = (const char *)q; q += (sb + 3) & ~3u;
            for (u32 i = 0; i < np && i < I18N_NFONTS; i++) {
                pack_t *p = &packs[i]; p->n = rd32(q); p->blob = rd32(q + 4); q += 8;
                p->cp = (const u16 *)q; q += (p->n * 2 + 3) & ~3u; p->g = (const glyph *)q; q += p->n * sizeof(glyph); p->data = q; q += (p->blob + 3) & ~3u;
            }
            if ((u32)(q - A) <= size) { nents = ns; loaded = li; i18n_stats[2] = ns; i18n_stats[4] = size; r = 0; }
            else { for (int i = 0; i < I18N_NFONTS; i++) packs[i].n = 0; ents = 0; r = -5; }
        } else if (p_fseek(off) == 0 && p_fread(A, size) == (int)size && rd32(A) == MAGIC('L', 'B', 'L', 'M')) {
            /* zh-cn: 'LBLM' u32 nstr, u32 text bytes, u32 cells, u32 tiers | ids | texts | u16 cp[] |
             * nt x {u32 px, u32 bits, u32 blob offset} | nt x u32 cell offset[cells] | nt blobs of cells */
            u32 ns = rd32(A + 4), tb = rd32(A + 8), ncp = rd32(A + 12), nt = rd32(A + 16), q = 20;
            if (ns > 4096 || ncp > 8192 || nt < 1 || nt > I18N_ZT) r = -5;
            else {
                ents = (const ent_t *)(A + q); q += ns * 8;
                pool = (const char *)(A + q); q += (tb + 3) & ~3u;
                const u8 *cps = A + q; q += (ncp * 2 + 3) & ~3u;
                const u8 *desc = A + q; q += nt * 12;
                const u8 *offs = A + q; q += (nt * ncp * 4 + 3) & ~3u;
                if (q > size) r = -5;
                else {
                    int ok = 1; zh_n = ncp; zh_nt = nt; zh_cp = (const u16 *)cps;
                    for (u32 i = 0; i < nt; i++) {
                        u32 px = rd32(desc + i * 12), bpp = rd32(desc + i * 12 + 4), bo = rd32(desc + i * 12 + 8);
                        if (px < 8 || px > 64 || bo < q || bo >= size) { ok = 0; break; }
                        if (bpp != 1 && bpp != 2 && bpp != 4) { ok = 0; break; }
                        zh_tpx[i] = (u8)px; zh_tbits[i] = (u8)bpp; zh_tier[i] = A + bo; zh_toff[i] = (const u32 *)(offs + i * ncp * 4);
                    }
                    if (!ok) { zh_n = 0; zh_nt = 0; zh_cp = 0; for (u32 i = 0; i < I18N_ZT; i++) zh_tier[i] = 0; r = -5; }
                    else { nents = ns; loaded = li; i18n_stats[2] = ns; i18n_stats[4] = size; r = 0; }
                }
            }
        }
    }
    p_fclose(); i18n_stats[3] = al;
    if (r) i18n_stats[1]++; else i18n_stats[0]++;
    gen_no++; return r;
}
/* the camera's UI language byte is read by natmenu.c, which the S9=0 build leaves out (build.sh): then Auto = English */
#ifdef NOVA_NO_S9
static int cam_lang(void) { return -1; }
#else
static int cam_lang(void) { return nm_language(); }
#endif
int i18n_wanted(void) { int l = cfg.lang; if (l > 0 && l < NL) return l; int cam = cam_lang(); return cam >= 0 && cam < 28 ? CAM[cam] : 1; }   /* the camera language byte 0x3c64e70 (natmenu.c) */
int i18n_last_error;
void i18n_tick(void)                                     /* NOVA's task: load the language when the wish changes */
{
    int w = i18n_wanted();
    if (w == want_last) return;
    want_last = w; i18n_last_error = load(w);
    if (i18n_last_error && w > 1) feat_note(LANGS[w].ename, 3000);   /* the file / block is missing: English stays */
}
void i18n_init(void) { want_last = -1; i18n_tick(); }
/* ---- the "Language" row: Auto, English, then every language of the fixed list (native names; when the current fonts cannot
 * draw a name, e.g. Cyrillic while a Latin language is loaded, the English name is shown) ---- */
static int can_draw(const char *s)
{
    while (*s) { const u8 *p = (const u8 *)s; unsigned c = *p++;
        if (c >= 0xe0) { c = ((c & 15) << 12) | ((p[0] & 63) << 6) | (p[1] & 63); p += 2; } else if (c >= 0xc0) { c = ((c & 31) << 6) | (p[0] & 63); p += 1; }
        s = (const char *)p; if (c < 0x180) continue;
        if (c >= 0x218 && c <= 0x21b) continue; const u8 *b; int se, sb; if (!i18n_glyph(&F_ROW, c, &b) && !i18n_zh_cell(c, 24, &se, &sb)) return 0; }
    return 1;
}
const char *i18n_lang_name(int i) { if (i < 0 || i >= NL) return "?"; return can_draw(LANGS[i].name) ? LANGS[i].name : LANGS[i].ename; }
int i18n_nlangs(void) { return NL; }
