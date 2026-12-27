// The performance overlay's readings of the device from files an app may read. A phone that keeps one of them from apps (SELinux) leaves its value out of the overlay; the first full sample says in the log which are there
#include "sysinfo_android.h"
#include "dm.h"
#include <dirent.h>
#include <dlfcn.h>
#include <pthread.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>
static pthread_mutex_t g_mu = PTHREAD_MUTEX_INITIALIZER;
static dm_sysinfo g_info = {-1, -1, -1, -1, -1, -1, -1};
static int slurp(const char *path, char *buf, size_t n) { FILE *f = fopen(path, "re"); if (!f) return 0; size_t k = fread(buf, 1, n - 1, f); fclose(f); buf[k] = 0; return k > 0; }
static long num(const char *path) { char b[64]; return slurp(path, b, sizeof b) ? strtol(b, NULL, 10) : -1; }
static long kb_of(const char *s, const char *key) { const char *p = strstr(s, key); return p ? strtol(p + strlen(key), NULL, 10) : -1; }
static int gpu_mhz(void) {   // Adreno's current clock, Hz or MHz by the file
    static const char *const P[] = {"/sys/class/kgsl/kgsl-3d0/gpuclk", "/sys/class/kgsl/kgsl-3d0/devfreq/cur_freq", "/sys/class/kgsl/kgsl-3d0/clock_mhz", "/sys/kernel/gpu/gpu_clock"};
    static int which = -1, tries; if (which < 0 && tries >= 3) return -1;   // many phones keep all of them from apps: each try there is a line in the system log
    if (which < 0) tries++;
    for (int i = which < 0 ? 0 : which; i < (int)(sizeof P / sizeof *P); i++) { long v = num(P[i]); if (v > 0) { which = i; return (int)(v > 1000000 ? v / 1000000 : v > 100000 ? v / 1000 : v); } if (which >= 0) break; }
    return -1;
}
static int cpu_mhz(void) {   // the fastest core's now
    static int cores; if (!cores) { long n = sysconf(_SC_NPROCESSORS_CONF); cores = n < 1 ? 1 : n > 32 ? 32 : (int)n; }
    long hi = -1; for (int i = 0; i < cores; i++) { char p[80]; snprintf(p, sizeof p, "/sys/devices/system/cpu/cpu%d/cpufreq/scaling_cur_freq", i); long v = num(p); if (v > hi) hi = v; }
    return hi > 0 ? (int)(hi / 1000) : -1;
}
static int busiest_thread(void) {   // the process's own threads: an app may not read the load of the cores (/proc/stat), but a thread at 100 % is what holds a game back
    enum { N = 1024 }; static struct { int tid; unsigned long t; } was[N], now[N]; static int nw; static int64_t t0;
    DIR *d = opendir("/proc/self/task"); if (!d) return -1;
    struct timespec ts; clock_gettime(CLOCK_MONOTONIC, &ts); int64_t t = (int64_t)ts.tv_sec * 1000000000 + ts.tv_nsec; int n = 0; unsigned long hi = 0;
    for (struct dirent *e; n < N && (e = readdir(d));) {
        int tid = atoi(e->d_name); if (tid <= 0) continue;
        char p[64], b[512]; snprintf(p, sizeof p, "/proc/self/task/%d/stat", tid); if (!slurp(p, b, sizeof b)) continue;
        const char *s = strrchr(b, ')'); unsigned long u = 0, k = 0; if (!s || sscanf(s + 1, " %*c %*d %*d %*d %*d %*d %*u %*u %*u %*u %*u %lu %lu", &u, &k) != 2) continue;
        now[n].tid = tid; now[n].t = u + k;
        for (int i = 0; i < nw; i++) if (was[(n + i) % nw].tid == tid) { unsigned long o = was[(n + i) % nw].t; if (u + k > o && u + k - o > hi) hi = u + k - o; break; }   // (the list keeps its order: the first look finds it)
        n++;
    }
    closedir(d); double span = (double)(t - t0) / 1e9; int have = nw > 0 && span > 0.5 && span < 10; memcpy(was, now, (size_t)n * sizeof *was); nw = n; t0 = t;
    int pct = (int)((double)hi / (double)sysconf(_SC_CLK_TCK) / span * 100 + 0.5); return !have ? -1 : pct > 100 ? 100 : pct;
}
static int throttle(void) {   // AThermal (Android 11): 0 none .. 6 shutdown
    static int (*status)(void *); static void *mgr; static int init;
    if (!init) { init = 1; void *l = dlopen("libandroid.so", RTLD_NOW); void *(*acquire)(void) = l ? (void *(*)(void))dlsym(l, "AThermal_acquireManager") : NULL;
        status = l ? (int (*)(void *))dlsym(l, "AThermal_getCurrentThermalStatus") : NULL; mgr = acquire && status ? acquire() : NULL; }
    return mgr ? status(mgr) : -1;
}
void dm_sysinfo_sample(int full) {
    dm_sysinfo s = {-1, -1, -1, -1, -1, -1, -1}; char b[4096];
    if (slurp("/proc/meminfo", b, sizeof b)) {
        long all = kb_of(b, "MemTotal:"), av = kb_of(b, "MemAvailable:"), st = kb_of(b, "SwapTotal:"), sf = kb_of(b, "SwapFree:");
        if (all > 0 && av >= 0) s.ram = (int)((all - av) >> 10);
        if (st > 0 && sf >= 0) s.swap = (int)((st - sf) >> 10);
    }
    if (full) {
        if (slurp("/proc/self/status", b, sizeof b)) { long k = kb_of(b, "VmRSS:"); if (k > 0) s.pmem = (int)(k >> 10); }
        s.gpu_mhz = gpu_mhz(); s.cpu_mhz = cpu_mhz(); s.thread = busiest_thread(); s.throttle = throttle();
        static int said; if (!said) { said = 1; LOG("[perf] overlay readings: GPU clock %s, CPU clock %s, memory %s, thermal status %s", s.gpu_mhz > 0 ? "yes" : "no", s.cpu_mhz > 0 ? "yes" : "no", s.ram >= 0 ? "yes" : "no", s.throttle >= 0 ? "yes" : "no"); }
    }
    pthread_mutex_lock(&g_mu); g_info = s; pthread_mutex_unlock(&g_mu);
}
void dm_sysinfo_get(dm_sysinfo *out) { pthread_mutex_lock(&g_mu); *out = g_info; pthread_mutex_unlock(&g_mu); }
