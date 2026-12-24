<!-- game facts: made by docs/gen_tables.py from android.tsv; edit android.tsv, not this block -->
# Tactics Ogre: Reborn

![Tactics Ogre: Reborn](../../../../docs/images/tactics-ogre-reborn.jpg)

| | |
|---|---|
| Status | **boots** |
| Title ID | `0100E12013C1A000` |
| Tested with nx2android | `v0.5.1` |
| Tested build and device | 1.0.7 AYN Odin 3 (Snapdragon 8 Elite, Adreno 830, Android 15), AYN Thor (Snapdragon 8 Gen 2, Adreno 740, Android 13) |
| App package | `org.nx2a.tacticsogrereborn` |

The profile sets these for you (`android.tsv`); a player changes the pause menu ones in the game, and the env rows in the data pack's `env.txt`:

| Row | What it does |
|---|---|
| `pacing fixed30` | frame pacing preset: DM_FPS_TARGET=30, DM_ADAPTIVE_FPS=0 |
| `DM_FPS_CHOICE=1` | 1 = the pause menu's Game tab has a Frame rate row, 30 or 60 fps, which sets DM_FPS_TARGET while the game runs (settings.txt fps_target=) |

Read the profile's porting log in the comment header of [`android.tsv`](android.tsv). Back to the [games list](../../../../README.md#games).
<!-- end of the game facts -->

## Game version

- Update 1.0.7 (v458752). The base game alone and other updates were not tested.

## Frame rate

- 30 fps by default; the pause menu's Frame rate row switches to 60. The logos run at the same speed at both rates; battles were not compared.

## Tested devices

| Device | GPU | Vulkan driver | Game version | nx2android | Result |
|---|---|---|---|---|---|
| AYN Odin 3 (Android 15) | Adreno 830 | Mesa Turnip v27.0.0-R4-patch (`--vulkan-driver`) | 1.0.7 | `v0.5.1` | only started: the logos and the title menu |
| AYN Thor (Android 13) | Adreno 740 | Mesa Turnip v27.0.0-R4-patch (`--vulkan-driver`) | 1.0.7 | `v0.5.1` | only started: the logos and the title menu |

## Options

- The Vulkan driver: Mesa Turnip v27.0.0-R4-patch with `--vulkan-driver`; the system driver was not tested.

## Quirks and known issues

- Only started so far: a new game, battles and saves were not played.
