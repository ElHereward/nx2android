# BLUE REFLECTION Quartet, Second Light (0100DBD024EF6002): the rewriter's patches of this game's own builds. dm/tools/patch_nso.py loads every profile's patches.py and applies those of a
# module's NSO build ID; CUTS as described there ("Registered patches")
CUTS = {
  # Second Light 1.0.0 (v0) main
  '2ac874a6be817af41031592fdf9de16d': [
    # Render target race at the start. The renderer keeps its targets in a table, two of them twice: slots 2 and 3 for the plain mode, 6 and 5 for the one with the higher internal
    # resolution, made only while that mode is on. One thread applies a change of the mode and makes the targets again a moment later; a drawing thread that asks in between
    # for the target of the new mode gets an empty slot, and its callers read the view at +0x58 without a check. Second Light crashed so at the change to its title in one of the
    # first two starts (main+0x3bfe2c, x0 = 0). The two getters now give the plain target, which is always made, while the other one is missing. The four programs of the
    # collection share this code. tst, ldr table, mov, mov, csel, ldr [table, slot] → ldr table, ldr plain, ldr other, cmp other, ccmp mode, csel
    (0xa28d88, '1f000072087d46f9090380520a0580524911899a006969f8', '087d46f9090d40f90a1540f95f0100f10418407a20018a9a', 'getter of slots 3 / 5: the plain target while the other is not made'),
    (0xa28dfc, '1f000072087d46f9090280520a0680524911899a006969f8', '087d46f9090940f90a1940f95f0100f10418407a20018a9a', 'getter of slots 2 / 6: the plain target while the other is not made'),
  ],
}
