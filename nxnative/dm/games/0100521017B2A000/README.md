<!-- game facts: made by docs/gen_tables.py from android.tsv; edit android.tsv, not this block -->
# HARVESTELLA

![HARVESTELLA](../../../../docs/images/harvestella.jpg)

| | |
|---|---|
| Status | **playable** |
| Title ID | `0100521017B2A000` |
| Tested with nx2android | `v0.5.1` |
| Tested build and device | v131072 (1.0.2) AYN Thor and Odin 2 Mini (Adreno 740), AYN Odin 3 (Adreno 830); Turnip StevenMX V39 (patched) |
| App package | `org.nx2a.harvestella` |

The profile sets these for you (`android.tsv`); a player changes the pause menu ones in the game, and the env rows in the data pack's `env.txt`:

| Row | What it does |
|---|---|
| `pacing fixed30` | frame pacing preset: DM_FPS_TARGET=30, DM_ADAPTIVE_FPS=0 |
| `DM_FPS_CHOICE=1` | 1 = the pause menu's Game tab has a Frame rate row, 30 or 60 fps, which sets DM_FPS_TARGET while the game runs (settings.txt fps_target=) |

Read the profile's porting log in the comment header of [`android.tsv`](android.tsv). Back to the [games list](../../../../README.md#games).
<!-- end of the game facts -->

## Game version

- Update 1.0.2 (`v131072`). Other updates were not tested.

## Frame rate

- 30 fps by default (as on Switch). The pause menu's Game tab has a **Frame rate** row for 60 fps; the game runs at the same speed at both. 30 fps needs 39% fewer CPU cycles than 60 on the AYN Thor.
- At 60, the AYN Thor reaches about 56 fps on the farm. The AYN Odin 3 held 60 there and about 40 in the first town, with a louder fan (tested with `--fps60`, before the choice).

## Tested devices

| Device | GPU | Vulkan driver | Game version | nx2android | Result |
|---|---|---|---|---|---|
| AYN Thor (Snapdragon 8 Gen 2, Android 13) | Adreno 740 | Turnip (StevenMX V39, patched) | 1.0.2 | `v0.5.1` | plays: about 3 to 4 hours from a new save; later the farm at 30 and 60 fps, the house, sleeping and loading that save; the map is complete |
| AYN Odin 2 Mini (Snapdragon 8 Gen 2) | Adreno 740 | Turnip (StevenMX V39, patched) | 1.0.2 | `v0.5.1` | plays: the title, a new save, the first area |
| AYN Odin 3 (Snapdragon 8 Elite) | Adreno 830 | Turnip (StevenMX V39, patched) | 1.0.2 | `v0.5.1` | plays: the title, a new save, the first area, about 14 minutes from a later save (the farm, the first town) at 30 fps and with `--fps60`; the map is complete |

## Options

- The default options work, and `--fps60` is not needed: the pause menu has the choice.
- Leave `--mt-replay` (Multithread replay) off for 30 fps: on the AYN Thor it needs 22% more CPU cycles and the frames come no steadier.

## Quirks and known issues

- The first time a place loads, textures can be black for a moment while the game builds its graphics pipelines. Later starts build them ahead.
