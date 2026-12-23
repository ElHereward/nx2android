<!-- game facts: made by docs/gen_tables.py from android.tsv; edit android.tsv, not this block -->
# Monster Hunter Rise

![Monster Hunter Rise](../../../../docs/images/monster-hunter-rise.jpg)

| | |
|---|---|
| Status | **experimental** |
| Title ID | `0100B04011742000` |
| Tested with nx2android | `v0.5.1` |
| Tested build and device | v2228224 Lenovo Legion Y700 TB322FC (Snapdragon 8 Elite, Adreno 830, Android 16) |
| App package | `org.nx2a.mhrise` |

The profile sets these for you (`android.tsv`); a player changes the pause menu ones in the game, and the env rows in the data pack's `env.txt`:

| Row | What it does |
|---|---|
| `pacing fixed30` | frame pacing preset: DM_FPS_TARGET=30, DM_ADAPTIVE_FPS=0 |
| `DM_FPS_CHOICE=1` | 1 = the pause menu's Game tab has a Frame rate row, 30 or 60 fps, which sets DM_FPS_TARGET while the game runs (settings.txt fps_target=) |

Read the profile's porting log in the comment header of [`android.tsv`](android.tsv). Back to the [games list](../../../../README.md#games).
<!-- end of the game facts -->

## Game version

- Base game 1.0.0 with update 16.0.2 (Sunbreak included in the update data). Other updates are not tested.

## Frame rate

- 30 fps by default, as on the Switch. The pause menu's Game tab has a **Frame rate** row for 60 fps.
- 60 fps held in Kamura village and in the Shrine Ruins on the Legion Y700.

## Tested devices

| Device | GPU | Vulkan driver | Game version | nx2android | Result |
|---|---|---|---|---|---|
| Lenovo Legion Y700 (TB322FC) | Adreno 830 | system | 16.0.2 | `v0.5.1` | runs: the title, character creation, saving, the opening, Kamura village, loading the save; the first quest's field (Shrine Ruins); large-monster hunts not checked |
| AYN Thor (Android 13) | Adreno 740 | Turnip (StevenMX v27.0.0-R4, patched) | 16.0.2 with 251 DLC | `v0.5.1` | starts at 30 fps: new save data and the language; the title and play not checked |
| AYN Odin 3 (Android 15) | Adreno 830 | Turnip (StevenMX v27.0.0-R4, patched) | 16.0.2 with 251 DLC | `v0.5.1` | as on the Thor |

## Options

- None: the default options work.
- The hunter's name is typed on the on-screen keyboard: tap the keys on the touch screen.

## Quirks and known issues

- Large-monster hunts are not tested yet, so the game stays experimental.
- The game needs much memory: the GPU heap gives up to 2 GB to the game's mapped memory (`DM_VK_SPARSE_HOME_MB`).
