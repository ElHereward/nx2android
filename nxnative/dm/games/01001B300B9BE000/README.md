<!-- game facts: made by docs/gen_tables.py from android.tsv; edit android.tsv, not this block -->
# Diablo III: Eternal Collection

![Diablo III: Eternal Collection](../../../../docs/images/diablo-iii-eternal-collection.jpg)

| | |
|---|---|
| Status | **boots** |
| Title ID | `01001B300B9BE000` |
| Tested with nx2android | `v0.5.1` |
| Tested build and device | 2.7.7.92380 AYN Odin 3 (Snapdragon 8 Elite, Adreno 830, Android 15), AYN Thor (Snapdragon 8 Gen 2, Adreno 740, Android 13) |
| App package | `org.nx2a.diablo3` |

The profile sets these for you (`android.tsv`); a player changes the pause menu ones in the game, and the env rows in the data pack's `env.txt`:

| Row | What it does |
|---|---|
| `pacing fixed30` | frame pacing preset: DM_FPS_TARGET=30, DM_ADAPTIVE_FPS=0 |
| `DM_FPS_CHOICE=1` | 1 = the pause menu's Game tab has a Frame rate row, 30 or 60 fps, which sets DM_FPS_TARGET while the game runs (settings.txt fps_target=) |

Read the profile's porting log in the comment header of [`android.tsv`](android.tsv). Back to the [games list](../../../../README.md#games).
<!-- end of the game facts -->

## Game version

- Update 2.7.7.92380 (v1441792) with both add-ons. The base game alone was not tested.

## Frame rate

- 30 fps by default; the pause menu (**Frame rate**) offers 60, which the game has on the Switch. At the title it held both without a late frame.

## Tested devices

| Device | GPU | Vulkan driver | Game version | nx2android | Result |
|---|---|---|---|---|---|
| AYN Odin 3 (Android 15) | Adreno 830 | Mesa Turnip v27.0.0-R4-patch (`--vulkan-driver`) | 2.7.7.92380 | `v0.5.1` | Only started: the title picture, the logo and the beginning of the intro film are right |
| AYN Thor (Android 13) | Adreno 740 | Mesa Turnip v27.0.0-R4-patch (`--vulkan-driver`) | 2.7.7.92380 | `v0.5.1` | Only started: the title picture, the logo and the beginning of the intro film are right |

## Options

- None: the default options work.

## Quirks and known issues

- The screen stays black for about 18 seconds at the start.
- Offline only: no online play and no seasons.
- Only the start was seen yet: nothing was played, no hero was made, and the sound was not checked.
