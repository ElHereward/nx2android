// A futex for hosts without one (hle_thread.c park_sleep / park_wake under DM_TEST_PARK), so the thread tests run the way Android waits
#include <pthread.h>
#include <stdatomic.h>
#include <stdint.h>
#include <time.h>
uint64_t now_ns(void);
_Atomic uint64_t test_park_wakes;
static pthread_mutex_t m = PTHREAD_MUTEX_INITIALIZER; static pthread_cond_t c = PTHREAD_COND_INITIALIZER;
void park_sleep(_Atomic uint32_t *w, uint64_t deadline) {
    pthread_mutex_lock(&m);
    if (atomic_load(w) == 1) {
        if (!deadline) pthread_cond_wait(&c, &m);
        else { uint64_t n = now_ns(), left = deadline > n ? deadline - n : 0; struct timespec t; clock_gettime(CLOCK_REALTIME, &t);
               t.tv_sec += (time_t)(left / 1000000000); t.tv_nsec += (long)(left % 1000000000); if (t.tv_nsec >= 1000000000) { t.tv_sec++; t.tv_nsec -= 1000000000; }
               if (left) pthread_cond_timedwait(&c, &m, &t); }
    }
    pthread_mutex_unlock(&m);
}
void park_wake(_Atomic uint32_t *w) { (void)w; atomic_fetch_add(&test_park_wakes, 1); pthread_mutex_lock(&m); pthread_cond_broadcast(&c); pthread_mutex_unlock(&m); }
