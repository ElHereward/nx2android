<!-- game facts: made by docs/gen_tables.py from android.tsv; edit android.tsv, not this block -->
# Muv-Luv REMASTERED

![Muv-Luv REMASTERED](../../../../docs/images/muv-luv-remastered.jpg)

| | |
|---|---|
| Status | **playable** |
| Title ID | `0100F3F01D6EE000` |
| Tested with nx2android | `v0.5.1` |
| Tested build and device | 1.1.12 AYN Thor (Snapdragon 8 Gen 2, Adreno 740, Android 13) |
| App package | `org.nx2a.muvluv` |

The profile sets these for you (`android.tsv`); a player changes the pause menu ones in the game, and the env rows in the data pack's `env.txt`:

| Row | What it does |
|---|---|
| `DM_VK_GUEST_FLIP=1` | 1 = a Vulkan game's finished frames have their last row at the top: each present turns the frame over; without it the picture is upside down (Muv-Luv … |

Read the profile's porting log in the comment header of [`android.tsv`](android.tsv). Back to the [games list](../../../../README.md#games).
<!-- end of the game facts -->

## Game version

- Update 1.1.12 (v131072). The base game alone was not tested.

## Frame rate

- 60 fps on the AYN Thor.

## Tested devices

| Device | GPU | Vulkan driver | Game version | nx2android | Result |
|---|---|---|---|---|---|
| AYN Thor (Android 13) | Adreno 740 | Mesa Turnip Gen8 V39-patched (`--vulkan-driver`) | 1.1.12 | `v0.5.1` | plays: the opening, the start of EXTRA and of UNLIMITED, save and load |

## Options

- Port with a Turnip driver (`--vulkan-driver`; tested with Turnip Gen8 V39-patched). The device's own Vulkan driver was not tested.
- The game has English and Japanese text only; another `--language` gives English.

## Quirks and known issues

- − opens the main menu (save, load, options), X the control panel (Auto-Read, Auto-Skip), Y the backlog. Saving was not tried during the prologue's diary pages.
- Not tested: the story past the first scenes, choices, the extras, docked mode and the on-screen gamepad.
