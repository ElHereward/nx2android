<!-- game facts: made by docs/gen_tables.py from android.tsv; edit android.tsv, not this block -->
# Atelier Sophie: The Alchemist of the Mysterious Book DX

![Atelier Sophie: The Alchemist of the Mysterious Book DX](../../../../docs/images/atelier-sophie-dx.jpg)

| | |
|---|---|
| Status | **playable** |
| Title ID | `0100D8701421C000` |
| Tested with nx2android | `v0.5.1` |
| Tested build and device | 1.0.3 AYN Thor (Snapdragon 8 Gen 2, Adreno 740, Android 13) |
| App package | `org.nx2a.ateliersophie` |

The profile sets these for you (`android.tsv`); a player changes the pause menu ones in the game, and the env rows in the data pack's `env.txt`:

| Row | What it does |
|---|---|
| `DM_AUDREN_CATCHUP_FRAMES=200` | catch-up frames (a frame rendered on the updating thread when nothing was rendered since the last update) only while fewer than this many frames have been … |

Read the profile's porting log in the comment header of [`android.tsv`](android.tsv). Back to the [games list](../../../../README.md#games).
<!-- end of the game facts -->

## Game version

- Update 1.0.3 (v196608). The base game alone was not tested.

## Frame rate

- 30 fps (the game's own rate) in 3D and 60 fps in the menus on the AYN Thor, with single late frames at scene changes. The GPU needs about 10 ms a frame outdoors.

## Tested devices

| Device | GPU | Vulkan driver | Game version | nx2android | Result |
|---|---|---|---|---|---|
| AYN Thor (Android 13) | Adreno 740 | Mesa Turnip Gen8 V39-patched (`--vulkan-driver`) | 1.0.3 | `v0.5.1` | plays: the movies, the opening, the atelier, the first synthesis, the field in front of the atelier, save and load |

## Options

- Port with a Turnip driver (`--vulkan-driver`; tested with Turnip Gen8 V39-patched). The device's own Vulkan driver was not tested.
- The game's text was tested in English. It has no German, so a port with `--language de` starts in English.

## Quirks and known issues

- None known.
- Not tested: battles, gathering, walking in the town, the later chapters, docked mode and the on-screen gamepad.
