# Handover

For the agent that takes over this fork. State of 2026-12-30, `dev` with Fire Emblem Fortune's Weave merged. It says what the last stretch of work did, what is left, and where to look; it is not a second rule book.

Read in this order:

1. [AGENTS.md](../AGENTS.md): the rules. They hold in every session.
2. `CLAUDE.local.md` at the root, if the checkout has one (git-ignored): the owner's devices, what is installed on them, folders and tools. What is private stands only there, because this repository is public.
3. This file.
4. [FORK_STATUS.md](FORK_STATUS.md): every port and core change with what it was tested on, the pull requests, the open points and the lessons.
5. [ARCHITECTURE.md](ARCHITECTURE.md) before a change to the code, and the skills in `.claude/skills/` before a port or a hunt on a device.

## Where things stand

- `dev` is clean; `git status -sb` says whether it is pushed. On 2026-12-27 all its tests passed on macOS (about 1,120, some skipped).
- **Three branches wait and are not in `dev`:** `fix/aoc-list-once` and `fix/short-sleep` (finished), `fix/movie-second-stream` (unfinished). See To do, 1. They were made on the owner's Mac and are on GitHub only if someone pushed them since (`git branch -r`).
- `git branch --no-merged dev` lists many more: `pr/*` are the pull requests to the original project, `worse/*` the native 32-bit way kept on purpose, `test/*` and `wip/*` are never merged, `feat/slow-cores` and `perf/yield-timed-polls` showed no gain. `dev` holds what they were made for. Delete none.
- **Switch 2:** `wip/switch2-base` keeps the history of the engine in `switch2/`. Work on the engine goes on in `switch2/` on `dev`, not there. `feat/switch2-core` is the try to merge both engines, given up; `wip/switch2-*` stay.
- The worktrees of `feat/mac-app`, of `docs/render-scale-design` and of the Turnip driver are left alone unless the owner says otherwise.

## Done from 2026-12-26 to 2026-12-30

| Work | Commit | Seen on a device |
|---|---|---|
| 3D resolution (100 / 85 / 75 / 60 %) for every NVN game | 1e8b684c | HARVESTELLA at 60 %, the field; the saving not measured |
| Shaders prepared before play, by default for new ports that can | dca70a7f | see FORK_STATUS.md |
| Doodle Games Bundle, and `--program N` for the games of one program as apps of their own | b85c13bb, ee863ddc | both games up to their first pages |
| Three power switches (skip unused buffers, one-step output, sleep while waiting) and the pause menu's Power tab | b168409b, 9b3e1354, dd0c6691, c306e050 | they work; the watts are not measured |
| The same switches in the Mac app | fb6eccf4 | not a device matter |
| Performance overlay as MangoHud makes it, then with levels of detail, its font and more readings | d96aabac, 7a4199ba | every level, up to HARVESTELLA's title, while charging |
| Doodle Games Bundle holds 30 fps when 30 is chosen | 10ad1110 | 33.3 ms a frame at 30 and 16.7 ms at 60, in both games' menus; in pull requests 967 and 968 since 2026-12-28 |
| Switch 2 games: engine in `switch2/`, porter and both apps; Pokémon Pokopia | merge of `feat/switch2-games` | Odin 2 Mini: the beginning at 60 fps; what is open stands in FORK_STATUS.md, Open |
| Switch 2 games: fewer barriers around compute work, cheaper waits and sleeps; Pokémon Pokopia uses them | `perf/compute-barriers`, `perf/short-sleep-switch2`, `perf/pokopia-power` | Odin 2 Mini: 5.3 W at 60 fps in the first cave, picture and recorded sound right; a session of an hour not played (FORK_STATUS.md, Open) |
| Switch 2 games: shader rewrites from Recompia, the pause menu upright with direct output; the fork under GPL-3.0 | `perf/recompia-shaders`, `fix/overlay-turn-switch2`, `chore/license-gpl3` | Odin 2 Mini: about 7 % less GPU time outdoors in Pokopia, the menu upright |
| Switch 2 games: threads off the little cores, one more shader rewrite, lent command memory comes back | `perf/lead-threads`, `perf/shader-texture-scale`, `fix/lent-command-memory` | Odin 2 Mini: Pokopia outdoors 58 to 59 fps instead of 53 to 55, picture and recorded sound right |
| Switch 2 games: x18 stays in the register on Android | `perf/x18-direct` | Odin 2 Mini: Pokopia outdoors 286 to 289 % CPU instead of 296 to 299 %, picture and recorded sound right |
| Switch 2 games: cheaper thread wakes | `perf/thread-wake` | Thor: 4.7 % less CPU time in Pokopia outdoors, picture and recorded sound right; the power not measured |
| Fire Emblem Fortune's Weave (Switch 2), with a temporal upscaler, fewer barriers, prepared shader variants, films and the frame rate choice in the engine | `feat/fortunes-weave-android` and the nine branches merged before it | Thor: a new game through the training battle at 30 fps, 60 reached on the first map |
| Switch 2 games: Fire Emblem's missing lights, light culling 15.5 -> 0.86 ms, 3D resolution changed without a long hold, AMD FSR 1 | `fix/switch2-warp-propagation`, `perf/switch2-warp-votes`, `fix/fortunes-weave-lighting`, `perf/switch2-res-switch-ahead`, `feat/switch2-dlss-res-scale`, `feat/switch2-fsr`, `fix/switch2-pool-whole` | Thor: the first dungeon at 30 fps, Pokopia outdoors at 60, recorded sound right |
| Switch 2 games: characters no longer glow (texture tables with several source buffers), 2 GB of textures on 12 GB devices, more shaders prepared | `fix/switch2-table-sources`, `fix/switch2-half-dispatches`, `fix/switch2-texture-budget`, `fix/switch2-program-prep-limit`, `perf/fortunesweave-more-programs` | Odin 2 Mini: a dungeon of Fire Emblem Fortune's Weave with fights, the picture right; the stutter of first effects after the new preparation is not checked |
| No on-screen gamepad any more, in both engines: no buttons, sticks, layout editor or themes; the menu button, the pause menu and the game's own touch stay | `feat/no-screen-gamepad` | Odin 2 Mini: Pokopia walked outdoors at 60 fps with a controller; dragging the menu button, touch in a game and the external display not tried |
| Switch 2 games: a lighter replay thread, 6 GB of textures and a 2 GB shader cache as limits, soft textures and two more power switches; half precision tried and dropped | `perf/switch2-replay-lookups`, `fix/switch2-texture-budget-room`, `fix/switch2-cache-renew`, `feat/switch2-soft-textures`, `feat/switch2-power-switches`, `fix/switch2-soft-textures-image-flag` | Odin 2 Mini: Fire Emblem's city, standing, replay 27.3 -> about 24 ms a frame; no fight, no long session |
| Switch 2 games: buffer textures read as 2D ones hold the game's data; Pokopia's particle effects end | `fix/switch2-buffer-images` | Odin 2 Mini: 5 to 6 dispatches a frame outdoors instead of a growing number; no long session, one crash while loading not explained (FORK_STATUS.md, Open) |
| The overlay's watts no longer lag, and the pause menu sets how often its figures change; both engines | `fix/overlay-power-lag`, `feat/overlay-update-interval` | Odin 2 Mini: the row in Pokopia's pause menu; five Switch games started with it; the watts on battery not seen |
| 60 fps by a speed mod, chosen in the pause menu; Animal Crossing has it | `feat/fps60-mod`, `perf/acnh-60fps` | Thor: 60 fps round the island, speed, picture and recorded sound right; no tools, talks or indoors at 60 |
| 42 pull requests to the original project (928-969), 8 closed that had no failing case to show | | see below |
| The shader preparation's panel before a game's first frame | 30c24aee | PowerWash Simulator, Monster Hunter Rise |

## To do

Best first. **Ask** marks what needs the owner's yes before you begin.

1. **Five fixes found in nxnative and the original project on 2026-12-28.** The owner stopped the work on them that day: **ask** before you go on. What each one is about stands in FORK_STATUS.md, Check of the original projects. All were found by reading; no game here is known to fail by them, and none has run on a device or been built for Android.

| Fix | Branch | State |
|---|---|---|
| DLC list read once when several threads ask (nxnative 685b7007) | `fix/aoc-list-once`, 79f96c4f | done; `tests/test_aoc_list_once.py` fails on the old code |
| SleepThread of 20 us sleeps (from 7ce52bbc, only this part) | `fix/short-sleep`, 8a17ac49 | done; `tests/test_short_sleep.py` fails on the old code |
| A film decoder used again after Stop (b57cc4ed, 289df28a) | `fix/movie-second-stream`, 9aec4e1f | code written, **not compiled, no test** |
| SyncWait on a fence recorded but not submitted (94043e4b) | none | not begun |
| No black clear when the picture covers the screen (the original's pull request 911) | none | not begun |

   - **Film decoder, left to do:** compile it, and write a test that runs the real `md_reset`, Stop, Reset, Configure and SendInputBufferForDecode with a stubbed codec: a second film gets its own size after Stop; Configure without a size leaves it to the key frame; Configure holds `dmu` while it touches the H.264 decoder; a packet sent after Stop is not decoded and its index comes back once. On a device: a game that plays two films in a row.
   - **Fence, how to do it here:** nxnative's patch does not fit as it is. Mark the sync in `nvnCommandBufferFenceSync` (hle_nvn.c) as recorded, a new value of `sync_t.fenced` (nvn_obj.h), only when its magic is intact. `sync_replay_fence` then sets it as before, but must store `fence` first and `fenced` with release, and SyncWait must read it with acquire. SyncWait on a recorded sync: with replay on the game's thread answer FAILED, since a submit would have fenced it. With `DM_NVN_ASYNC` it may be submitted and not replayed yet: wait with `nvn_jobs_wait_queued` first, answer TIMEOUT_EXPIRED if that runs out (-1) and FAILED only if the queue is empty and it is still recorded. Leave the never-fenced case and `DM_NVN_UNFENCED_SIGNALLED` alone. It changes when games wait, so check the frame rate of a game with `DM_NVN_ASYNC=1` on a device (FINAL FANTASY Resonance once aborted here on a TIMEOUT).
   - **Clear, how to do it here:** in `present_window` (gfx_vk_present.c), the blit path: skip `vkCmdClearColorImage` and the transfer barrier after it when `dx <= 0 && dy <= 0 && dx + dw >= width && dy + dh >= height` of `g_sext`. Keep both for every other picture (letterbox). Look at a 16:9 and a letterboxed picture on a device; the gain is not measured anywhere.
   - **At the end:** all tests, `porter host` or a build for Android, then merge each branch into `dev` with `--no-ff`, and note them in FORK_STATUS.md (Core changes) and here.
2. **Less CPU time in Pokémon Pokopia, what is left.** The cheaper thread wakes are done and in `dev`; starting fewer workers was tried and brought nothing (FORK_STATUS.md, Core changes). The owner wants gains of 2 to 5 % collected too, as long as they are measured. Shares below: outdoors, Odin 2 Mini, 8 s of simpleperf from before `perf/x18-direct` and the new wakes. The profile, its scripts and the host's symbols are on the owner's Mac (`CLAUDE.local.md`).
   - **The replay thread**, 20.7 %: `draw_idx` 14.8 %, of it `prepare_draw` 13.0 % (2.8 % itself), `stage_set` 5.4 %, `tex_desc_for` 2.7 %, `vk_tex_view_as` 1.9 %; Turnip under it 5.0 %. These overlap; they do not add up. **Counted on 2026-12-29** (Thor, outdoors, `DM_AB=DM_VK_SET_PROFILE=1`, no new build needed): 3,000 draws and 8.4 ms of replay a frame. Of about 5,990 descriptor sets asked for, 5,240 (88 %) come from the memo of the stage's last draw. About 735 are collected again (1.6 ms), and 385 of those turn out to be a set this submission already has. **Where the gain is:** a second memo by shader and binding generations, so that these 385 are not collected (at most 2 % of the CPU time), and the pipeline key built anew for each draw (`prepare_draw` itself 2.8 %). Small ones: `crumb_draw` 0.3 %, thread-local lookups 0.3 %. Expect 2 to 3 % together, 4 % at best; the picture must be compared.
   - **The game's sound thread** (`KTSL2_Re`, 6.8 %): a filter (`main+0x120ec20`, 0.6 %) and an FFT (`main+0x1239140`, 0.5 %) are scalar code; vector versions could save a part of that. The sound must be compared sample by sample.
   - **The Switch engine** has nearly the same thread code as Switch 2 games had: bring the new wakes there only after a measurement in a game with many threads.
   - **Test:** the same spot in turn; `DM_AB` switches live settings in the running game and is much steadier than whole runs, which differ by 5 % among themselves.
3. **The overlay is not seen in these cases:** a 3D scene; on battery, where power, time left and energy per frame appear; the Full level on another device than the Odin 2 Mini (which readings a device gives is in `log.txt`, `[perf] overlay readings`; the Odin 2 Mini keeps the GPU clock from apps).
4. **Doodle God and Doodle Mafia at 30 fps in play:** only the logo film was compared with 60. If the game runs slower, the ceiling is wrong for it and the choice must go.
5. **The power switches have no measured gain.** They stay off by default until one is shown (Sleep while waiting is on in FINAL FANTASY VI by its profile). It needs runs on battery in one scene, the `[perf] power` lines in `log.txt`, switch on against off. **Ask:** the owner put battery measurements off.
6. **Apps built before a core change** get it with `python -m porter host --package <app> --device <serial>`, which keeps saves and settings. It refuses when the profile or the rewriter changed; then the game is ported again. Both Doodle apps are such a case since 10ad1110. `CLAUDE.local.md` says which app has which build. **Ask** before every install.
7. **Not offered to the original project yet:** the overlay with levels, the power switches with their tab. **Ask** whether to. The Mac app and the owner's own defaults stay here.
8. The older open points are in FORK_STATUS.md, Open.

## Pull requests

47 are open on 2026-12-30. The maintainer reviewed them that day, and all changes he asked for are made, pushed and answered; the next word is his. What is promised, what waits for what and what only a device can show stands in FORK_STATUS.md, Pull requests. Two finished follow-ups wait for the owner's yes to a pull request: `fix/fps60-with-choice` and `fix/launch-lang-default`. On 2026-12-31 he asked for a decoder without GPL code in 942 (and 969 after it): done, 942 pushed and answered the same day, 969 not pushed yet (FORK_STATUS.md, 942 and 969). The sync folder of 846 holds loose files now (pushed and answered, in `dev` too with that pull request's corrections; not run on a device). **The other corrections are not in `dev` yet**: the owner decides how they get there. A macOS check that ends as cancelled after about 20 minutes got no machine at GitHub.

Pushing, opening, closing, commenting and releasing are the owner's to decide, each time.

## What cost time, so that it does not again

- **A setting that exists is not a setting that works.** `DM_FPS_CHOICE=1` shows the 30 / 60 row but holds nothing without a ceiling, a limit row or a frame step. Look at the overlay, or measure: `dumpsys SurfaceFlinger --latency "<layer>"` gives the time of every frame shown.
- **`porter host` after a profile change:** to put today's core under an app whose profile changed, build from a temporary worktree at the last commit before the change, and set the new key in the app's `env.txt` where one exists (`DM_FPS_CEILING=30`). Remove the worktree afterwards.
- **An older `settings.txt` stays valid.** Lines from before the overlay's levels (`fps_rows`, `fps_layout`) are ignored; `fps=1` alone shows Compact.
- **`*.bin` is git-ignored in `nxnative/dm`.** A new embedded file needs an exception, as `android/hud_font.bin` has; the build works without it on your machine and fails on every other.
- **`grep RED` in a log** also finds SHARED and unbuffered: use `grep -F '[RED]'`. Compare with the run before (`log.prev.txt`): Animal Crossing writes 20 such lines at its title that were there before.
- **The live save is in the app's own storage** and cannot be pulled from a release build. Only the pause menu's Export save copies it. An install over the app keeps it, an uninstall does not.
- **Other agents share the devices.** Ask them before an install, look at what is in the foreground, close the game and say when you are done.
- **The tests take about a minute** when the modules are split over four processes, and more than two and a half in one.
