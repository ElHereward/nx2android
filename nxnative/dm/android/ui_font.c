// Android port: the font of the pause menu, the text entry and the notes over the game (gfx_vk_present.c), read from the APK's assets/font (porter pipeline.py ui_font)
#include "dm.h"
#include "pixel_font_latin1.h"
#include <android/asset_manager.h>
#include <stdlib.h>
#include <string.h>

__attribute__((weak)) AAssetManager *dm_front_assets(void) { return NULL; }

static uint8_t *asset(const char *name, size_t *n) {   // the whole asset, NUL-terminated (malloc), NULL when the APK has none
    AAssetManager *am = dm_front_assets(); AAsset *a = am ? AAssetManager_open(am, name, AASSET_MODE_BUFFER) : NULL;
    if (!a) return NULL;
    off_t len = AAsset_getLength(a); uint8_t *b = malloc((size_t)len + 1);
    if (b && AAsset_read(a, b, (size_t)len) != len) { free(b); b = NULL; }
    AAsset_close(a); if (b) { b[len] = 0; *n = (size_t)len; }
    return b;
}

// The overlay's font (pixel_font.h): read once, kept for good. Without it the overlay draws Latin-1 only, with the font built in (pixel_font_latin1.h)
const uint8_t *dm_overlay_font(void) {
    static int tried; static const uint8_t *f; if (tried) return f;
    tried = 1; size_t n = 0; uint8_t *b = asset("font/ui.bin", &n);
    if (b && n >= 8 && !memcmp(b, "NXPF", 4)) f = b;
    else { free(b); f = PF_LATIN1; LOG("[RED] the APK has no overlay font (assets/font/ui.bin): the overlay draws Latin-1 only, Chinese, Japanese and Korean as boxes"); }
    return f;
}
