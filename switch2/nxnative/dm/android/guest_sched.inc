// Which of the process's threads run first and where (perf_android.c, looked at once a second on the presenting thread), and a live comparison of settings.
// DM_LEAD_NICE=<n> (live, 0 = off): the game's threads pinned to Switch core 0 at the main thread's priority or better get this nice value, ahead of every other thread of the process
// (all have -10 without it). A console runs each of them on a core of its own; here they queue for a few fast cores, and the ones on core 0 are the ones the others build on (the main
// thread, the first worker of a job system). A thread that used more than half a core in the last second keeps its own value: one that waits by spinning would hold up those it waits for.
// Idea and rule: Asterwake's DM_VK_LEAD_NICE (Link-248/asterwake 330f312d, 0873e816; GPL-3.0).
// DM_GUEST_CPUS / DM_LEAD_CPUS / DM_REPLAY_CPUS=<mask or fast> (live, 0 = all): the CPUs for all of the game's threads, for the lead threads, for this
// thread (unset: as the game's; it records every draw, so a little core would hold up the frame).
#include <sys/resource.h>
int dm_guest_threads(int *tid, int *core, int *prio, int cap);   // hle_thread.c
#define GS_MAX 256
#define GS_LEAD_PRIO 44   // Horizon's default, the main thread's
static struct gs { int tid, was, on, cpus, seen; int64_t cpu; } g_gs[GS_MAX];
static int g_ngs;
static int64_t gs_cpu(int tid) { struct timespec t; return clock_gettime((clockid_t)(~(unsigned)tid << 3 | 6), &t) ? 0 : t.tv_sec * 1000000000ll + t.tv_nsec; }
static int gs_env(const char *n) { const char *e = getenv(n); return e && *e ? (int)strtol(e, NULL, 0) : 0; }
// A CPU mask from a setting: a number, or "fast" = every CPU of at least half the fastest one's capacity (without a phone's little cores; 0, no limit, where all are alike)
static int gs_fast(void) {
    static int mask = -1; if (mask >= 0) return mask;
    int cap[32] = {0}, top = 0, m = 0, n = 0;
    for (int c = 0; c < 32; c++) { char f[64]; snprintf(f, sizeof f, "/sys/devices/system/cpu/cpu%d/cpu_capacity", c); FILE *h = fopen(f, "r"); if (!h) continue;
        if (fscanf(h, "%d", &cap[c]) != 1) cap[c] = 0; fclose(h); if (cap[c] > 0) n++; if (cap[c] > top) top = cap[c]; }
    int k = 0; for (int c = 0; c < 32; c++) if (cap[c] > 0 && 2 * cap[c] >= top) { m |= 1 << c; k++; }
    mask = k == n || k < 4 ? 0 : m;   // too few of them would only queue
    LOG("[sched] fast CPUs: mask %#x of %d CPUs (0: no limit)", mask, n);
    return mask;
}
static int gs_mask(const char *n) { const char *e = getenv(n); return e && !strcmp(e, "fast") ? gs_fast() : gs_env(n); }
static int gs_place(int tid, int mask) {   // mask 0: every CPU
    cpu_set_t s; CPU_ZERO(&s); for (int c = 0; c < 32; c++) if (!mask || mask >> c & 1) CPU_SET(c, &s);
    return sched_setaffinity(tid, sizeof s, &s);
}
static void guest_sched(int force) {
    static int64_t last; static int self_cpus, said = 0x7fffffff; int64_t now = perf_now(); double ns = last ? (double)(now - last) : 0;
    if (!force && ns && ns < 1e9) return;
    int nice = gs_env("DM_LEAD_NICE"), all = gs_mask("DM_GUEST_CPUS"), lcpus = gs_mask("DM_LEAD_CPUS"), rcpus = getenv("DM_REPLAY_CPUS") ? gs_mask("DM_REPLAY_CPUS") : all, log = gs_env("DM_SCHED_LOG");
    if (nice < -20 || nice > 0) nice = 0;
    if (rcpus != self_cpus) { gs_place(0, rcpus); self_cpus = rcpus; }
    if (!nice && !all && !lcpus && !g_ngs && !log) return;
    int share = !force && ns > 0; if (!force) last = now;   // a forced look between two (DM_AB) leaves the measured second as it is
    int tid[GS_MAX], core[GS_MAX], prio[GS_MAX], n = dm_guest_threads(tid, core, prio, GS_MAX), lead = 0;
    for (int k = 0; k < g_ngs; k++) g_gs[k].seen = 0;
    for (int i = 0; i < n; i++) {
        int k = 0; while (k < g_ngs && g_gs[k].tid != tid[i]) k++;
        errno = 0; int was = getpriority(PRIO_PROCESS, (id_t)tid[i]); if (errno) continue;
        if (k == g_ngs) { if (g_ngs == GS_MAX) break; g_gs[g_ngs++] = (struct gs){.tid = tid[i], .was = was, .cpu = gs_cpu(tid[i])}; }
        struct gs *t = &g_gs[k]; t->seen = 1; int64_t c = gs_cpu(tid[i]); double part = share ? (double)(c - t->cpu) / ns : 0; if (!force) t->cpu = c;
        int first = core[i] == 0 && prio[i] <= GS_LEAD_PRIO, on = nice && first && part < (t->on ? .6 : .5);
        if (on ? was != nice : t->on) setpriority(PRIO_PROCESS, (id_t)tid[i], on ? nice : t->was); else if (!on) t->was = was;
        t->on = on; lead += on;
        int cpus = first && lcpus ? lcpus : all; if (cpus != t->cpus && !gs_place(tid[i], cpus)) t->cpus = cpus;
        if (log && part > .02) LOG("[sched] %d core %d prio %d nice %d %.0f%%%s", tid[i], core[i], prio[i], on ? nice : t->was, 100 * part, first ? " lead" : "");
    }
    for (int k = 0; k < g_ngs;) if (g_gs[k].seen) k++; else g_gs[k] = g_gs[--g_ngs];
    if (nice != said) { said = nice; if (nice || !force) LOG("[sched] DM_LEAD_NICE=%d: %d game threads of Switch core 0 go first", nice, lead); }
}
// DM_AB=<settings;settings;...> (start-up; a setting is NAME=value, several joined by commas): compares live settings in one place of a running game. Turns of 240 frames go through the
// game as it is and each entry, forth and back so that a slow drift (weather, heat) falls on all alike; the first 40 frames of a turn are left out. After every round one line an entry:
// the mean frame time, frames over 1.25 periods, the process's CPU time and the GPU's time a frame
static void ab_tick(int64_t now, int64_t period, int64_t gpu) {
    enum { V = 8, TURN = 240, SKIP = 40 };
    static char spec[512]; static struct { char *name[4], *val[4]; char label[96]; int n; double ms, cpu, gpu; unsigned f, late, turns; } v[V];
    static struct { const char *name; char *base; } b[V * 4]; static int nv = -1, nb, cur, dir = 1, f; static int64_t prev, cpu0;
    if (nv < 0) {
        const char *e = getenv("DM_AB"); nv = 0; if (!e || !*e || strlen(e) >= sizeof spec) return;
        strcpy(spec, e); nv = 1; strcpy(v[0].label, "as it is"); char *s1, *s2;
        for (char *p = strtok_r(spec, ";", &s1); p && nv < V; p = strtok_r(NULL, ";", &s1), nv++) {
            snprintf(v[nv].label, sizeof v[nv].label, "%s", p);
            for (char *q = strtok_r(p, ",", &s2); q && v[nv].n < 4; q = strtok_r(NULL, ",", &s2)) { char *eq = strchr(q, '='); if (!eq) continue; *eq = 0;
                v[nv].name[v[nv].n] = q; v[nv].val[v[nv].n++] = eq + 1; int k = 0; while (k < nb && strcmp(b[k].name, q)) k++;
                if (k == nb) { const char *o = getenv(q); b[nb].name = q; b[nb++].base = o ? strdup(o) : NULL; } } }
    }
    if (nv < 2) return;
    struct timespec c; clock_gettime(CLOCK_PROCESS_CPUTIME_ID, &c); int64_t cpu = c.tv_sec * 1000000000ll + c.tv_nsec;
    if (f > SKIP && prev) { double ms = (double)(now - prev) / 1e6; v[cur].ms += ms; v[cur].cpu += (double)(cpu - cpu0) / 1e6; v[cur].gpu += (double)gpu / 1e6; v[cur].f++; v[cur].late += ms * 1e6 > 1.25 * (double)period; }
    prev = now; cpu0 = cpu; if (++f < TURN) return;
    f = 0; v[cur].turns++;
    if (cur + dir < 0 || cur + dir >= nv) { dir = -dir;
        for (int i = 0; i < nv; i++) if (v[i].f) LOG("[ab] %-40s frame %.2f ms (%.1f fps), late %.1f%%, CPU %.1f ms, GPU %.2f ms a frame (%u turns)", v[i].label, v[i].ms / v[i].f, 1000 * v[i].f / v[i].ms, 100. * v[i].late / v[i].f, v[i].cpu / v[i].f, v[i].gpu / v[i].f, v[i].turns); }
    else cur += dir;
    for (int i = 0; i < nb; i++) if (b[i].base) setenv(b[i].name, b[i].base, 1); else unsetenv(b[i].name);
    for (int i = 0; i < v[cur].n; i++) setenv(v[cur].name[i], v[cur].val[i], 1);
    guest_sched(1);
    clock_gettime(CLOCK_BOOTTIME, &c); LOG("[ab] turn %d %.2f", cur, (double)c.tv_sec + (double)c.tv_nsec / 1e9);
}
