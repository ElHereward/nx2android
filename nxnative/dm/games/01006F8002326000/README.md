<!-- game facts: made by docs/gen_tables.py from android.tsv; edit android.tsv, not this block -->
# Animal Crossing: New Horizons

![Animal Crossing: New Horizons](../../../../docs/images/animal-crossing-new-horizons.jpg)

| | |
|---|---|
| Status | **playable** |
| Title ID | `01006F8002326000` |
| Tested with nx2android | `v0.4.0` |
| Tested build and device | v2228224 Lenovo Legion Y700 TB322FC (Snapdragon 8 Elite, Adreno 830, Android 16) |
| App package | `org.nx2a.animalcrossing` |

The profile sets these for you (`android.tsv`); a player changes the pause menu ones in the game, and the env rows in the data pack's `env.txt`:

| Row | What it does |
|---|---|
| `DM_VK_CB_DRAWS=0` | split the frame into command buffers every N draws (128), only before passes with a new depth image; `0` = never |
| `DM_VK_ASYNC_PIPE=0` | 0 = new pipelines are built on the replay thread, not in the background |
| `DM_VK_PROGRAM_PREP=1` | 1 = the shaders of every program in the data pack's vk_programs.bin (porter writes it for such a profile) are compiled before play, once for each driver, with … |
| `DM_YIELD_BACKOFF=0` | back off after this many ms of repeated yields (ms[:start ms]); 0 = plain spin |
| `DM_LAN=1` | local wireless play over the LAN (ldn): 1 = on |

Read the profile's porting log in the comment header of [`android.tsv`](android.tsv). Back to the [games list](../../../../README.md#games).
<!-- end of the game facts -->

## Game version

- Update 3.0.3.
- The profile was checked with `v2228224` (the `tested` row of android.tsv).

## Frame rate

- 30 fps by default (as on Switch). 60 fps can be chosen in the pause menu (Game, Frame rate) and holds from the next start on, at normal game speed.
- An AYN Thor holds 60 fps in handheld mode (GPU at up to 680 MHz) and draws about 1.2 W more than at 30. When a device cannot hold 60, the game runs slower: go back to 30.
- 60 fps uses [ACNH 60 FPS + SpeedFix](https://github.com/tmouh/acnh-60fps) by tmouh ([GameBanana](https://gamebanana.com/mods/722295)), licensed CC BY-NC 4.0 (no commercial use). The port fetches it; it is not part of nx2android. A few actions stay a fraction of a second off, see its [measurements](https://github.com/tmouh/acnh-60fps/blob/main/docs/measured.md).

## Tested devices

| Device | GPU | Vulkan driver | Game version | nx2android | Result |
|---|---|---|---|---|---|
| Lenovo Legion Y700 TB322FC (Snapdragon 8 Elite, Adreno 830, Android 16) | Adreno 830 | not recorded | 3.0.3 (v2228224) | `v0.4.0` | playable |
| AYN Thor (Android 13) | Adreno 740 | Turnip (StevenMX v27.0.0-R4, patched) | 3.0.3 with 3 DLC | `v0.5.1` | a short stretch of play: the island at night, the house, a walk; German |
| AYN Odin 3 (Android 15) | Adreno 830 | Turnip (StevenMX v27.0.0-R4, patched) | 3.0.3 with 3 DLC | `v0.5.1` | as on the Thor |

## Options

- Docked mode (pause menu) draws a visibly sharper picture.

## Quirks and known issues

- The first start prepares the game's shaders and shows the progress (about 2 minutes on an AYN Thor); so does the first start with another driver. Start, Back or a tap skips the wait, and the game then stutters at first.
- Local play over Wi-Fi with Switches that run ldn_mitm (Atmosphère 1.11.2 needs ldn_mitm 1.21.2).
