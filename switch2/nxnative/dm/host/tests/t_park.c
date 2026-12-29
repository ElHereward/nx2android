// Sleeping on a word instead of a condition variable (hle_thread.c block_out): no wake is lost, a time limit and a wake at the same moment agree with the guest's lock word, a wake of a
// thread that does not sleep costs no kernel call, and a waiter leaves without the host's global lock. Real SVCs on guest threads made by hand.
#include "../hle_thread.c"
#include <assert.h>
#include <unistd.h>
extern _Atomic uint64_t test_park_wakes;
#define NT 8
static _Atomic uint32_t mtx, key; static uint32_t tags[NT]; static _Atomic int ready, stop; static int turn; static long rounds, timeouts;
static uint32_t guest_new(void) {
    thr_t *t = calloc(1, sizeof *t); pthread_cond_init(&t->cv, NULL); pthread_cond_init(&t->pcv, NULL);
    t->started = t->entered = 1; t->prio = 44; t->core = 0; t->mask = 7; t->pt = pthread_self();
    G_lock(); t->handle = h_new(O_THREAD, t); t->id = g_next_id++; t->all = g_all; g_all = t; G_unlock();
    pthread_setspecific(g_keythr, t); return t->handle;
}
static void lock(uint32_t me) {   // the SDK's InternalCriticalSection
    for (;;) { uint32_t v = 0; if (atomic_compare_exchange_strong(&mtx, &v, me)) return;
        if (!(v & WAITERS_BIT) && !atomic_compare_exchange_strong(&mtx, &v, v | WAITERS_BIT)) continue;
        uint64_t r[32] = {v & ~WAITERS_BIT, (uint64_t)&mtx, me}; svc_thread(0x1A, r); if ((atomic_load(&mtx) & ~WAITERS_BIT) == me) return; }
}
static void unlock(uint32_t me) { uint32_t v = me; if (!atomic_compare_exchange_strong(&mtx, &v, 0)) { uint64_t r[32] = {(uint64_t)&mtx}; svc_thread(0x1B, r); } }
static void *ring(void *a) {   // the lock goes round; short time limits meet wakes all the time
    int i = (int)(intptr_t)a; uint32_t me = tags[i] = guest_new(); atomic_fetch_add(&ready, 1); while (atomic_load(&ready) < NT) sched_yield();
    lock(me);
    while (!atomic_load(&stop)) {
        while (turn != i && !atomic_load(&stop)) {
            int64_t ns = i & 1 ? 20000 + 7000 * i : -1; uint64_t r[32] = {(uint64_t)&mtx, (uint64_t)&key, me, (uint64_t)ns}; svc_thread(0x1C, r);
            if (r[0]) { assert(ns > 0 && (int64_t)r[0] == R_TIMEOUT); lock(me); timeouts++; }
            assert((atomic_load(&mtx) & ~WAITERS_BIT) == me);
        }
        turn = (turn + 1) % NT; if (++rounds >= 40000) atomic_store(&stop, 1);
        uint64_t s[32] = {(uint64_t)&key, (uint64_t)-1}; if (atomic_load(&key)) svc_thread(0x1D, s);
    }
    unlock(me); return NULL;
}
static _Atomic uint32_t word; static _Atomic int left_out; static thr_t *sleeper; static int64_t sleeper_r;
static void *sleep_one(void *a) {
    guest_new(); sleeper = cur(); uint64_t r[32] = {(uint64_t)&word, 2, 0, (uint64_t)(intptr_t)a}; svc_thread(0x34, r); sleeper_r = (int64_t)r[0]; atomic_store(&left_out, 1); return NULL;
}
int main(void) {
    alarm(120); setenv("DM_SVC_SPIN", getenv("T_SPIN") ? getenv("T_SPIN") : "0", 1); svc_thread_main_init(); spin_cfg(); assert(g_park_on);
    pthread_t t[NT]; for (int i = 0; i < NT; i++) pthread_create(&t[i], NULL, ring, (void *)(intptr_t)i);
    for (int i = 0; i < NT; i++) pthread_join(t[i], NULL);
    for (int b = 0; b <= WAIT_BUCKETS; b++) assert(!g_wait[b]);
    printf("PASS: %ld rounds, %ld time limits, no lost wake, no waiter left behind\n", rounds, timeouts); assert(timeouts > 0);
    // The woken thread is gone while this one still holds G
    pthread_create(&t[0], NULL, sleep_one, (void *)(intptr_t)-1);
    for (;;) { G_lock(); int in = sleeper && sleeper->wkind == 3 && atomic_load(&sleeper->parked); G_unlock(); if (in) break; usleep(100); }
    uint64_t w0 = atomic_load(&test_park_wakes); G_lock(); wake(sleeper, 0); assert(atomic_load(&test_park_wakes) == w0); assert(g_nwake == 1); pthread_mutex_unlock(&G); park_wake(g_wake[0]);
    pthread_mutex_lock(&G); g_nwake = 0; for (int i = 0; i < 5000 && !atomic_load(&left_out); i++) usleep(1000); assert(atomic_load(&left_out) && !sleeper_r); pthread_mutex_unlock(&G); pthread_join(t[0], NULL);
    puts("PASS: the kernel is called after G is let go, and the woken thread leaves without G");
    // A zero and a far time limit
    uint64_t r[32] = {(uint64_t)&word, 2, 0, 0}; svc_thread(0x34, r); assert((int64_t)r[0] == R_TIMEOUT);
    atomic_store(&left_out, 0); sleeper = NULL; pthread_create(&t[0], NULL, sleep_one, (void *)(intptr_t)INT64_MAX); usleep(50000); assert(!atomic_load(&left_out));
    uint64_t s[32] = {(uint64_t)&word, 0, 0, 1}; svc_thread(0x35, s); pthread_join(t[0], NULL); assert(!sleeper_r);
    puts("PASS: a zero time limit returns at once, the longest one does not end early");
    return 0;
}
