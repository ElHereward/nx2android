# The Switch 2 engine

`switch2/` holds the engine for Nintendo Switch 2 games (title IDs `04…`): their graphics interface (NVN2), their shader code (NVIDIA Ampere) and the console's newer
services. It has its own `nxnative/`, its own `porter/` and its own tests, and shares no code with the Switch engine beside it, so a change here cannot reach a Switch port
and a Switch game's port cannot reach this folder.

Nobody runs it by hand: `python -m porter` of the repository recognises a Switch 2 game and hands it over ([porter/switch2.py](../porter/switch2.py),
[docs/ARCHITECTURE.md](../docs/ARCHITECTURE.md), Switch 2 games). The apps share the player's folder, the signing key and the tools.

- **Origin:** [nxnative](https://github.com/seedds/nxnative) (MIT, [nxnative/LICENSE](nxnative/LICENSE)) by way of a public nx2android fork for Switch 2 games, whose
  history is kept in this repository's branch `wip/switch2-base`.
- **Profiles:** `nxnative/dm/games/04…/`. Only those with an `android.tsv` are ported to Android; the others hold what an experimental port starts from.
- **Tests:** `python -m unittest discover tests` in this folder.
