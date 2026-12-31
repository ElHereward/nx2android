// 60 fps for a game that moves its world by a fixed step per frame (docs/ARCHITECTURE.md, 60 fps by a speed mod). Shown twice as often such a game runs at
// double speed, so its 60 fps needs a mod that rescales every per-frame amount, in the code and in data files the game reads at its start. porter puts the mod
// into the data pack as a folder (porter/fps60_mod.py), and DM_FPS60_MOD names it:
//   main.tsv    the code writes: "<offset>\t<bytes there>\t<new bytes>" (hex) in main's rewritten image, after a "# ROWS <n>" line
//   romfs/      the data files, read before the game's RomFS
//   env.txt     KEY=VALUE switches for 60 fps only (what the game needs to be drawn twice as often)
// The player's choice (DM_FPS_TARGET, the pause menu's Frame rate row) is read once, when main is loaded: 60 applies all of it, 30 none, so 30 fps is the untouched
// game. Code and data belong together, one without the other plays at a wrong speed: every row is checked before the first is written, and anything missing
// leaves the game at 30.
#include <stdatomic.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>

#define MLOG(...) do { fprintf(stderr, "[dm] " __VA_ARGS__); fputc('\n', stderr); } while (0)
enum { ROW_BYTES = 64 };
typedef struct { uint64_t off; uint8_t n, was[ROW_BYTES], now[ROW_BYTES]; } row60;
static _Atomic int g_active;

int dm_fps60_mod_active(void) { return atomic_load(&g_active); }

static int hex(const char *s, uint8_t *out, size_t n) {
    for (size_t i = 0; i < 2 * n; i++) {
        char c = s[i]; int v = c >= '0' && c <= '9' ? c - '0' : c >= 'a' && c <= 'f' ? c - 'a' + 10 : -1;
        if (v < 0) return 0;
        out[i / 2] = (uint8_t)(i & 1 ? out[i / 2] | v : v << 4);
    }
    return 1;
}

// The rows of path that fit the image, all of them or NULL (why says what is wrong)
static row60 *rows_read(const char *path, const uint8_t *image, size_t size, size_t *count, char why[160]) {
    FILE *f = fopen(path, "r"); if (!f) { snprintf(why, 160, "no main.tsv"); return NULL; }
    row60 *r = NULL; size_t n = 0, cap = 0, want = 0; char line[512]; why[0] = 0;
    while (!why[0] && fgets(line, sizeof line, f)) {
        if (line[0] == '#') { unsigned long w; if (sscanf(line, "# ROWS %lu", &w) == 1) want = w; continue; }
        if (n == cap) { size_t c = cap ? 2 * cap : 4096; row60 *q = realloc(r, c * sizeof *r); if (!q) { snprintf(why, 160, "no memory"); break; } r = q; cap = c; }
        char *a = strchr(line, '\t'), *b = a ? strchr(a + 1, '\t') : NULL, *end; row60 *w = &r[n]; size_t la, lb;
        if (!b) { snprintf(why, 160, "row %zu is not a row", n + 1); break; }
        *a++ = 0; *b++ = 0; b[strcspn(b, "\r\n")] = 0; w->off = strtoull(line, &end, 16); la = strlen(a); lb = strlen(b);
        if (*end || !la || la % 2 || la != lb || la / 2 > ROW_BYTES || !hex(a, w->was, la / 2) || !hex(b, w->now, la / 2)) snprintf(why, 160, "row %zu is not a row", n + 1);
        else if (w->off > size || la / 2 > size - w->off || memcmp(image + w->off, w->was, la / 2)) snprintf(why, 160, "main has other bytes at %#llx", (unsigned long long)w->off);
        else { w->n = (uint8_t)(la / 2); n++; }
    }
    fclose(f);
    if (!why[0] && (!n || n != want)) snprintf(why, 160, "main.tsv has %zu of %zu rows", n, want);
    if (why[0]) { free(r); return NULL; }
    *count = n; return r;
}

static void env_read(const char *path) {
    FILE *f = fopen(path, "r"); char line[512]; if (!f) return;
    while (fgets(line, sizeof line, f)) {
        line[strcspn(line, "\r\n")] = 0; char *eq = strchr(line, '=');
        if (line[0] == '#' || !eq || eq == line) continue;
        *eq = 0; setenv(line, eq + 1, 1); MLOG("60 fps mod: %s=%s", line, eq + 1);
    }
    fclose(f);
}

// main's image, just read and still writable (loader.c map_image): the mod when the player chose 60 fps
void dm_fps60_mod_load(uint8_t *image, size_t size) {
    const char *dir = getenv("DM_FPS60_MOD"), *t = getenv("DM_FPS_TARGET"); if (!dir || !*dir) return;
    if (!t || atoi(t) != 60) { MLOG("60 fps mod: not chosen, the game runs untouched at its own rate (%s)", dir); return; }
    char p[1100], why[160]; struct stat st; size_t n = 0; row60 *r = NULL;
    snprintf(p, sizeof p, "%s/romfs", dir);
    if (stat(p, &st) || !S_ISDIR(st.st_mode)) snprintf(why, sizeof why, "no romfs folder");
    else { snprintf(p, sizeof p, "%s/main.tsv", dir); r = rows_read(p, image, size, &n, why); }
    if (!r) { MLOG("[RED] 60 fps mod %s: %s: not used, the game runs at 30 fps", dir, why); return; }
    for (size_t i = 0; i < n; i++) memcpy(image + r[i].off, r[i].now, r[i].n);
    free(r);
    const char *o = getenv("DM_ROMFS_OVERLAY"); char ov[4096];   // the mod's files first: another mod's copy of one would bring the 30 fps speeds back
    snprintf(ov, sizeof ov, "%s/romfs%s%s", dir, o && *o ? ":" : "", o ? o : ""); setenv("DM_ROMFS_OVERLAY", ov, 1);
    setenv("DM_PRESENT_INTERVAL", "display", 1);   // a frame on every tick, whatever interval the game asks for
    setenv("DM_ADAPTIVE_FPS", "0", 1);             // no steps to 40 or 30: they would slow the game down
    snprintf(p, sizeof p, "%s/env.txt", dir); env_read(p);
    atomic_store(&g_active, 1); MLOG("60 fps mod: %zu places of main changed, data files from %s/romfs", n, dir);
}
