/* i18n.h -- NOVA's languages (phase 4, i18n.c). tr(english) returns the text in the current language, or the English text. */
#pragma once
#include "plat.h"
#include "assets.h"
#define NOVA_LANG_MAX 20                 /* cfg.lang: 0 = follow the camera, 1.. = i18n.c LANGS[] (1 English, 20 Simplified Chinese) */
#define I18N_NFONTS 8                    /* glyph packs per language: F_XS F_SM F_MD F_MDB F_LG F_ROW F_XL F_S9L */
#define I18N_DIRENT 44                   /* NOVALANG.BIN directory entry: code[4], offset u32, size u32, name[32] */
const char *tr(const char *en);
const glyph *i18n_glyph(const font *f, unsigned cp, const u8 **blob);   /* a letter from the language's glyph pack, or 0 */
/* zh-cn: the Chinese block ('LBLM') holds a native 1 bpp bitmap per character PER TIER (16/20/24/27 px, the ascent of
 * each cropped to its ink box and packed at "bits" per pixel (1, 2 or 4). i18n_zh_cell() picks the tier nearest to the em
 * the caller is about to draw and reports that tier's depth; g_zh_rec() blits it 1:1 when the sizes match, else resamples
 * (bilinear, so an anti-aliased master degrades gracefully at every other size). The record is [w][h] + rows
 * (row-major, (w+7)/8 bytes per row, MSB = left) on a src_em x src_em em square, ink bottom = baseline. */
const u8 *i18n_zh_cell(unsigned cp, int em, int *src_em, int *bits);   /* 0 when the character (or the block) is missing */
int i18n_zh_px(void);                    /* largest tier in the loaded block, or 0 when no Chinese block is loaded */
void i18n_init(void);
void i18n_tick(void);                    /* NOVA's task: (re)load when cfg.lang or the camera language changed */
int  i18n_lang(void);                    /* LANGS index in RAM (1 = English) */
int  i18n_wanted(void);
u32  i18n_generation(void);              /* changes whenever the language changes (caches of drawn text) */
const char *i18n_lang_name(int i); int i18n_nlangs(void);
