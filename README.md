# Isometric 2:1 Blockout Lite (MIT / CC0)

[![License: MIT code / CC0 map](https://img.shields.io/badge/License-MIT_code_%7C_CC0_map-brightgreen.svg)](LICENSE)
[![Python: 3.9+ stdlib](https://img.shields.io/badge/Python-3.9%2B_zero_deps-blue.svg)](#quick-start)

Zero-dependency Python 3.9+ 2:1 isometric projection math, inverse diamond picking, map validation, and single-layer RGBA PNG rendering (zero Pillow/pip packages, zero generative AI art).

<p align="center">
  <strong><a href="https://p054007089.itch.io/isometric-2to1-blockout-studio" target="_blank" rel="noopener">Try the Free Browser Studio on itch.io</a></strong>
  &nbsp;&middot;&nbsp;
  <a href="https://hocheung5.gumroad.com/l/isometric-2to1-blockout-studio/LAUNCH" target="_blank" rel="noopener">Pro Studio: 8 Layers + 3 Sizes + 4 Palettes + Godot 4 / Unity Exports + Batch CLI ($4.99 w/ Code LAUNCH, Reg. $6.99)</a>
</p>

## Lite vs. Pro

| Capability | Lite (this repo, MIT) | [Pro Studio ($4.99 w/ `LAUNCH`, Reg. $6.99)](https://hocheung5.gumroad.com/l/isometric-2to1-blockout-studio/LAUNCH) |
| :--- | :---: | :---: |
| 2:1 projection math, diamond picking & map validation CLI | Included | Included |
| PNG blockout export (pure stdlib, no Pillow) | `64x32`, layers `0..1` | **3 sizes, layers `0..7`** |
| Starter diorama maps & palettes | `1` map, `stone_citadel` | **`6` maps, `4` palettes** |
| **8-tile sprite atlas PNG** (`floor`..`prop`) | — | **Included** |
| **Godot 4 `TileSet .tres` + `TileMapLayer` JSON** | — | **Included** |
| **Unity Isometric JSON + Collision CSV/JSON + Batch CLI** | — | **Included** |

## Quick start

```bash
python3 iso_lite.py project --gx 2 --gy 3 --z 1
python3 iso_lite.py pick --sx 96 --sy 80 --z 0
python3 iso_lite.py validate maps/courtyard_entry.json
python3 iso_lite.py export-png maps/courtyard_entry.json --out out/courtyard_entry.png
python3 -I -B -m unittest discover -s tests -v
```

## Honest scope

All pixels and map data are deterministic procedural geometry (zero generative AI art). Lite supports `64x32` tiles, elevation layers `0..1`, and `stone_citadel` only (no engine exporters). Pro engine exports follow documented Godot 4.x and Unity specifications and are verified by automated tests (not live-opened inside an editor binary). AI coding and documentation assistants were used during authoring. MIT licensed (code); CC0 1.0 (sample map data).
