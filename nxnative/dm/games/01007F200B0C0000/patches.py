# Ys VIII: Lacrimosa of DANA (01007F200B0C0000): the rewriter's patches of this game's own builds. dm/tools/patch_nso.py loads every profile's patches.py and applies those of a
# module's NSO build ID; CUTS as described there ("Registered patches"). Patches of Nintendo SDK module builds are in dm/tools/sdk_patches.py
#
# The async job queue: asyncWorkJobThread1 and 2 (main+0x3ecaf8, pinned to cores 1 and 2) wait for one auto-clear event, lock the queue, take its first job, signal the event again when
# jobs are left, and never check that there is a job. The producer (main+0x3e2ef8) signals once a job. When job 2 is queued before the worker woken for job 1 has the lock, both workers
# are awake, the first signals again for job 2, the second takes it, and that signal then wakes a worker for an empty queue: it runs the list head as a job. The window is a thread's
# wake-up time, longer on Android than on the Switch. Crash at main+0x3ecb68 (the list head + 0x30 called as a function) on New Game, 1 of the first 3, AYN Odin 3, 2026-12-17.
# The cuts make an empty queue unlock and wait again. They use the path of a job without a function, which the game never queues (it ended in std::bad_function_call)
#
# The movie player's picture thread (CMoviePlayer::VideoDecoderThreadFunction, main+0x148a0) sleeps for the frame's time less the time its work took, as an unsigned 32-bit count of
# microseconds: work longer than a frame (33 ms) gives a sleep of about 71 minutes. The picture stands still, the movie never ends, and a press to skip it waits for that thread behind a
# black screen. AYN Thor, 2026-12-21: at the end of a movie the output it returns empties the video decoder, about 35 ms, and the Falcom logo stood still in 5 of 5 starts. The cut keeps the
# formula and makes a negative time 0
CUTS = {
  # 1.05 (v1) main
  'f7c4835fd8ae9d1001e3910bbc981dce': [
    (0x3ecb50, '151f40f9' 'a01a40f9' '200100b4', '15a343a9' '480100b4' 'a01a40f9',
     'job queue: ldr x21, [x24, #0x38]; ldr x0, [x21, #0x30]; cbz x0 -> ldp x21, x8 (the job count), [x24, #0x38]; cbz x8, main+0x3ecb7c; ldr x0, [x21, #0x30]'),
    (0x3ecb80, '06000014', '21000014', 'job queue: an empty queue goes to the unlock at main+0x3ecc04'),
    (0x3ecc10, '000200b4', '80f9ffb4', 'job queue: no job after the unlock: back to the wait at main+0x3ecb40, not std::bad_function_call'),
    (0x14924, '28fd488b' '0957171b' '880ec89a' '08a5171b' '007db79b', '880ec99a' '0957171b' '08a5171b' '087da80a' '007db79b',
     'movie picture thread: add x8, x9, x8, lsr #63 (0 for a tick frequency); sdiv x8, x20, x8 -> sdiv x8, x20, x9; bic w8, w8, w8, asr #31 before the umull: no sleep when the frame is late'),
  ],
}
