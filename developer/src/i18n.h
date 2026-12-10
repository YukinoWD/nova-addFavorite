/* i18n.h -- NOVA's languages (phase 4, i18n.c). tr(english) returns the text in the current language, or the English text. */
#pragma once
#include "plat.h"
#include "assets.h"
#define NOVA_LANG_MAX 20                 /* cfg.lang: 0 = follow the camera, 1.. = i18n.c LANGS[] (1 English, 20 Simplified Chinese) */
#define I18N_NFONTS 8                    /* glyph packs per language: F_XS F_SM F_MD F_MDB F_LG F_ROW F_XL F_S9L */
#define I18N_DIRENT 44                   /* NOVALANG.BIN directory entry: code[4], offset u32, size u32, name[32] */
const char *tr(const char *en);
const glyph *i18n_glyph(const font *f, unsigned cp, const u8 **blob);   /* a letter from the language's glyph pack, or 0 */
/* zh-cn: the Chinese block ('LBLZ') holds ONE 16x16 1 bpp bitmap per character instead of per-font packs; gfx.c scales it
 * to the ascent of the font that draws it. Returns the 32-byte cell (row-major, 2 bytes per row, MSB = left) or 0. */
const u8 *i18n_zh_glyph(unsigned cp);
int i18n_zh_px(void);                    /* source cell height of i18n_zh_glyph (16), or 0 when no Chinese block is loaded */
void i18n_init(void);
void i18n_tick(void);                    /* NOVA's task: (re)load when cfg.lang or the camera language changed */
int  i18n_lang(void);                    /* LANGS index in RAM (1 = English) */
int  i18n_wanted(void);
u32  i18n_generation(void);              /* changes whenever the language changes (caches of drawn text) */
const char *i18n_lang_name(int i); int i18n_nlangs(void);
