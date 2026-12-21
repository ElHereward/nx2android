<!-- game facts: made by docs/gen_tables.py from android.tsv; edit android.tsv, not this block -->
# Ys VIII: Lacrimosa of DANA

![Ys VIII: Lacrimosa of DANA](../../../../docs/images/ys-viii-lacrimosa-of-dana.jpg)

| | |
|---|---|
| Status | **playable** |
| Title ID | `01007F200B0C0000` |
| Tested with nx2android | `v0.5.1` |
| Tested build and device | v1 (1.05) AYN Odin 3 (Adreno 830, Android 15), system driver; AYN Thor (Adreno 740, Android 13), Turnip Gen8 V39-patched |
| App package | `org.nx2a.ysviii` |

The profile sets these for you (`android.tsv`); a player changes the pause menu ones in the game, and the env rows in the data pack's `env.txt`:

| Row | What it does |
|---|---|
| `DM_VK_ALPHA_TEST=1` | 1 = apply NVN's alpha test (SetAlphaTest / SetAlphaRef): fragments whose colour-0 alpha fails the comparison are discarded |
| `DM_VK_LRZ_TOUCH=10` | the LRZ touches for Adreno: 0 = none, 1 = all, else a sum of bits: 2 = the one-texel depth read before passes that load a depth-stencil buffer (without it … |

Read the profile's porting log in the comment header of [`android.tsv`](android.tsv). Back to the [games list](../../../../README.md#games).
<!-- end of the game facts -->

## Game version

- Update 1.05 (`v1`). The fix for a crash on New Game and one for movies that stood still at their end (`patches.py`) are made for this build; other versions were not tested.

## Frame rate

- 30 fps in the 3D scenes (as on Switch), 60 fps in the title screen; the movies are 24 and 30 fps files. Held on the AYN Odin 3 and the AYN Thor, with short hitches when a new area or effect loads.

## Tested devices

| Device | GPU | Vulkan driver | Game version | nx2android | Result |
|---|---|---|---|---|---|
| AYN Odin 3 (Snapdragon 8 Elite, Android 15) | Adreno 830 | system | 1.05 | `v0.5.1` | plays: the title, a new game, the ship, the first fight, the opening movie, the first beach (about 1 hour) |
| AYN Thor (Snapdragon 8 Gen 2, Android 13) | Adreno 740 | Mesa Turnip Gen8 V39-patched (`--vulkan-driver`) | 1.05 | `v0.5.1` | plays: the logos and the opening movie to their ends, a new game, the ship, the captain's quarters, autosave and load, the first beach and its fight |

## Options

- None: the default options work.

## Quirks and known issues

- The game has no German text; `--language de` gives English.
- Left alone, the title screen plays the opening movie after about a minute and a half.
- The game was tested up to the first beach of the island; later areas were not tested.
