# Status of this fork

What the `dev` branch holds beyond the original project (shirai91/nx2android, `main` at f600f8e, version 0.5.0), for whoever works on it next. The rules are in [AGENTS.md](../AGENTS.md). State of 2026-12-22; check a detail against the code before you rely on it, and update this file with your change.

## Ports made or finished here

Each game's `android.tsv` header is its porting log, and its page is for players. "Not played" is what nobody has checked yet. Docked mode was not played either, except in GTA: Vice City; for a game marked "see its log" only the log says what was tried.

| Game | Title ID | Tested on | Not played, notes |
|---|---|---|---|
| Atelier Sophie DX | 0100D8701421C000 | Thor | battles, gathering, walking in the town. English: the game has no German |
| Atelier Yumia | 0100544020572000 | Odin 3, Thor | Thor tuning: see Lessons |
| Dōkyūsei: Bangin' Summer - Home Edition | 01008DB0202DA000 | Thor | the story past the first choice, ending movies, extras. English. OpenGL ES. 30 / 60 fps choice |
| FINAL FANTASY VI | 0100AA001415E000 | Odin 3 | anything after the first streets of Narshe; the Thor. 30 / 60 fps choice |
| FINAL FANTASY X/X-2 HD Remaster (2 DLC) | 0100BC300CB48000 | Thor | saving and loading, battles, FFX-2, Eternal Calm, Last Mission. 30 fps, the game asks for it. The data pack is 29 GB |
| Final Fantasy Resonance (1.0.2) | 0100606026F12000 | Thor; Odin 3 only started | later parts, DLC items. 30 / 60 fps choice. The profile existed, the update is new |
| GTA: Vice City – The Definitive Edition | 0100182014022000 | Odin 3 | see its log |
| HARVESTELLA | 0100521017B2A000 | Odin 3, Thor, Odin 2 Mini | see its log |
| LUNAR: Silver Star Story (Remastered Collection) | 0100DCD01E9EE001 | Thor | towns, battles, the overworld. Port with `--program 1`. 60 fps only: it steps per frame |
| LUNAR 2: Eternal Blue (Remastered Collection) | 0100DCD01E9EE002 | Thor | battles, the overworld. Port with `--program 2`. 60 fps only, taken over from the first game |
| Minecraft (1.26.45) | 0100D71004694000 | Thor | Nether, End, big worlds, split screen, local play with a second console. Offline only |
| Muv-Luv REMASTERED | 0100F3F01D6EE000 | Thor | later story, choices, extras beyond the CG gallery. English. Not a Unity game. Needs `DM_MOVIE_ASYNC=1` for a smooth opening |
| Perky Little Things | 01005CD012DC0000 | Odin 3 | handheld only (`DM_OPMODE_LOCK`) |
| Phoenix Wright: Ace Attorney Trilogy (1.1.0) | 0100CB000A142000 | Thor | past the first case's lobby, the other cases. 60 fps only: it steps per frame |
| Picross S+ (1.0.1, 8 DLC) | 0100D7B01AE58000 | Odin 3 | Mega, Clip and Color Picross, big puzzles; the Thor. 60 fps, no 30 fps choice. The profile existed, the device test is new |
| PowerWash Simulator (1.11.0, 3 DLC) | 0100926016012000 | Thor | later jobs, the DLC, online play. 30 / 60 fps choice |
| Rune Factory: Guardians of Azuma (1.1.4, 6 DLC) | 01003AF0200B0000 | Thor | a save slot (none that early), battles, farming, a night's sleep of the device. 30 / 60 fps choice. The profile existed; the fork's changes: no `DM_GPU_TURBO`, `tex_dyn_slots`, `alias_writable` |
| Rune Factory 4 Special | 010051D00E3A4000 | Thor; Odin 3 only started | town, dungeons, DLC. The first 32-bit game. The first start without a save waits for a confirmation: that is the game |
| Tales of Berseria Remastered (Western) | 0100C2801F22C000 | Odin 3, Thor, Odin 2 Mini | battles, anything past the first field. The Asia release (01003FD01F22E000) is another profile |
| Urban Jungle | 0100304027592000 | Thor; Odin 3 only started | from the middle of chapter 2 on, the DLC's story, creative mode |
| Wife Quest | 010082D014B98000 | Thor; Odin 3 only started | bosses, later areas |
| Ys VIII: Lacrimosa of DANA | 01007F200B0C0000 | Odin 3, Thor | the boss on the ship (Thor), anything past the first beach. English: the game has no German |

Odin 3 = AYN Odin 3 (Adreno 830, Android 15), Thor = AYN Thor (Adreno 740, Android 13). Hades (0100535012974000) and fixes for Mega Man 11 and Atelier Ryza DX came in with other people's pull requests.

## Core changes

`git log --no-merges main..dev` has them all; the reasons are in the commit messages and in comments beside the code.

- **32-bit games** run through code translated to 64-bit (ARCHITECTURE.md, 32-bit games). Use this way for any further one. The branches `worse/arm32-native`, `worse/rune-factory-4-native` and `worse/rune-factory-4-native-debug` keep the native way, which lost: a GPU hang in about 1 of 16 starts, the system driver only, no Odin 3.
- **Vulkan games:** their calls go to the device's driver; a loader looked up by name; a game that also imports the NVN loader is recognised; NVN's window origin is kept off their frames.
- **Rewriter:** code segments longer than a branch reaches, jump tables far from the patch area.
- **Porter and GUI:** a checkout's own defaults (`porter.local.json`), a Vulkan driver given as a folder (`.drivers/`), fallback to English, Unreal version 11 paks with inline Oodle shaders, Falcom FAFULLFS packs, the 2 GB stack region for new Unity profiles (`pipeline.unity_stack`), `--icon` for an app's own icon.
- **Pause menu and overlay:** the Frame rate row (30 / 60 fps), the operation mode lock, frame time, power, time left and energy per frame in the counter.
- **Saves by file picker and zip** (2026-12-22, ARCHITECTURE.md, Saves): the pause menu exports, imports and deletes the save, with Android's file picker for the place and one zip laid out as Switch emulators write it. Tested on the Thor with Final Fantasy Resonance: an emulator's zip, own exports on internal storage and the SD card, delete, a backup brought back, a damaged zip, a text file and another game's save.
- **Sync folder** (2026-12-22, `save_sync_android.c`): the pause menu keeps the save as one zip in a folder the player chose, for a sync app; the original's open #538 has the idea with loose files. Tested on the Thor with Final Fantasy Resonance and a folder on the SD card: the first copy, another device's save put there and loaded at the start, the first one back, both backups, the folder chosen again, off. Two devices, a half transferred file and lost access only in `tests/test_save_sync.py`; not tried with a real sync app or a network place.
- **Sound:** `DM_AUDIO_AHEAD_MS`, the played sample count and lost buffer releases of an AudioOut, the renderer update on the big host stack, a stuck Android output replaced after sleep (all silent outputs close their streams before one is opened again), a renderer event the game destroyed told from live memory.
- **OpenGL ES games:** the 30 fps ceiling holds them too, and the frame graph judges them (and Vulkan games) by their own rate.
- **Shaders and Vulkan:** quad operations for a pixel quad's lanes, the alpha test reference as a push constant, RGBA4 in its real format, several fixes to texture pools and presents, a uniform row read whole when a pixel shader picks its component at run time (`spv_uniform_component.py`; Turnip got it wrong).
- **Frame limits in game memory:** a `fps_locks.tsv` row can follow one more pointer, a singleton's instance (optional last column; PowerWash Simulator).
- **Many game modules (NRO):** module tables sized by the game's list instead of a fixed limit (FFX/X-2 has 1,432), each module's pristine copy taken on its first load, NRO headers left out of the rewrite. From nxnative 3e77816c and 184847c5.
- **Shaders in Virtuos VBF archives** (`gfx/tools/vbf.py`, Phyre effects), and NVN bindings kept per queue, so a second program in one process does not draw with the first one's.
- **Host:** thread handle races, file reads with options, the guest object map, socket event descriptors, cache storage limit, an empty text after a cancelled software keyboard, launch parameters for a program ported without its launcher (`DM_LAUNCH_PARAMS`), a sleep in loops that wait by the clock (`DM_TICK_NAP`).

## Open

- **Not in `dev`, no gain shown: `perf/yield-timed-polls`** (a poll that times its own yields backs off; from nxnative be4196e5, 2026-12-22). It does no harm, but no game here has the pattern yet:
  - Atelier Sophie DX, Thor, debug build, switched on and off in one run, standing in the atelier: 3.33 G CPU cycles in 5 s with it, 3.44 G without, three pairs whose ranges overlap. Its counter stayed at 0 through the intro, the opening and the atelier.
  - CPU per thread 30-35 s after the start (6 s, release builds without the fix, no input): GTA Vice City 108 % of a core in all, Urban Jungle 130, Final Fantasy Resonance 78, Ys VIII 66, Wife Quest 60, Picross S+ 59, Atelier Yumia 58, FINAL FANTASY VI 46, Dōkyūsei 23. No thread is above 39 %, so none spins that early; real play was not measured.
  - HARVESTELLA (Unreal 4, like the game it was found on), Thor, debug build, on the farm: 11.87 G cycles in 5 s with it, 11.92 G without, three pairs; its counter stayed at 0 and the busiest thread yields about 5 times a second. A debug build prints each thread's yields for the ctl.txt line `yields`. Merge the branch when a game shows the gain.
  - `test/upstream-2026-12-21` and `test/yield-harvestella` hold it with live test switches (`DM_YIELD_TICKS`, `DM_SPIN_NAP`): only for testing, never merge them.
- **HE-AAC movie sound and AAC settings under `esds`** (in `dev` since 2026-12-22) have unit tests only; no game here has such a movie. The stick dead zone (`DM_STICK_DEADZONE`, off by default) was not tried with a real stick.
- **Atelier Sophie DX on the Odin 3** is a build without the 30 / 60 fps choice. It needs a port and an install; ask first.
- **Changed in `dev`, but the owner's installed apps are older builds:** Wife Quest, Urban Jungle, Tales of Berseria (Western) and Picross S+ need a port and an install to get the 2 GB stack region. The owner put this off on 2026-12-20: do not install unasked. The changes taken from the original projects on 2026-12-19 are in no installed app that was built before them either. The same goes for the fix of 2026-12-21 for sound that stays away after a long sleep: every installed port needs a new build to get it. So do the core fixes found with Dōkyūsei on 2026-12-21 (renderer event, cancelled keyboard, 30 fps ceiling for OpenGL ES).
- **The save menu of 2026-12-22 (file picker, zip, delete, sync folder)** is only in apps built since: of the installed ones, Final Fantasy Resonance on the Thor. The others need `python -m porter host` or, when that refuses because the rewriter changed, a new port; ask first. Not tried on the Odin 3 (Android 15), and neither was a network or cloud place.
- **Ys VIII on the Odin 3** is a build without the movie fix of 2026-12-21: a movie can stand still at its end there too. It needs a port and an install; ask first.
- **The 2 GB stack region was set in 68 more Unity profiles without a test on a device.** It only adds address space; the alias and heap regions are unchanged. An iPhone can reserve less, so those profiles may fail in an iOS build. The 8 Unity profiles without an `android.tsv` keep 256 MB, and porter raises it in its Android copy.
- **A port made before `e8111b7b`** (quad operations) whose fragment shaders shuffle inside a quad can show holes at edges on Turnip until it is ported again.
- **A port made before `64252c3f`** (a uniform row read whole) can show cut up, flickering text on Turnip until it is ported again. The pattern is in Atelier Sophie, Tales of Berseria, Rune Factory 4 and both LUNAR games; it was seen to go wrong only in LUNAR 2.
- **Watts on battery were not measured** for any port. The owner put it off: do not start it unasked.

## Lessons

- **Abort while loading a save (Unity).** The log shows `Break#1 reason=0 Result=0` with `MapAliasStack` in the backtrace and no `[RED]` line. The SDK puts each thread's stack at a random address and gives up when it finds no gap; 256 MB is too little for Unity's 8 and 16 MB stacks. It is a matter of chance: five good loads proved nothing, so load a save about ten times, each after a fresh start. `/proc/<pid>/maps` also counts freed stacks; count live threads in `/proc/<pid>/task`.
- **Sound.** `catch-up renders so far` growing by tens a second in log.txt means the game updates the renderer twice per event: the sound is stretched although there are 0 underruns. Record it with `DM_AUDREN_DUMP=<files>/aud.pcm` in the device's env.txt (works in release builds; a game whose log says `OpenAudioOut` needs `DM_AUDIO_DUMP` instead), then run `python devtools/audio_repeats.py <aud.pcm> <label>`: repeats must be about 0 %. Remove the row afterwards. For Koei Tecmo and Gust games try `env DM_AUDREN_CATCHUP_FRAMES=200`.
- **Android's file picker shows an empty folder under "Downloads"** right after files were pushed there by adb: that entry lags behind. The same folder through the device's own name shows them at once.
- **No sound after waking the device** (Rune Factory: Guardians of Azuma, Odin 3, 21 hours asleep). `has not called back` and `AudioUnit restarted` in turn every 2 s: Android's shared low-latency output was stuck, and outputs restarted one by one kept it open for each other. `adb shell dumpsys media.aaudio` (endpoints, open and close counts) and `dumpsys media.metrics` (each stream's life, long after logcat has lost it) show it. Tested on the Odin 3 with Final Fantasy Resonance (two outputs) with callbacks held back by a test switch and with 80 s of sleep; why the output got stuck is not known, and a sleep of many hours was not repeated.
- **Count the starts in the release build.** Dōkyūsei's debug build started 12 of 12 times, the release build died in 6 of 22: the crash hung on leftover memory, which differs between the two. Start the final app about 20 times and look for a missing process; `dumpsys activity exit-info <package>` shows `EXIT_SELF` with status 134 (abort) or 139 (SIGSEGV).
- **A movie stands still at its end, and skipping it then gives a black screen** (Ys VIII, Thor): the player's picture thread slept for 33 ms less the time its work took, as an unsigned number, so one frame over 33 ms (the decoder emptied at the end of a movie, about 35 ms) meant 71 minutes. A skipped logo hides it: let the logos play out too. `DM_MOVIE_TRACE=1` shows the last call; in a debug build `kill -ABRT` makes the host log every guest thread with its backtrace and what it waits for, which tells a deadlock from a sleep.
- **Two screens (Thor):** `adb shell input` goes to the focused display; use `input -d 0 ...`. A short key event can be missed by a game at 30 fps: hold keys with `DM_CTL` in a debug build.
- **A movie plays, but jerks.** Screenshots do not show it. Run it with `DM_MOVIE_TRACE=1` and count `GetOutputBuffer` against `ReleaseOutputBufferIndex`: fewer means the game throws pictures away because they come late. `DM_MOVIE_ASYNC=1` took Muv-Luv from 185 to 1,020 of 1,020 pictures. Measure with nothing else going on: an install beside it costs pictures and sound.
- **Picture upside down or odd in the first seconds.** Take back-to-back screenshots from `am start` on. In Muv-Luv a flip of the whole picture hid the real cause, which the first logos gave away.
- **Text or a detail flickers on Turnip only.** Run it once with the system driver (take `DM_VK_DRIVER` out of env.txt): clean there means the driver compiles a shader otherwise. In LUNAR 2 it was `table[row][component]` with a run-time component; fix such a thing in the shader tools, for every game.
- **30 or 60 fps.** A game that steps by real time gets the choice through `fps_locks.tsv`, or through `fps_ceiling 30` in `game.tsv` without it. Check that a walk covers the same distance at both rates. Also try `DM_SVC_SPIN=0` and, on Turnip, `DM_VK_FDZ=0`. Compare CPU cycles (`simpleperf stat`), not CPU time: at 30 fps the clock falls and the time rises.
- **Turnip or the system driver, per frame** (Thor, 2026-12-22, same scene and clock, three alternating runs each, 10 s; GPU cycles from kgsl `gpu_clock_stats`, CPU cycles from simpleperf): Turnip needs less everywhere that is played. LUNAR 1 2.1 against 2.6 M GPU cycles a frame, LUNAR 2 2.0 against 2.4, Atelier Sophie's title scene 2.5 against 2.7, and there 20 against 25 M CPU cycles. Only a full-screen movie was cheaper with the system driver (0.6 against 0.7 M). Stay with Turnip.
- **A core at full load in a simple scene:** `simpleperf report --sort tid,symbol` with `__kernel_clock_gettime` on top means the game waits by reading the clock: `DM_TICK_NAP=100` (LUNAR 2: 69 % less CPU). Check the display times with `dumpsys SurfaceFlinger --latency`.
- **A black picture while the game runs and draws:** the CPU wrote uncompressed textures straight into a cached memory pool. `DM_VK_TRACE_PASS=0` shows `packaged layout 0, gpu-written 0` for the drawn texture and the log 0 texture uploads: `env DM_NVN_CPU_TEX2D_FIRST_USE=1` (FFX/X-2).
- **Dead 0.6 s after the start with `AllocateAddressRegion … refused`:** the alias region is too small. A Unity 2020 game with a 3.2 GB pool needs 8 GB (`mem_alias 0x200000000`, `mem_reserve` raised by the same amount; PowerWash Simulator).
- **Power.** Figures taken while the device is plugged in show the charging, not the draw.
- **Buttons.** With `labels=1` adb key events go by label: `KEYCODE_BUTTON_A` is the game's A.
- **`--mt-replay` costs CPU:** HARVESTELLA at 30 fps on the Thor needs 9.75 G cycles in 4 s with it and 8.00 G without (18 % less), at the same frame times. Leave it off unless the replay is what holds the frame rate.
- **A game stays at 30 although its engine limits are raised:** it asks for present interval 2 itself (HARVESTELLA). `present_interval display` with `fps_ceiling 30` makes the pause menu's choice work.
- **Spin waits (Gust's engine):** Atelier Sophie's main thread polls memory about 90,000 times a second in the atelier. Sleeping after 50 or 300 µs instead of 2 ms saved 1-2 % of the CPU cycles, inside the noise, with more wakeups: not worth it.
- **Sound of a movie** goes through the game's own output, not the audio renderer: record it with `DM_AUDIO_DUMP`. The file also holds the renderer's blocks (960 bytes each, silent during a movie): take them out, then compare with the movie's own sound (`afconvert` on a Mac).
- **Atelier Yumia on the Thor:** 30 fps hold. Tried without gain: `DM_YIELD_BACKOFF`, `DM_VK_DEFER_CLEAR`, resolution and shadow patches (numbers in its `android.tsv`). The owner dropped a shader translation cache per shader for the porter: do not propose it again.

## Check of the original projects

Last done on 2026-12-21.

- **nx2android** (`upstream/main` f600f8e, pull requests up to 837). Taken: 655, 758, 792, 793, 803, 806, 823, 824, 825, 832, 834. Left out: 831 (covered here already), 837 (Yumia Asia, conflicts with our profile), 802 (PowerVR), 795, 796, 797 and 836 (opt-in switches), 781 (SD card, conflicts), 170, 520, 577, 763 and 814 (big, conflicts).
- **seedds/nxnative** (head e269d64a). It has diverged too far to merge, so fixes are ported by hand. Looked at by title only: commits since 2026-11-20, host fixes since 2026-10-29. Taken: AudioOut buffer release, thread handle races, ReadFile with options, the guest object map. Seen and left out: b2961806 (Unreal freed-block rings), cc63f3c5 (folder read errors). Its `dm/games/` has profiles for many more games: look there first for a new port.
- **2026-12-21, for Dōkyūsei, by title only:** nxnative has no profile for it; nothing taken. New pull requests: 838 (Project DIVA Mega Mix, experimental), 839 (Xenoblade Chronicles 3 at 60 fps).
- **2026-12-21, for Ys VIII, by title only:** its own pull requests (827, 830) are in `dev`; no newer change for it; nxnative commits up to 26f4b039 seen by title, none taken.
- **2026-12-21, general check:** `upstream/main` is still f600f8e, the newest release v0.5.0. nxnative e269d64a..26f4b039 (79 commits): titles all seen, 24 commit messages and three diffs read; what was taken is below. Worth porting by hand, best first:
  - be4196e5, only its `hle_os.c` / `hle_thread.c` part: a loop that times its own yields keeps clock ticks in x19-x28, so `thr_yield` takes it for progress and never backs off. Our `thr_yield` has the same gap. Found on an Unreal 4 game (`RHIThread`, about 3 W of CPU less on a Mac): measure on an Unreal game here first.
  - 532a7945: skip H.264 NAL types 10 and 11 (`android/movie_avc.c` `au_add` skips only 9). ffb899c0: AAC configuration under `esds` and HE-AAC (`hle_movie.c` reads only `csd-0`).
  - 8bd608fa (oldest swap chain image) does not fit: `nvnWindowSetNumActiveTextures` is ignored here. 5eb15eaa (store-first exclusive loops) and 67f11afa (shop service offline) only when a game needs them. Most of the rest is Metal.
  - Pull requests: 839's `fix(vk)` part (missing shaders captured past 256) is small and useful for new ports; 796 / 836 (stick dead zone) are opt-in. 838 is a game profile. nxnative's Atelier Sophie DX profile (a5e24b8) runs the 3D at 60 fps without a code patch (`present_interval display`, `fps_target 60`; the game steps by real time), so our port could offer the 30 / 60 fps choice. Other new profiles: Atelier Firis DX, GOD EATER 3, FATAL FRAME II, The Last Remnant, Tomb Raider IV-VI.
- **Taken from that check on 2026-12-22**, one branch each: 532a7945 (`fix/avc-end-nal`), ffb899c0 (`fix/aac-esds-sbr`), 839's shader part (`fix/vk-missing-shader-cap`), 836 (`feat/stick-deadzone`), the 30 / 60 fps choice for Atelier Sophie DX (`feat/sophie-fps-choice`). Tested in Atelier Sophie DX on the Thor: the intro to its end without a press, its sound equal to the file's, the opening, the atelier, 30 and 60 fps, 20 of 20 starts of the release build. be4196e5 waits under Open.
- **2026-12-22, for Rune Factory: Guardians of Azuma, by title only:** `upstream/main` moved to e7414de3 (46 commits): what fits was here already; new there and not taken: e7414de3 (higher frame rate tried again after a step down), 22899581 (an Exit game button), fcc133e8 (amiibo), new profiles. nxnative to 6002891e: its profile for this game (UE 5.4.4) gave `tex_dyn_slots`.
- **Next time:** `git fetch upstream`, pull requests after 839, nxnative commits after 26f4b039, nxnative pull requests after 4293. Run `git apply` from the repository's root: in a subfolder it skips paths silently and looks like success.
