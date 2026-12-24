<!-- game facts: made by docs/gen_tables.py from android.tsv; edit android.tsv, not this block -->
# BLUE REFLECTION: Second Light (Quartet)

![BLUE REFLECTION: Second Light (Quartet)](../../../../docs/images/blue-reflection-second-light.jpg)

| | |
|---|---|
| Status | **boots** |
| Title ID | `0100DBD024EF6002` |
| Tested with nx2android | `v0.5.1` |
| Tested build and device | 1.0.0 AYN Odin 3 (Snapdragon 8 Elite, Adreno 830, Android 15), AYN Thor (Snapdragon 8 Gen 2, Adreno 740, Android 13) |
| App package | `org.nx2a.bluereflectionsecondlight` |

The profile sets these for you (`android.tsv`); a player changes the pause menu ones in the game, and the env rows in the data pack's `env.txt`:

| Row | What it does |
|---|---|
| `pacing fixed30` | frame pacing preset: DM_FPS_TARGET=30, DM_ADAPTIVE_FPS=0 |
| `DM_FPS_CHOICE=1` | 1 = the pause menu's Game tab has a Frame rate row, 30 or 60 fps, which sets DM_FPS_TARGET while the game runs (settings.txt fps_target=) |
| `DM_AUDREN_CATCHUP_FRAMES=200` | catch-up frames (a frame rendered on the updating thread when nothing was rendered since the last update) only while fewer than this many frames have been … |

Read the profile's porting log in the comment header of [`android.tsv`](android.tsv). Back to the [games list](../../../../README.md#games).
<!-- end of the game facts -->

## Game version

- BLUE REFLECTION Quartet 1.0.0 (v0), program 2 of the collection.

## Frame rate

- 30 fps by default; the pause menu (**Frame rate**) offers 60. Checked at the title screen only.

## Tested devices

| Device | GPU | Vulkan driver | Game version | nx2android | Result |
|---|---|---|---|---|---|
| AYN Odin 3 (Android 15) | Adreno 830 | Mesa Turnip v27.0.0-R4-patch (`--vulkan-driver`) | 1.0.0 | `v0.5.1` | Only started: the title screen is right |
| AYN Thor (Android 13) | Adreno 740 | Mesa Turnip v27.0.0-R4-patch (`--vulkan-driver`) | 1.0.0 | `v0.5.1` | Only started: the title screen is right |

## Options

- Port program 2 of the collection, with a name of its own: `python -m porter port <game folder> --program 2 --app-name "BLUE REFLECTION: Second Light" --icon <picture>` (without the two every game of the collection has the same name and icon). The other games are apps of their own; the collection's start menu (program 0) has no profile.
- The game has English text and no German.

## Quirks and known issues

- Only the start was seen yet: nothing was played, no save was made, and the sound was not checked.
- The game can crash at the change to its title when it asks for a render target it has not made yet; the profile patches that.
