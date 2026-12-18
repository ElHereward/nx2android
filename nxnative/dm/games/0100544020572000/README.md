<!-- game facts: made by docs/gen_tables.py from android.tsv; edit android.tsv, not this block -->
# Atelier Yumia: The Alchemist of Memories & the Envisioned Land

![Atelier Yumia: The Alchemist of Memories & the Envisioned Land](../../../../docs/images/atelier-yumia.jpg)

| | |
|---|---|
| Status | **playable** |
| Title ID | `0100544020572000` |
| Tested with nx2android | `v0.5.1` |
| Tested build and device | v917504 (1.7.0) AYN Odin 3 (Adreno 830, Android 15); system driver |
| App package | `org.nx2a.atelieryumia` |

Read the profile's porting log in the comment header of [`android.tsv`](android.tsv). Back to the [games list](../../../../README.md#games).
<!-- end of the game facts -->

## Game version

- Update 1.7.0 (`v917504`) with the DLC packs beside it. Other updates were not tested.

## Frame rate

- 30 fps (as on Switch) in the field, the battles and the menus, held on the AYN Odin 3.

## Tested devices

| Device | GPU | Vulkan driver | Game version | nx2android | Result |
|---|---|---|---|---|---|
| AYN Odin 3 (Snapdragon 8 Elite, Android 15) | Adreno 830 | system | 1.7.0 | `v0.5.1` | plays: the first-launch options, the prologue, the first field and the tutorial battle, the autosave, loading it after a restart (about 25 minutes) |

## Options

- Port with the language you want to read (`--language`, e.g. `de`). The game still starts its first launch in English: choose the text language on the options screen it shows then (Text Language), and it keeps it.

## Quirks and known issues

- The button icons in the game's text and menu hints are missing, e.g. "Press , , , and then". The menus and battles still work with the usual buttons.
- Only the prologue was tested; later areas, synthesis and the DLC content were not.
