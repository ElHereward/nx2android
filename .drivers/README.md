# Vulkan drivers

The Vulkan drivers this checkout ports with, one folder each, as driver packages ship them: the library and its `meta.json`. porter takes a folder as it is (`--vulkan-driver`, `porter driver`, the GUI's **Vulkan driver** field and its **Folder…** button): it packs the library that `meta.json`'s `libraryName` names and logs the driver's name, version and author ([DEVELOPMENT_GUIDE.md](../docs/DEVELOPMENT_GUIDE.md#vulkan-driver)).

> This folder belongs to the `dev` branch of this fork only. It is not part of nx2android upstream: pull requests are made from the feature branches, which do not have it.

## Drivers

| Folder | Driver | Mesa build | For | Tested on | Default |
|---|---|---|---|---|---|
| [`turnip-v27.0.0-r4-patch`](turnip-v27.0.0-r4-patch/) | Turnip v27.0.0-R4-patched by StevenMXZ (package R4), Vulkan 1.4.370 | Mesa 27.0.0-devel (git-dbfb907dbf) | Adreno 6xx, 7xx and 8xx in one driver; its author calls the patches for Adreno 7xx experimental | AYN Thor (Adreno 740): HARVESTELLA, Rune Factory 4 Special, Tales of Berseria Remastered | yes |
| [`turnip-gen8-v39-patched`](turnip-gen8-v39-patched/) | Turnip Gen8 V39-patched by StevenMXZ (package 34), Vulkan 1.4.367 | Mesa 27.0.0-devel (git-2648b2059f) | Adreno 8xx; also runs well on Adreno 740 | AYN Odin 3 (Adreno 830), AYN Thor (Adreno 740) | no (the default until 2026-12-23) |

`turnip-v27.0.0-r4-patch/libvulkan_freedreno.so`, SHA-256 `5db3a423230d5393f77eac529ac5e9d1d4d0b2a3ce5321e4b6584ee1b19e3922`.

`turnip-gen8-v39-patched/libvulkan_freedreno.so`, SHA-256 `2db3c4601bc3f046596f86d9d189cb5cad693812f8c8c55fe1817ec90ea879ac`.

## The default

The git-ignored `porter.local.json` at the repository's root names the driver every port takes when none is given ([Your own defaults](../docs/DEVELOPMENT_GUIDE.md#your-own-defaults)):

```json
"vulkan_driver": ".drivers/turnip-v27.0.0-r4-patch"
```

The GUI starts with it in its **Vulkan driver** field.

- **Another driver for one port:** pick its `.so` (**Browse…**) or its folder (**Folder…**) in the GUI, or pass `--vulkan-driver <file or folder>`. The default stays.
- **The device's own driver for one port:** clear the field, or pass `--vulkan-driver system`.
- **Another default:** change `vulkan_driver` in `porter.local.json`, then start the GUI again (it reads the file when it starts).
- **A driver for an app already on the device:** `python -m porter driver .drivers/<folder> --package <package>`. The saves stay.

## Adding a driver

1. Make a folder named after the driver in lower case, such as `turnip-gen8-v40`.
2. Put the driver package's files in it: the `.so` and its `meta.json`. A folder without `meta.json` must hold exactly one `.so`.
3. Add a row to the table above, with its SHA-256 (`shasum -a 256 <file>`) and the devices it was tested on.

Mesa's Turnip is free software under the MIT license. The drivers here are unmodified builds from their authors.
