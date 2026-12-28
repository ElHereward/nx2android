# Handover

For the agent that takes over this fork. State of 2026-12-28, `dev` at 6156c614 plus this file. It says what the last stretch of work did, what is left, and where to look; it is not a second rule book.

Read in this order:

1. [AGENTS.md](../AGENTS.md): the rules. They hold in every session.
2. `CLAUDE.local.md` at the root, if the checkout has one (git-ignored): the owner's devices, what is installed on them, folders and tools. What is private stands only there, because this repository is public.
3. This file.
4. [FORK_STATUS.md](FORK_STATUS.md): every port and core change with what it was tested on, the pull requests, the open points and the lessons.
5. [ARCHITECTURE.md](ARCHITECTURE.md) before a change to the code, and the skills in `.claude/skills/` before a port or a hunt on a device.

## Where things stand

- `dev` is clean and pushed to `origin`. On 2026-12-27 all its tests passed on macOS (about 1,120, some skipped).
- Nothing is half done in a branch. `git branch --no-merged dev` lists many: `pr/*` are the pull requests to the original project, `worse/*` the native 32-bit way kept on purpose, `test/*` and `wip/*` are never merged, `feat/slow-cores` and `perf/yield-timed-polls` showed no gain. `dev` holds what they were made for. Delete none.
- The worktrees of `feat/mac-app`, of `docs/render-scale-design` and of the Turnip driver are left alone unless the owner says otherwise.

## Done from 2026-12-26 to 2026-12-28

| Work | Commit | Seen on a device |
|---|---|---|
| 3D resolution (100 / 85 / 75 / 60 %) for every NVN game | 1e8b684c | HARVESTELLA at 60 %, the field; the saving not measured |
| Shaders prepared before play, by default for new ports that can | dca70a7f | see FORK_STATUS.md |
| Doodle Games Bundle, and `--program N` for the games of one program as apps of their own | b85c13bb, ee863ddc | both games up to their first pages |
| Three power switches (skip unused buffers, one-step output, sleep while waiting) and the pause menu's Power tab | b168409b, 9b3e1354, dd0c6691, c306e050 | they work; the watts are not measured |
| The same switches in the Mac app | fb6eccf4 | not a device matter |
| Performance overlay as MangoHud makes it, then with levels of detail, its font and more readings | d96aabac, 7a4199ba | every level, up to HARVESTELLA's title, while charging |
| Doodle Games Bundle holds 30 fps when 30 is chosen | 10ad1110 | 33.3 ms a frame at 30 and 16.7 ms at 60, in both games' menus |
| 42 pull requests to the original project (928-969), 8 closed that had no failing case to show | | see below |

## To do

Best first. **Ask** marks what needs the owner's yes before you begin.

1. **Two pull requests lack the 30 fps fix.** `pr/doodle-games-bundle` (967) and `pr/profile-apps` (968, on top of it) have the profile without `fps_ceiling 30`, so their Frame rate choice does nothing. Bring over 10ad1110: the `fps_ceiling` row of `game.tsv` and the corrected frame rate notes in `android.tsv` and the game's page. **Ask** before pushing to an open pull request.
2. **The overlay is not seen in these cases:** a 3D scene; on battery, where power, time left and energy per frame appear; the Full level on another device than the Odin 2 Mini (which readings a device gives is in `log.txt`, `[perf] overlay readings`; the Odin 2 Mini keeps the GPU clock from apps).
3. **Doodle God and Doodle Mafia at 30 fps in play:** only the logo film was compared with 60. If the game runs slower, the ceiling is wrong for it and the choice must go.
4. **The power switches have no measured gain.** They stay off by default until one is shown (Sleep while waiting is on in FINAL FANTASY VI by its profile). It needs runs on battery in one scene, the `[perf] power` lines in `log.txt`, switch on against off. **Ask:** the owner put battery measurements off.
5. **Apps built before a core change** get it with `python -m porter host --package <app> --device <serial>`, which keeps saves and settings. It refuses when the profile or the rewriter changed; then the game is ported again. Both Doodle apps are such a case since 10ad1110. `CLAUDE.local.md` says which app has which build. **Ask** before every install.
6. **Not offered to the original project yet:** the overlay with levels, the power switches with their tab. **Ask** whether to. The Mac app and the owner's own defaults stay here.
7. **Pull request 901** (a folder of more than 2,048 files under a mod) still needs a run on a device; the unit test's before and after are posted.
8. The older open points are in FORK_STATUS.md, Open.

## Pull requests

70 are open on 2026-12-28, none with a conflict. On 928-969 there is no review yet. On 853, 856, 864, 867, 870, 872, 873, 879, 890, 894 and 901 the review "changes requested" is from 2026-12-23 and was answered after it; the next word is the maintainer's. 21 show a red macOS check: the job got no machine at GitHub, it is not the code. The order of the stacked ones, how to rebase a profile and what the maintainer asks for are in FORK_STATUS.md, Pull requests.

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
