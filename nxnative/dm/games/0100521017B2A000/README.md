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

Read the profile's porting log in the comment header of [`android.tsv`](android.tsv). Back to the [games list](../../../../README.md#games).
<!-- end of the game facts -->

## Game version

- Update 1.0.2 (`v131072`). Other updates were not tested.

## Frame rate

- 30 fps (as on Switch). With the porter option `--fps60`, the AYN Odin 3 holds 60 fps on the farm and about 40 in the first town; the GPU works harder and the fan gets louder. Other devices held 30 and 60 fps in the areas played so far, with dips in some scenes.

## Tested devices

| Device | GPU | Vulkan driver | Game version | nx2android | Result |
|---|---|---|---|---|---|
| AYN Thor (Snapdragon 8 Gen 2, Android 13) | Adreno 740 | Turnip (StevenMX V39, patched) | 1.0.2 | `v0.5.1` | plays: about 3 to 4 hours from a new save; the map sometimes missed its land, before the fix tested on the Odin 3 (not tested again here) |
| AYN Odin 2 Mini (Snapdragon 8 Gen 2) | Adreno 740 | Turnip (StevenMX V39, patched) | 1.0.2 | `v0.5.1` | plays: the title, a new save, the first area |
| AYN Odin 3 (Snapdragon 8 Elite) | Adreno 830 | Turnip (StevenMX V39, patched) | 1.0.2 | `v0.5.1` | plays: the title, a new save, the first area, about 14 minutes from a later save (the farm, the first town) at 30 fps and with `--fps60`; the map is complete |

## Options

- The default options work. `--fps60` (60 fps) and `--mt-replay` (Multithread replay) were used on the AYN Odin 3.

## Quirks and known issues

- The first time a place loads, textures can be black for a moment while the game builds its graphics pipelines. Later starts build them ahead.
