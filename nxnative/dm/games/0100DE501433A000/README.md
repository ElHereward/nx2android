<!-- game facts: made by docs/gen_tables.py from android.tsv; edit android.tsv, not this block -->
# Tetris® Effect: Connected

![Tetris® Effect: Connected](../../../../docs/images/tetris-effect-connected.jpg)

| | |
|---|---|
| Status | **boots** |
| Title ID | `0100DE501433A000` |
| Tested with nx2android | `v0.5.1` |
| Tested build and device | 2.0.2 AYN Odin 3 (Snapdragon 8 Elite, Adreno 830, Android 15), AYN Thor (Snapdragon 8 Gen 2, Adreno 740, Android 13) |
| App package | `org.nx2a.tetriseffectconnected` |

The profile sets these for you (`android.tsv`); a player changes the pause menu ones in the game, and the env rows in the data pack's `env.txt`:

| Row | What it does |
|---|---|
| `pacing fixed30` | frame pacing preset: DM_FPS_TARGET=30, DM_ADAPTIVE_FPS=0 |
| `DM_FPS_CHOICE=1` | 1 = the pause menu's Game tab has a Frame rate row, 30 or 60 fps, which sets DM_FPS_TARGET while the game runs (settings.txt fps_target=) |
| `DM_ONLINE_SDK=1` | 1 = load the game's online SDK NRO (Epic Online Services), which the pack holds only with `online_sdk 1` in game.tsv; the network stays off for it |

Read the profile's porting log in the comment header of [`android.tsv`](android.tsv). Back to the [games list](../../../../README.md#games).
<!-- end of the game facts -->

## Game version

- Update 2.0.2 (v1179648). The profile knows 2.0.2.2 (v1310720) too, which was played on an AYN Thor for the original project; it was not tried here.

## Frame rate

- 30 fps by default; the pause menu (**Frame rate**) offers 60, which the game has on the Switch. Not measured in a level.

## Tested devices

| Device | GPU | Vulkan driver | Game version | nx2android | Result |
|---|---|---|---|---|---|
| AYN Odin 3 (Android 15) | Adreno 830 | Mesa Turnip v27.0.0-R4-patch (`--vulkan-driver`) | 2.0.2 | `v0.5.1` | Only started: up to the photosensitivity notice of the first start |
| AYN Thor (Android 13) | Adreno 740 | Mesa Turnip v27.0.0-R4-patch (`--vulkan-driver`) | 2.0.2 | `v0.5.1` | Only started: up to the photosensitivity notice of the first start |

## Options

- None: the default options work. The game has German text.

## Quirks and known issues

- The first start shows a notice about photosensitivity and then the licence agreement: both are yours to confirm.
- Offline only: the port packs the Epic Online Services library because the game does not start without it, but there is no network for it.
- Only the start was seen yet: nothing was played, no save was made, and the sound was not checked.
