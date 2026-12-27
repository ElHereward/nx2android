# Unispace Bold

The font of the Android performance overlay (`dm/android/hud.h`), the one MangoHud uses.

- **Author:** Ray Larabie, Typodermic Fonts.
- **File:** `unispace-bold.otf`, version 5.000, unmodified, from <https://www.dafont.com/unispace.font> (the archive updated 2024-04-05).
- **License:** CC0 1.0 (public domain dedication): the page of that archive gives it with "no rights reserved".

The build does not read the font. It embeds `dm/android/hud_font.bin`, the letters as a signed distance field, made from it with Pillow installed:

```bash
python nxnative/dm/tools/make_hud_font.py nxnative/dm/third_party/unispace/unispace-bold.otf nxnative/dm/android/hud_font.bin
```
