<!-- game facts: made by docs/gen_tables.py from android.tsv; edit android.tsv, not this block -->
# Super Mario Galaxy (3D All-Stars)

![Super Mario Galaxy (3D All-Stars)](../../../../docs/images/super-mario-galaxy-3d-all-stars.jpg)

| | |
|---|---|
| Status | **boots** |
| Title ID | `010049900F546003` |
| Tested with nx2android | `v0.5.1` |
| Tested build and device | 1.1.4 AYN Odin 3 (Snapdragon 8 Elite, Adreno 830, Android 15), AYN Thor (Snapdragon 8 Gen 2, Adreno 740, Android 13) |
| App package | `org.nx2a.supermariogalaxy` |
| Vulkan driver | Turnip: the port packs Mesa's Turnip driver when the porter finds it (`vulkan_driver turnip`) |

The profile sets these for you (`android.tsv`); a player changes the pause menu ones in the game, and the env rows in the data pack's `env.txt`:

| Row | What it does |
|---|---|
| `pacing fixed60` | frame pacing preset: DM_FPS_TARGET=60, DM_ADAPTIVE_FPS=0 |
| `DM_LAUNCH_PARAMS=bin:lang8,f32=0.35,f32=0.7` | the launch parameters a multi-program application's launcher would start this program with, separated by `\|`, the first by default (LUNAR: -R or -O, remastered … |
| `DM_YIELD_BACKOFF=250:20` | back off after this many ms of repeated yields (ms[:start ms]); 0 = plain spin |

Read the profile's porting log in the comment header of [`android.tsv`](android.tsv). Back to the [games list](../../../../README.md#games).
<!-- end of the game facts -->

## Game version

- Update 1.1.4 (v393216) of Super Mario 3D All-Stars. The base game alone was not tested.

## Frame rate

- 60 fps, as on the Switch. The game steps per frame, so there is no choice of 30: it would run at half speed.

## Tested devices

| Device | GPU | Vulkan driver | Game version | nx2android | Result |
|---|---|---|---|---|---|
| AYN Odin 3 (Android 15) | Adreno 830 | Mesa Turnip v27.0.0-R4-patch (`--vulkan-driver`) | 1.1.4 | `v0.5.1` | Only started: the title screen is right, at 60 fps |
| AYN Thor (Android 13) | Adreno 740 | Mesa Turnip v27.0.0-R4-patch (`--vulkan-driver`) | 1.1.4 | `v0.5.1` | Only started: the title screen is right, at 60 fps |

## Options

- Port program 3 of the collection, with a name of its own: `python -m porter port <game folder> --program 3 --app-name "Super Mario Galaxy" --icon <picture>` (without the two every game of the collection has the same name and icon). Super Mario 64 (program 1) and Super Mario Sunshine (program 2) are apps of their own. The collection's start menu with the music player (program 0) has no profile.
- `--language` sets the language the collection's start menu would pass to the game.

## Quirks and known issues

- It needs the Turnip driver, which the port packs: the game is a 32-bit one that draws with Vulkan, and only Turnip can put its graphics memory where a 32-bit game reaches it. It does not run with a device's own driver.
- The screen stays black for about 14 seconds at every start while the game prepares its shaders.
- Motion controls and the pointer (star bits, menus) were not tried.
- Only the start was seen yet: nothing was played, and no save was made.
- The collection's own pause page on Minus is not shown: the game goes on at once.
