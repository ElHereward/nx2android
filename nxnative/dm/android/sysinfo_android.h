// What the performance overlay tells of the device beside the battery (sysinfo_android.c): sampled every 2 s by front_android.c's temp_watch, only while a level that shows it is on
#pragma once
typedef struct { int gpu_mhz, cpu_mhz, thread, ram, swap, pmem, throttle; } dm_sysinfo;   // -1 not known; thread: the busiest thread's share of one core, percent; ram, swap, pmem: MB; throttle: Android's thermal status, 0 to 6
void dm_sysinfo_sample(int full);    // full: all of it; otherwise the memory in use alone
void dm_sysinfo_get(dm_sysinfo *out);
