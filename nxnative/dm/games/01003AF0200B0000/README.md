<!-- game facts: made by docs/gen_tables.py from android.tsv; edit android.tsv, not this block -->
# Rune Factory: Guardians of Azuma

![Rune Factory: Guardians of Azuma](../../../../docs/images/rune-factory-guardians-of-azuma.jpg)

| | |
|---|---|
| Status | **playable** |
| Title ID | `01003AF0200B0000` |
| Tested with nx2android | `v0.5.1` |
| Tested build and device | v589824 (1.1.4) AYN Thor and Odin 2 (Snapdragon 8 Gen 2, Adreno 740, Android 13, Turnip) |
| App package | `org.nx2a.runefactorygoa` |

The profile sets these for you (`android.tsv`); a player changes the pause menu ones in the game, and the env rows in the data pack's `env.txt`:

| Row | What it does |
|---|---|
| `pacing fixed30` | frame pacing preset: DM_FPS_TARGET=30, DM_ADAPTIVE_FPS=0 |
| `DM_FPS_CHOICE=1` | 1 = the pause menu's Game tab has a Frame rate row, 30 or 60 fps, which sets DM_FPS_TARGET while the game runs (settings.txt fps_target=) |
| `DM_VK_FDZ=0` | no fragment-depth variants: draws that test a depth buffer a fragment shader wrote through `gl_FragDepth` (in the last two presents) normally get a variant of … |
| `DM_NGC_CONTENT_VERSION=1` | nn::ngc::ProfanityFilter::GetContentVersion result; unset: 0 |
| `DM_NGC_CHINA_PASSTHROUGH=1` | nn::ngc::MaskProfanityWordsInTextForPlatformRegionChina leaves the text as it is instead of filtering through ngct:u, which the host does not serve (abort … |
| `TU_DEBUG=sysmem` | - |
| `DM_VK_X_FENCES=1` | submissions signal a ring of fences instead of a timeline semaphore, as on a Vulkan 1.1 driver without timeline semaphores (the Adreno 618 / 619 of 2021, issue … |

Read the profile's porting log in the comment header of [`android.tsv`](android.tsv). Back to the [games list](../../../../README.md#games).
<!-- end of the game facts -->

## Game version

- Update 1.1.4 (v589824), with the downloadable content installed. Other versions are untested.

## Frame rate

- 30 fps by default, 60 fps in the pause menu (Game tab, Frame rate). The game steps by real time, so its speed is the same at both.
- AYN Thor, Handheld: the title and the Spring Village hold 30 fps (GPU about 25 and 20 ms a frame) without a raised GPU
  clock. With 60 chosen the village runs at about 54 fps.
- Docked looks sharper and is close to the GPU's limit on a Snapdragon 8 Gen 2 at 30 fps (GPU p95 about 33-35 ms on the
  Odin 2): heavier scenes can drop below 30.
- `gpu_tick_rate 614.4` (`game.tsv`): the game's renderer reads GPU timestamps at 614.4 MHz; without the row it reads its GPU
  time 32 times too short.

## Tested devices

| Device | GPU | Vulkan driver | Game version | nx2android | Result |
|---|---|---|---|---|---|
| AYN Thor | Adreno 740 | Turnip V39 (StevenMX, patched) | 1.1.4 | `v0.5.1` | plays: the title, character creation, the opening, the first steps in Spring Village; 30 fps Handheld |
| AYN Odin 2 | Adreno 740 | Turnip v26.0.0_R8 by K11MCH1 (`--vulkan-driver`) | 1.1.4 | `v0.5.0` | plays: the title, character creation, a new save, Spring Village, combat; 30 fps Handheld and Docked in Spring Village at the 30 fps setting |
| AYN Thor (Android 13) | Adreno 740 | Mesa Turnip v27.0.0-R4-patch (`--vulkan-driver`) | 1.1.4 | `v0.5.1` | Only started: the logos and the title menu are right |
| AYN Odin 3 (Android 15) | Adreno 830 | Mesa Turnip v27.0.0-R4-patch (`--vulkan-driver`) | 1.1.4 | `v0.5.1` | Only started: the logos and the autosave notice are right |

## Options

- `--vulkan-driver` with a Turnip build: the profile's `TU_DEBUG=sysmem` speed-up only works on Turnip. All testing used
  the K11MCH1 Turnip build v26.0.0_R8.
- Pause menu, Game tab: Handheld (recommended on a Snapdragon 8 Gen 2) holds 30 fps at a lower resolution; Docked looks sharper.

## Quirks and known issues

- Docked mode can drop below 30 fps (see Frame rate).
- The first time a character is shown, parts of it can be black for about a second while the driver builds its pipelines.
- The game's opening movie (`Mov001_F.bk2`) was not seen in testing.
