<!-- game facts: made by docs/gen_tables.py from android.tsv; edit android.tsv, not this block -->
# Trails in the Sky 1st Chapter

![Trails in the Sky 1st Chapter](../../../../docs/images/trails-in-the-sky-1st-chapter.jpg)

| | |
|---|---|
| Status | **wip** |
| Title ID | `01002C9022770000` |
| Tested with nx2android | `v0.5.1` |
| Tested build and device | 1.0.8 AYN Thor (Snapdragon 8 Gen 2, Adreno 740, Android 13), AYN Odin 3 (Snapdragon 8 Elite, Adreno 830, Android 15) |
| App package | `org.nx2a.trailsinthesky1st` |

The profile sets these for you (`android.tsv`); a player changes the pause menu ones in the game, and the env rows in the data pack's `env.txt`:

| Row | What it does |
|---|---|
| `pacing fixed30` | frame pacing preset: DM_FPS_TARGET=30, DM_ADAPTIVE_FPS=0 |
| `DM_FPS_CHOICE=1` | 1 = the pause menu's Game tab has a Frame rate row, 30 or 60 fps, which sets DM_FPS_TARGET while the game runs (settings.txt fps_target=) |
| `DM_VK_UBWC=7` | framebuffer compression mode bits (Adreno UBWC) |

Read the profile's porting log in the comment header of [`android.tsv`](android.tsv). Back to the [games list](../../../../README.md#games).
<!-- end of the game facts -->

## Game version

- Update 1.0.8 (v458752) with its 98 DLC (they are licences only). The base game alone and older updates were not tried.

## Frame rate

- 30 fps by default, 60 fps with **Frame rate** in the pause menu's Game tab. The logo film runs equally fast at both. Whether a device holds 60 fps in the game was not measured here; an AYN Odin 3 held it in update 1.0.7 (pull request 411 of the original project).

## Tested devices

| Device | GPU | Vulkan driver | Game version | nx2android | Result |
|---|---|---|---|---|---|
| AYN Thor (Android 13) | Adreno 740 | Mesa Turnip v27.0.0-R4-patch (`--vulkan-driver`) | 1.0.8 | `v0.5.1` | A saved game loaded, a short walk in a field at 30 fps: the picture is right |
| AYN Odin 3 (Android 15) | Adreno 830 | Mesa Turnip v27.0.0-R4-patch (`--vulkan-driver`) | 1.0.8 | `v0.5.1` | Only started: the logos and the title menu are right |

## Options

- **Docked mode** in the pause menu draws a sharper picture; an AYN Thor held 30 fps with it in the one field that was tried.
- A Turnip driver (`--vulkan-driver`) is what was tried here. German, English, French and Spanish texts: `--language`.

## Quirks and known issues

- Battles, towns, saving and films were not tried with this version yet. The picture above is the title.
