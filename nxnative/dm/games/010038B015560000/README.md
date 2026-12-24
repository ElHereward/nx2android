<!-- game facts: made by docs/gen_tables.py from android.tsv; edit android.tsv, not this block -->
# FINAL FANTASY TACTICS - The Ivalice Chronicles

![FINAL FANTASY TACTICS - The Ivalice Chronicles](../../../../docs/images/final-fantasy-tactics.jpg)

| | |
|---|---|
| Status | **boots** |
| Title ID | `010038B015560000` |
| Tested with nx2android | `v0.5.1` |
| Tested build and device | 1.2.0 AYN Odin 3 (Snapdragon 8 Elite, Adreno 830, Android 15), AYN Thor (Snapdragon 8 Gen 2, Adreno 740, Android 13) |
| App package | `org.nx2a.finalfantasytactics` |

The profile sets these for you (`android.tsv`); a player changes the pause menu ones in the game, and the env rows in the data pack's `env.txt`:

| Row | What it does |
|---|---|
| `pacing fixed30` | frame pacing preset: DM_FPS_TARGET=30, DM_ADAPTIVE_FPS=0 |
| `DM_FPS_CHOICE=1` | 1 = the pause menu's Game tab has a Frame rate row, 30 or 60 fps, which sets DM_FPS_TARGET while the game runs (settings.txt fps_target=) |
| `DM_VK_UBWC=7` | framebuffer compression mode bits (Adreno UBWC) |

Read the profile's porting log in the comment header of [`android.tsv`](android.tsv). Back to the [games list](../../../../README.md#games).
<!-- end of the game facts -->

## Game version

- Update 1.2.0 (v262144) with the pre-order and Deluxe Edition bonuses. Update 1.5.1 ran up to the first battle of the prologue in an earlier test; 1.4.0 is registered and was not tested here.

## Frame rate

- 30 fps by default; the pause menu's Frame rate row switches to 60. The logos run at the same speed at both rates; battles were not compared.

## Tested devices

| Device | GPU | Vulkan driver | Game version | nx2android | Result |
|---|---|---|---|---|---|
| AYN Odin 3 (Android 15) | Adreno 830 | Mesa Turnip v27.0.0-R4-patch (`--vulkan-driver`) | 1.2.0 | `v0.5.1` | only started: the logos, the initial settings, the title menu |
| AYN Thor (Android 13) | Adreno 740 | Mesa Turnip v27.0.0-R4-patch (`--vulkan-driver`) | 1.2.0 | `v0.5.1` | only started: the logos, the initial settings, the title menu |

## Options

- The Vulkan driver: Mesa Turnip v27.0.0-R4-patch with `--vulkan-driver`; the system driver was not tested.

## Quirks and known issues

- Only started with 1.2.0: battles and saves were not played.
- A port of 1.2.0 without update 1.5.1 in the folder says that it is built from a derived profile: that is expected, its shaders are read from its own files.
