// The launch parameter of a program that its application's launcher (program 0) starts with oe::ExecuteProgram: the choices the launcher would offer, from DM_LAUNCH_PARAMS ("-R|-O"), the first
// one by default. The choice is a line of text in <app folder>/launch_param.txt, so it holds from start to start. Pure text here, for tests/test_launch_params.py; the callers are in hle_oe.c.
#pragma once
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#define LAUNCH_PARAM_MAX 128
// entry i of the list into out (LAUNCH_PARAM_MAX); 0 past its end
static int launch_param_at(const char *list, int i, char *out) {
    const char *p = list;
    for (; i > 0; i--) { p = strchr(p, '|'); if (!p) return 0; p++; }
    size_t n = strcspn(p, "|"); if (n >= LAUNCH_PARAM_MAX) n = LAUNCH_PARAM_MAX - 1;
    memcpy(out, p, n); out[n] = 0; return 1;
}
// the index of the saved choice in the list; 0 (the first) when there is none or the list no longer has it
static int launch_param_index(const char *list, const char *saved) {
    char t[LAUNCH_PARAM_MAX];
    if (saved && *saved) for (int i = 0; launch_param_at(list, i, t); i++) if (!strcmp(t, saved)) return i;
    return 0;
}
static int launch_param_next(const char *list, int i) { char t[LAUNCH_PARAM_MAX]; return launch_param_at(list, i + 1, t) ? i + 1 : 0; }
// The bytes the game gets for an entry, their number (0 when they do not fit): its text with the terminating 0, or for "u32:<value>,<value>,…" little-endian 32-bit words, as GRANDIA HD Collection's
// launcher passes its two choices (text language, voices). A value is a number, or "lang:en=0/ja=1/fr=2/de=3": the number of the language the app runs in (lang, "de" or "de-DE"), the first one's
// when the game has no number for it
static size_t launch_param_bytes(const char *entry, const char *lang, void *out, size_t cap) {
    if (strncmp(entry, "u32:", 4)) { size_t n = strlen(entry) + 1; if (n > cap) return 0; memcpy(out, entry, n); return n; }
    size_t n = 0;
    for (const char *p = entry + 4; ; p++) {
        const char *end = p + strcspn(p, ","), *v = p;
        if (!strncmp(p, "lang:", 5)) {
            size_t l = lang ? strcspn(lang, "-_") : 0; v = NULL;
            for (const char *q = p + 5; q < end; q += strcspn(q, "/,") + 1) {
                size_t k = strcspn(q, "=/,"); if (q[k] != '=') continue;
                if (!v || (k == l && !strncmp(q, lang, l))) v = q + k + 1;
            }
        }
        if (n + 4 > cap) return 0;
        uint32_t w = v ? (uint32_t)strtoul(v, NULL, 0) : 0; for (int i = 0; i < 4; i++) ((uint8_t *)out)[n++] = (uint8_t)(w >> 8 * i);
        if (!*end) return n;
        p = end;
    }
}
