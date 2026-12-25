# GRANDIA (HD Collection, 0100E0600BBC8001): code patches of this game's own builds (CUTS: dm/tools/patch_nso.py "Registered patches"; a 32-bit module: dm/tools/arm32_thumb.py cut)
CUTS = {
  # GRANDIA 1.01.19 main: at most one frame in two came at times. The game thread hands a frame over, waits until the main thread has taken it (DrawSync, main+0x23a530) and then for the
  # next step of the main thread's frame counter (VSync, main+0x23a558). The main thread (main+0x2683d8) takes the frame, clears its slot, calls the game's vsync callback and only then
  # raises the counter. Both threads spin. A game thread that reads the counter in that gap goes on at once and has its next frame ready for the next step; one that reads it after that
  # waits a whole step more, and the game, which steps once per frame, runs at half its speed. On the Switch the callback leaves time enough. On the AYN Thor the title menu ran at 30 to
  # 40 fps, both threads only waiting (97 % of the game thread's samples in the two loops), and at up to 60 with the game thread moved to the fastest core.
  # The patch widens the gap to about 0.15 ms, which the main thread would have spent in its frame limiter: r7, free here, counts 0x40000 down after the callback. The two calls it
  # replaces go to empty functions (bx lr). Title menu on the Thor: 59 to 60 fps. A sixteenth of that wait was not enough (37 to 48 fps).
  'cb4964f21cd34f6dbf23dd88b4eafde4': [
    (0x269048, '8bc3ffeb', '0177a0e3', 'bl 0x259e7c (empty) → mov r7,#0x40000'),
    (0x26905c, '0000000a30ff2fe185c3ffeb', '30ff2f11017057e2fdffff1a', 'beq 0x269064; blx r0; bl 0x259e80 (empty) → blxne r0; subs r7,r7,#1; bne back to the subs'),
  ],
}
