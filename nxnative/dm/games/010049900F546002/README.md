<!-- game facts: made by docs/gen_tables.py from android.tsv; edit android.tsv, not this block -->
# Super Mario Sunshine (3D All-Stars)

![Super Mario Sunshine (3D All-Stars)](../../../../docs/images/super-mario-sunshine.jpg)

| | |
|---|---|
| Status | **boots** |
| Title ID | `010049900F546002` |
| Tested with nx2android | `v0.5.1` |
| Tested build and device | 1.1.4 AYN Odin 3 (Snapdragon 8 Elite, Adreno 830, Android 15), AYN Thor (Snapdragon 8 Gen 2, Adreno 740, Android 13) |
| App package | `org.nx2a.supermariosunshine` |
| Vulkan driver | Turnip: the port packs Mesa's Turnip driver when the porter finds it (`vulkan_driver turnip`) |

The profile sets these for you (`android.tsv`); a player changes the pause menu ones in the game, and the env rows in the data pack's `env.txt`:

| Row | What it does |
|---|---|
| `pacing fixed30` | frame pacing preset: DM_FPS_TARGET=30, DM_ADAPTIVE_FPS=0 |
| `DM_LAUNCH_PARAMS=bin:lang8,f32=0.5,f32=1` | the launch parameters a multi-program application's launcher would start this program with, separated by `\|`, the first by default (LUNAR: -R or -O, remastered … |
| `DM_YIELD_BACKOFF=250:200` | back off after this many ms of repeated yields (ms[:start ms]); 0 = plain spin |

Read the profile's porting log in the comment header of [`android.tsv`](android.tsv). Back to the [games list](../../../../README.md#games).
<!-- end of the game facts -->

## Game version

- Update 1.1.4 (v393216) of Super Mario 3D All-Stars. The base game alone was not tested.

## Frame rate

- 30 fps, as on the Switch. The game steps per frame, so there is no choice of 60.

## Tested devices

| Device | GPU | Vulkan driver | Game version | nx2android | Result |
|---|---|---|---|---|---|
| AYN Odin 3 (Android 15) | Adreno 830 | Mesa Turnip v27.0.0-R4-patch (`--vulkan-driver`) | 1.1.4 | `v0.5.1` | Only started: the logos and the intro film up to the welcome on Isle Delfino are right |
| AYN Thor (Android 13) | Adreno 740 | Mesa Turnip v27.0.0-R4-patch (`--vulkan-driver`) | 1.1.4 | `v0.5.1` | Only started: the logos and the intro film up to the welcome on Isle Delfino are right |

## Options

- Port program 2 of the collection, with a name of its own: `python -m porter port <game folder> --program 2 --app-name "Super Mario Sunshine" --icon <picture>` (without the two every game of the collection has the same name and icon). Super Mario 64 is program 1: an app of its own. Super Mario Galaxy is program 3: an app of its own. The collection's start menu with the music player (program 0) has no profile.
- `--language` sets the language the collection's start menu would pass to the game.

## Quirks and known issues

- Only the start was seen yet: nothing was played, and no save was made.
- The sound crackles in a port made before 2026-12-25. Port the game again: changing only the engine does not help.
- The collection's own pause page on Minus is not shown: the game goes on at once.
