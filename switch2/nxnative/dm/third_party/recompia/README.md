# Recompia: SPIR-V rewrites

From [Recompia](https://github.com/Dittobyte/Recompia), commit `06614e66` (2026-12-29), GPL-3.0-or-later (`LICENSE`). Its shader translator comes from Ryujinx as ours does, so its rewrites of the translated modules fit ours.

Taken, and ported from C++ to C# in `dm/gfx/tools/dmsh_spv/` so that a player's .NET SDK is all a port needs:

| Here | There (`runtime/src/gfx/nvn/`) |
|---|---|
| `SpvGraph.cs` | `nvn_spirv_graph.h`, `nvn_spirv_graph.cpp` |
| `SpvVertexUbo.cs` | `nvn_spirv_ubo_vec4.cpp` |
| `SpvFragmentUbo.cs` | `nvn_spirv_frag_ubo.cpp` |
| `SpvFetchSink.cs` | `nvn_spirv_frag_fetch.cpp` |
| `SpvUnscaled.cs` | `nvn_spirv_unscaled.cpp` |

The port gives the same bytes as the original for all 6,958 vertex and fragment shaders of Pokémon Pokopia (5,751 of them change). Left out: the loop rewrites (`nvn_spirv_frag_unloop.cpp`, `nvn_spirv_frag_shadow.cpp`, `nvn_spirv_frag_min.cpp`), which found seven shaders of that game.
