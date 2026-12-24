# Seamless Glowing Ores for Horizon

A resource pack for [Horizon](https://gitlab.com/horizon-rust/horizon): the game's ores glow in the dark,
with a border that joins up across a vein, also between different stones.

| | |
|---|---|
| Horizon | Made for the 23 December 2026 nightly (`fe2aeab`), which plays Minecraft 26.4.1 |
| Dependencies | None. With Seamless Ores for Horizon installed, its ores glow too |
| Licence | All Rights Reserved, with a written permission for Horizon, see [GRANT.md](GRANT.md) |

## What glows

The game's 18 ore blocks, ancient debris as a whole and without a border, and the 47 ores of Seamless Ores
in granite, diorite, andesite, tuff, dripstone, cinnabar, basalt and blackstone.

**Apart from its icon, the pack holds no pictures of ores.** Its models light up parts of the ore textures the game is using. What
it does hold is the borders and the glint, which are its own.

## Looks

Three options, on the pack's page in **Options > Resource Packs**. A change shows at once.

| Option | Choices |
|---|---|
| Border | On, or only the ore glows |
| Strength | Regular, or Subtle at about half |
| Glint | Off, or a shine that runs over the ores every few seconds |

## What was tested

On Windows, in single player, on Minecraft 26.4.1, with and without Seamless Ores for Horizon:

- All eight looks on every ore: the still ones from all six sides, the ones with the glint from one side.
- The border beside every ore block, and among random neighbours on all six sides for four of the ores.
- The ores as items, the options page, and switching looks while playing.

Not tested: other Horizon versions, Linux, macOS, and use together with other resource packs or shaders.

## Building

`py -3.14 tools/build.py` writes `pack/` and the zip in `build/`. It needs Pillow, the border art, and Seamless
Ores for Horizon beside this folder as `seamlessores-horizon`. `tools/test_game.py` checks every look in a running
game by the pixels of screenshots.
