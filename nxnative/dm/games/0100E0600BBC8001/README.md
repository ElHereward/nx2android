<!-- game facts: made by docs/gen_tables.py from android.tsv; edit android.tsv, not this block -->
# GRANDIA (HD Collection)

![GRANDIA (HD Collection)](../../../../docs/images/grandia.jpg)

| | |
|---|---|
| Status | **boots** |
| Title ID | `0100E0600BBC8001` |
| Tested with nx2android | `v0.5.1` |
| Tested build and device | 1.01.19 AYN Odin 3 (Snapdragon 8 Elite, Adreno 830, Android 15), AYN Thor (Snapdragon 8 Gen 2, Adreno 740, Android 13) |
| App package | `org.nx2a.grandia1` |

The profile sets these for you (`android.tsv`); a player changes the pause menu ones in the game, and the env rows in the data pack's `env.txt`:

| Row | What it does |
|---|---|
| `pacing fixed60` | frame pacing preset: DM_FPS_TARGET=60, DM_ADAPTIVE_FPS=0 |
| `DM_MOVIE_ASYNC=1` | 1 = movie packets are decoded on threads of their own and the send returns at once, as the SDK's does |
| `DM_LAUNCH_PARAMS=u32:lang:en=0/ja=1/fr=2/de=3,0` | the launch parameters a multi-program application's launcher would start this program with, separated by `\|`, the first by default (LUNAR: -R or -O, remastered … |

Read the profile's porting log in the comment header of [`android.tsv`](android.tsv). Back to the [games list](../../../../README.md#games).
<!-- end of the game facts -->

## Game version

- Update 1.01.19 (v65536) of GRANDIA HD Collection. The base game alone was not tested.

## Frame rate

- 60 fps, fixed. The game moves one step per frame: held at 30 fps it runs at about half speed, so there is no 30 fps choice.
- Builds before 2026-12-25 dropped to 30 to 40 fps at times, and to that part of the game's speed with it (seen in the title menu of the AYN Thor); since then it holds 59 to 60 there.

## Tested devices

| Device | GPU | Vulkan driver | Game version | nx2android | Result |
|---|---|---|---|---|---|
| AYN Odin 3 (Android 15) | Adreno 830 | Mesa Turnip v27.0.0-R4-patch (`--vulkan-driver`) | 1.01.19 | `v0.5.1` | Only started: the logos, the start of the opening film with its sound and the title menu are right |
| AYN Thor (Android 13) | Adreno 740 | Mesa Turnip v27.0.0-R4-patch (`--vulkan-driver`) | 1.01.19 | `v0.5.1` | Only started: the logos and the title are right |

## Options

- Port program 1 of the collection, with a name of its own: `python -m porter port <game folder> --program 1 --app-name "GRANDIA" --icon <picture>` (without the two every game of the collection has the same name and icon). GRANDIA II is program 2: an app of its own.
- German, English, French or Japanese texts: `--language`; the collection's own start menu, where the Switch asks for it, is not part of the app. The voices are English. For the Japanese ones change the last number of `DM_LAUNCH_PARAMS` in the data pack's `env.txt` from 0 to 1 (not tried).

## Quirks and known issues

- Nothing after the title menu was played yet: the picture above is the title.
