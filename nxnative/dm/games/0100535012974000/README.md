<!-- game facts: made by docs/gen_tables.py from android.tsv; edit android.tsv, not this block -->
# Hades

![Hades](../../../../docs/images/hades.jpg)

| | |
|---|---|
| Status | **playable** |
| Title ID | `0100535012974000` |
| Tested with nx2android | `v0.5.1` |
| Tested build and device | v589824 AYN Odin 2 (Snapdragon 8 Gen 2, Adreno 740, Android 13; Mesa Turnip KIMCHI v26.0.0_R8) |
| App package | `org.nx2a.hades` |
| Vulkan driver | Turnip: the port packs Mesa's Turnip driver when the porter finds it (`vulkan_driver turnip`) |

The profile sets these for you (`android.tsv`); a player changes the pause menu ones in the game, and the env rows in the data pack's `env.txt`:

| Row | What it does |
|---|---|
| `pacing fixed30` | frame pacing preset: DM_FPS_TARGET=30, DM_ADAPTIVE_FPS=0 |
| `DM_FPS_CHOICE=1` | 1 = the pause menu's Game tab has a Frame rate row, 30 or 60 fps, which sets DM_FPS_TARGET while the game runs (settings.txt fps_target=) |
| `DM_VK_AHEAD=1` | how many of a Vulkan game's frames may wait for the present thread (1 to 3): each one is a vsync more between the game's present and the screen; 0 (default) or … |

Read the profile's porting log in the comment header of [`android.tsv`](android.tsv). Back to the [games list](../../../../README.md#games).
<!-- end of the game facts -->

## Game version

- Update 1.0.38233 (v589824, main build `d41357a3da356b09fa400b90f303b564`). The base game alone was not tested.

## Frame rate

- 30 fps by default. The pause menu's Game tab has a **Frame rate** row for 60 fps; the game runs at the same speed at both. On the AYN Odin 3, 30 fps needs about a quarter less CPU time and half the GPU time of 60 (the first room, standing still).
- 60 fps is held in combat: in about 11 minutes on the Odin 2, 0 of 40800 frames were shown late and none were dropped, at about 3.4 W with the GPU about 30% busy.
- Input lag, from the game's present to the screen: at 60 fps about 54 ms on the Odin 2 and 62 ms on the Odin 3; at 30 fps 111 ms on the Odin 3. Choose 60 fps if the fights feel slow to react.

## Tested devices

| Device | GPU | Vulkan driver | Game version | nx2android | Result |
|---|---|---|---|---|---|
| AYN Odin 2 (Android 13) | Adreno 740 | Mesa Turnip KIMCHI v26.0.0_R8 (`--vulkan-driver`) | 1.0.38233 (v589824) | `v0.5.1` | plays: the title, a new save, the House of Hades, Tartarus and Asphodel up to the Hydra, more than 4 hours by hand; no graphical or audio glitches |
| AYN Odin 3 (Android 15) | Adreno 830 | Turnip (StevenMX v27.0.0-R4, patched) | 1.0.38233 (v589824) | `v0.5.1` | plays: the title, a new save, the first fight in Tartarus, a death, the House of Hades, docked and handheld, the save loaded again, about 5 minutes at 60 fps; the start and the first room at 30 |

## Options

- Port with a Turnip driver (`--vulkan-driver`; tested with KIMCHI turnip v26.0.0_R8). The device's own Qualcomm Vulkan driver was not tested.
- No other options needed.

## Quirks and known issues

- Hades renders with Vulkan, not NVN. The port hands its Vulkan calls to the device's Vulkan driver (`dm/android/vk_android.c`), so no shaders are translated.
- No graphical or audio glitches were seen in the tested scope.
- Not tested: Elysium, the Temple of Styx, the final boss, and the post-game.
