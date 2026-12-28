#!/usr/bin/env python3
"""Isometric 2:1 Blockout & Diamond Tile Grid Studio - Lite CLI (MIT).

Pure Python 3.9+ standard library subset with zero external packages.
Supports 64x32 tile geometry, elevation layers 0..1, and the stone_citadel
colorway. Commands: project, pick, validate, export-png.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import struct
import sys
import zlib
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

SCHEMA_VERSION = "iso_map_v1"
TILE_WIDTH = 64
TILE_HEIGHT = 32
HALF_W = 32
HALF_H = 16
ELEV_STEP = 16
MAX_LAYERS_LITE = 2
PALETTE_NAME = "stone_citadel"

ALLOWED_KINDS: Tuple[str, ...] = (
    "floor",
    "cube",
    "wall",
    "slope_n",
    "slope_e",
    "slope_s",
    "slope_w",
    "prop",
)

ALLOWED_KIND_SET: Set[str] = set(ALLOWED_KINDS)

DEFAULT_SOLID: Dict[str, bool] = {
    "floor": False,
    "cube": True,
    "wall": True,
    "slope_n": False,
    "slope_e": False,
    "slope_s": False,
    "slope_w": False,
    "prop": True,
}

OUTLINE_RGBA: Tuple[int, int, int, int] = (15, 23, 42, 140)
SHADOW_RGBA: Tuple[int, int, int, int] = (15, 23, 42, 72)

STONE_CITADEL: Dict[str, Tuple[str, str, str]] = {
    "floor": ("#7d8ea3", "#607186", "#465568"),
    "cube": ("#96a6b8", "#708094", "#4f5e71"),
    "wall": ("#b4c2d1", "#7f8fa3", "#576678"),
    "slope": ("#8ca6b8", "#5c788a", "#3f5766"),
    "prop": ("#d98a3b", "#a86424", "#784517"),
}

Point = Tuple[float, float]
RGBA = Tuple[int, int, int, int]


def _is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _hex_to_rgba(hex_color: str, alpha: int = 255) -> RGBA:
    text = hex_color.lstrip("#")
    return (int(text[0:2], 16), int(text[2:4], 16), int(text[4:6], 16), alpha)


def _palette_group(kind: str) -> str:
    return "slope" if kind.startswith("slope_") else kind


def project_tile(
    gx: int,
    gy: int,
    z: int,
    ox: float = 0.0,
    oy: float = 0.0,
) -> Tuple[float, float]:
    """Return top-diamond center (cx, cy) for 64x32 cell (gx, gy, z) with z in {0, 1}."""
    if not _is_int(z) or z not in (0, 1):
        raise ValueError(f"Lite supports elevation layers 0..1 only, got z={z!r}")
    cx = ox + (gx - gy) * HALF_W
    cy = oy + (gx + gy) * HALF_H - z * ELEV_STEP
    return (cx, cy)


def diamond_verts(cx: float, cy: float) -> List[Tuple[float, float]]:
    """Return top diamond vertices [N, E, S, W] for 64x32 tiles."""
    return [
        (cx, cy - HALF_H),
        (cx + HALF_W, cy),
        (cx, cy + HALF_H),
        (cx - HALF_W, cy),
    ]


def pick_tile(
    sx: float,
    sy: float,
    z: int,
    ox: float = 0.0,
    oy: float = 0.0,
) -> Tuple[int, int]:
    """Inverse screen-to-grid pick at elevation plane z in {0, 1}."""
    if not _is_int(z) or z not in (0, 1):
        raise ValueError(f"Lite supports elevation layers 0..1 only, got z={z!r}")
    dx = sx - ox
    dy = sy - oy + z * ELEV_STEP
    fx = (dx / HALF_W + dy / HALF_H) / 2.0
    fy = (dy / HALF_H - dx / HALF_W) / 2.0
    return (math.floor(fx + 0.5), math.floor(fy + 0.5))


def validate_map(data: Any) -> List[str]:
    """Validate an iso_map_v1 JSON object under Lite constraints."""
    errors: List[str] = []
    if not isinstance(data, dict):
        return ["Map root must be a JSON object."]

    if data.get("schema") != SCHEMA_VERSION:
        errors.append(f"schema must be '{SCHEMA_VERSION}', got {data.get('schema')!r}.")

    name = data.get("name")
    if not isinstance(name, str) or not name.strip():
        errors.append("name must be a non-empty string.")

    width = data.get("width")
    height = data.get("height")
    if not _is_int(width) or width < 1 or width > 64:
        errors.append(f"width must be an integer in 1..64, got {width!r}.")
    if not _is_int(height) or height < 1 or height > 64:
        errors.append(f"height must be an integer in 1..64, got {height!r}.")

    tw = data.get("tile_width")
    th = data.get("tile_height")
    if not (_is_int(tw) and _is_int(th) and tw == TILE_WIDTH and th == TILE_HEIGHT):
        errors.append(
            f"Lite supports tile size {TILE_WIDTH}x{TILE_HEIGHT} only, got {tw!r}x{th!r}."
        )

    max_layers = data.get("max_layers")
    if not _is_int(max_layers) or max_layers < 1 or max_layers > MAX_LAYERS_LITE:
        errors.append(
            f"Lite supports max_layers in 1..{MAX_LAYERS_LITE} only, got {max_layers!r}."
        )

    palette = data.get("palette")
    if palette != PALETTE_NAME:
        errors.append(f"Lite supports palette '{PALETTE_NAME}' only, got {palette!r}.")

    tiles = data.get("tiles")
    if not isinstance(tiles, list):
        errors.append("tiles must be a list.")
        return errors

    layer_cap = max_layers if (_is_int(max_layers) and 1 <= max_layers <= MAX_LAYERS_LITE) else MAX_LAYERS_LITE
    w_ok = _is_int(width) and width >= 1
    h_ok = _is_int(height) and height >= 1

    for idx, tile in enumerate(tiles):
        prefix = f"tiles[{idx}]"
        if not isinstance(tile, dict):
            errors.append(f"{prefix} must be an object.")
            continue

        x = tile.get("x")
        y = tile.get("y")
        z = tile.get("z")
        kind = tile.get("kind")

        if not _is_int(x):
            errors.append(f"{prefix}.x must be an integer, got {x!r}.")
        elif w_ok and not (0 <= x < width):
            errors.append(f"{prefix}.x out of bounds (0..{width - 1}): {x}.")

        if not _is_int(y):
            errors.append(f"{prefix}.y must be an integer, got {y!r}.")
        elif h_ok and not (0 <= y < height):
            errors.append(f"{prefix}.y out of bounds (0..{height - 1}): {y}.")

        if not _is_int(z):
            errors.append(f"{prefix}.z must be an integer, got {z!r}.")
        elif z not in (0, 1):
            errors.append(f"{prefix}.z ({z}) exceeds Lite elevation limit (0..1).")
        elif z >= layer_cap:
            errors.append(f"{prefix}.z ({z}) exceeds max_layers ({layer_cap}).")

        if not isinstance(kind, str) or kind not in ALLOWED_KIND_SET:
            errors.append(f"{prefix}.kind must be one of {list(ALLOWED_KINDS)}, got {kind!r}.")

        if "solid" in tile and not isinstance(tile["solid"], bool):
            errors.append(f"{prefix}.solid must be a boolean, got {tile['solid']!r}.")

    return errors


def _canonicalize_tiles(data: Dict[str, Any]) -> List[Dict[str, Any]]:
    dedup: Dict[Tuple[int, int, int], Dict[str, Any]] = {}
    for tile in data["tiles"]:
        x = tile["x"]
        y = tile["y"]
        z = tile["z"]
        kind = tile["kind"]
        solid = tile["solid"] if "solid" in tile else DEFAULT_SOLID[kind]
        dedup[(x, y, z)] = {"x": x, "y": y, "z": z, "kind": kind, "solid": solid}
    return sorted(dedup.values(), key=lambda t: (t["x"] + t["y"], t["z"], t["x"], t["y"]))


class _CanvasRGBA:
    def __init__(self, width: int, height: int) -> None:
        self.width = width
        self.height = height
        self.buf = bytearray(width * height * 4)

    def blend_pixel(self, x: int, y: int, rgba: RGBA) -> None:
        if x < 0 or x >= self.width or y < 0 or y >= self.height:
            return
        sr, sg, sb, sa = rgba
        if sa <= 0:
            return
        idx = (y * self.width + x) * 4
        if sa == 255:
            self.buf[idx] = sr
            self.buf[idx + 1] = sg
            self.buf[idx + 2] = sb
            self.buf[idx + 3] = 255
            return
        da = self.buf[idx + 3]
        if da == 0:
            self.buf[idx] = sr
            self.buf[idx + 1] = sg
            self.buf[idx + 2] = sb
            self.buf[idx + 3] = sa
            return
        saf = sa / 255.0
        daf = da / 255.0
        inv = 1.0 - saf
        out_a = saf + daf * inv
        self.buf[idx] = int(round((sr * saf + self.buf[idx] * daf * inv) / out_a))
        self.buf[idx + 1] = int(round((sg * saf + self.buf[idx + 1] * daf * inv) / out_a))
        self.buf[idx + 2] = int(round((sb * saf + self.buf[idx + 2] * daf * inv) / out_a))
        self.buf[idx + 3] = int(round(out_a * 255.0))

    def fill_polygon(self, pts: Sequence[Point], rgba: RGBA) -> None:
        n = len(pts)
        if n < 3 or rgba[3] <= 0:
            return
        min_y = max(0, math.floor(min(p[1] for p in pts)))
        max_y = min(self.height - 1, math.ceil(max(p[1] for p in pts)))
        sr, sg, sb, sa = rgba
        opaque = sa == 255
        buf = self.buf
        w = self.width
        for y in range(min_y, max_y + 1):
            py = y + 0.5
            xs: List[float] = []
            for i in range(n):
                x1, y1 = pts[i]
                x2, y2 = pts[(i + 1) % n]
                if (y1 <= py < y2) or (y2 <= py < y1):
                    xs.append(x1 + ((py - y1) / (y2 - y1)) * (x2 - x1))
            if len(xs) < 2:
                continue
            xs.sort()
            for j in range(0, len(xs) - 1, 2):
                x0 = max(0, math.ceil(xs[j] - 0.5))
                x1 = min(w - 1, math.floor(xs[j + 1] - 0.5))
                if opaque:
                    off = (y * w + x0) * 4
                    for _ in range(x0, x1 + 1):
                        buf[off] = sr
                        buf[off + 1] = sg
                        buf[off + 2] = sb
                        buf[off + 3] = 255
                        off += 4
                else:
                    for x in range(x0, x1 + 1):
                        self.blend_pixel(x, y, rgba)

    def stroke_segments(self, segments: Sequence[Tuple[Point, Point]], rgba: RGBA) -> None:
        visited: Set[Tuple[int, int]] = set()
        for p0, p1 in segments:
            x0, y0 = int(round(p0[0])), int(round(p0[1]))
            x1, y1 = int(round(p1[0])), int(round(p1[1]))
            dx = abs(x1 - x0)
            dy = -abs(y1 - y0)
            sx = 1 if x0 < x1 else -1
            sy = 1 if y0 < y1 else -1
            err = dx + dy
            while True:
                if (x0, y0) not in visited:
                    visited.add((x0, y0))
                    self.blend_pixel(x0, y0, rgba)
                if x0 == x1 and y0 == y1:
                    break
                e2 = 2 * err
                if e2 >= dy:
                    err += dy
                    x0 += sx
                if e2 <= dx:
                    err += dx
                    y0 += sy


def _png_chunk(chunk_type: bytes, data: bytes) -> bytes:
    crc = zlib.crc32(chunk_type + data) & 0xFFFFFFFF
    return struct.pack(">I", len(data)) + chunk_type + data + struct.pack(">I", crc)


def write_png_rgba(path: str, width: int, height: int, rgba_bytes: bytes) -> None:
    stride = width * 4
    raw = bytearray(height * (stride + 1))
    mv = memoryview(rgba_bytes)
    for y in range(height):
        dst = y * (stride + 1)
        raw[dst] = 0
        raw[dst + 1 : dst + 1 + stride] = mv[y * stride : (y + 1) * stride]
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
    idat = zlib.compress(bytes(raw), level=6)
    payload = (
        b"\x89PNG\r\n\x1a\n"
        + _png_chunk(b"IHDR", ihdr)
        + _png_chunk(b"IDAT", idat)
        + _png_chunk(b"IEND", b"")
    )
    parent = os.path.dirname(os.path.abspath(path))
    if parent:
        os.makedirs(parent, exist_ok=True)
    with open(path, "wb") as fh:
        fh.write(payload)


def _draw_tile(canvas: _CanvasRGBA, cx: float, cy: float, kind: str) -> None:
    top_hex, left_hex, right_hex = STONE_CITADEL[_palette_group(kind)]
    c_top = _hex_to_rgba(top_hex)
    c_left = _hex_to_rgba(left_hex)
    c_right = _hex_to_rgba(right_hex)
    edge_soft: RGBA = (15, 23, 42, 95)

    def sy(pts: Sequence[Point], dy: float) -> List[Point]:
        return [(p[0], p[1] + dy) for p in pts]

    nt, et, st, wt = (cx, cy - HALF_H), (cx + HALF_W, cy), (cx, cy + HALF_H), (cx - HALF_W, cy)
    nb, eb, sb, wb = sy((nt, et, st, wt), ELEV_STEP)

    if kind == "floor":
        slab = 4
        nf, ef, sf, wf = sy((nb, eb, sb, wb), -slab)
        canvas.fill_polygon((wf, sf, sb, wb), c_left)
        canvas.fill_polygon((sf, ef, eb, sb), c_right)
        canvas.fill_polygon((nf, ef, sf, wf), c_top)
        canvas.stroke_segments([(nf, ef), (ef, sf), (sf, wf), (wf, nf)], OUTLINE_RGBA)
        canvas.stroke_segments([(wf, wb), (sf, sb), (ef, eb), (wb, sb), (sb, eb)], edge_soft)
    elif kind == "cube":
        canvas.fill_polygon((wt, st, sb, wb), c_left)
        canvas.fill_polygon((st, et, eb, sb), c_right)
        canvas.fill_polygon((nt, et, st, wt), c_top)
        canvas.stroke_segments([(nt, et), (et, st), (st, wt), (wt, nt)], OUTLINE_RGBA)
        canvas.stroke_segments([(wt, wb), (st, sb), (et, eb), (wb, sb), (sb, eb)], edge_soft)
    elif kind == "wall":
        nw, ew, sw, ww = sy((nb, eb, sb, wb), -24)
        canvas.fill_polygon((ww, sw, sb, wb), c_left)
        canvas.fill_polygon((sw, ew, eb, sb), c_right)
        canvas.fill_polygon((nw, ew, sw, ww), c_top)
        canvas.stroke_segments([(nw, ew), (ew, sw), (sw, ww), (ww, nw)], OUTLINE_RGBA)
        canvas.stroke_segments([(ww, wb), (sw, sb), (ew, eb), (wb, sb), (sb, eb)], edge_soft)
    elif kind == "slope_n":
        canvas.fill_polygon((wt, st, sb, wb), c_left)
        canvas.fill_polygon((st, eb, sb), c_right)
        canvas.fill_polygon((wt, st, eb, nb), c_top)
        canvas.stroke_segments([(nb, eb), (eb, st), (st, wt), (wt, nb)], OUTLINE_RGBA)
        canvas.stroke_segments([(wt, wb), (st, sb), (wb, sb), (sb, eb)], edge_soft)
    elif kind == "slope_e":
        canvas.fill_polygon((wt, sb, wb), c_left)
        canvas.fill_polygon((nt, eb, sb, wt), c_top)
        canvas.stroke_segments([(nt, eb), (eb, sb), (sb, wt), (wt, nt)], OUTLINE_RGBA)
        canvas.stroke_segments([(wt, wb), (wb, sb)], edge_soft)
    elif kind == "slope_s":
        canvas.fill_polygon((sb, et, eb), c_right)
        canvas.fill_polygon((nt, et, sb, wb), c_top)
        canvas.stroke_segments([(nt, et), (et, sb), (sb, wb), (wb, nt)], OUTLINE_RGBA)
        canvas.stroke_segments([(et, eb), (sb, eb)], edge_soft)
    elif kind == "slope_w":
        canvas.fill_polygon((wb, st, sb), c_left)
        canvas.fill_polygon((st, et, eb, sb), c_right)
        canvas.fill_polygon((nb, et, st, wb), c_top)
        canvas.stroke_segments([(nb, et), (et, st), (st, wb), (wb, nb)], OUTLINE_RGBA)
        canvas.stroke_segments([(st, sb), (et, eb), (wb, sb), (sb, eb)], edge_soft)
    elif kind == "prop":
        bcx, bcy = cx, cy + ELEV_STEP
        shx, shy = HALF_W * 0.68, HALF_H * 0.68
        canvas.fill_polygon(
            [(bcx, bcy - shy), (bcx + shx, bcy), (bcx, bcy + shy), (bcx - shx, bcy)],
            SHADOW_RGBA,
        )
        px, py = HALF_W * 0.54, HALF_H * 0.54
        pnb, peb, psb, pwb = (bcx, bcy - py), (bcx + px, bcy), (bcx, bcy + py), (bcx - px, bcy)
        pnt, pet, pst, pwt = sy((pnb, peb, psb, pwb), -17)
        canvas.fill_polygon((pwt, pst, psb, pwb), c_left)
        canvas.fill_polygon((pst, pet, peb, psb), c_right)
        canvas.fill_polygon((pnt, pet, pst, pwt), c_top)
        canvas.stroke_segments([(pnt, pet), (pet, pst), (pst, pwt), (pwt, pnt)], OUTLINE_RGBA)
        canvas.stroke_segments([(pwt, pwb), (pst, psb), (pet, peb), (pwb, psb), (psb, peb)], edge_soft)


def render_png(data: Dict[str, Any], out_path: str, margin: int = 16) -> Tuple[int, int]:
    """Render a Lite 64x32 stone_citadel map (layers 0..1) to an 8-bit RGBA PNG."""
    errors = validate_map(data)
    if errors:
        raise ValueError("Invalid map: " + "; ".join(errors))
    tiles = _canonicalize_tiles(data)
    if not tiles:
        w = TILE_WIDTH + 2 * margin
        h = TILE_HEIGHT + 2 * margin
        canvas = _CanvasRGBA(w, h)
        write_png_rgba(out_path, w, h, bytes(canvas.buf))
        return (w, h)

    min_x = float("inf")
    min_y = float("inf")
    max_x = float("-inf")
    max_y = float("-inf")
    for t in tiles:
        cx, cy = project_tile(t["x"], t["y"], t["z"], 0.0, 0.0)
        top_off = -HALF_H - (8 if t["kind"] == "wall" else 4 if t["kind"] == "prop" else 0)
        min_x = min(min_x, cx - HALF_W)
        max_x = max(max_x, cx + HALF_W)
        min_y = min(min_y, cy + top_off)
        max_y = max(max_y, cy + HALF_H + ELEV_STEP)

    width = int(math.ceil(max_x - min_x)) + 2 * margin + 1
    height = int(math.ceil(max_y - min_y)) + 2 * margin + 1
    ox = margin - math.floor(min_x)
    oy = margin - math.floor(min_y)

    canvas = _CanvasRGBA(width, height)
    for t in tiles:
        cx, cy = project_tile(t["x"], t["y"], t["z"], ox, oy)
        _draw_tile(canvas, cx, cy, t["kind"])

    write_png_rgba(out_path, width, height, bytes(canvas.buf))
    return (width, height)


def _load_json(path: str) -> Any:
    with open(path, "r", encoding="utf-8") as fh:
        return json.load(fh)


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="iso_lite.py",
        description="Isometric 2:1 Blockout Studio - Lite CLI (MIT, 64x32, layers 0..1)",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_proj = sub.add_parser("project", help="Project 64x32 grid (gx, gy, z) to (cx, cy).")
    p_proj.add_argument("--gx", type=int, required=True)
    p_proj.add_argument("--gy", type=int, required=True)
    p_proj.add_argument("--z", type=int, default=0)
    p_proj.add_argument("--ox", type=float, default=0.0)
    p_proj.add_argument("--oy", type=float, default=0.0)

    p_pick = sub.add_parser("pick", help="Inverse pick screen (sx, sy) to grid (gx, gy).")
    p_pick.add_argument("--sx", type=float, required=True)
    p_pick.add_argument("--sy", type=float, required=True)
    p_pick.add_argument("--z", type=int, default=0)
    p_pick.add_argument("--ox", type=float, default=0.0)
    p_pick.add_argument("--oy", type=float, default=0.0)

    p_val = sub.add_parser("validate", help="Validate an iso_map_v1 Lite JSON map.")
    p_val.add_argument("input")

    p_png = sub.add_parser("export-png", help="Render a 64x32 stone_citadel PNG.")
    p_png.add_argument("input")
    p_png.add_argument("-o", "--output", required=True)
    p_png.add_argument("--margin", type=int, default=16)

    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = _build_parser()
    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:
        code = exc.code
        return int(code) if isinstance(code, int) else 2

    try:
        if args.command == "project":
            cx, cy = project_tile(args.gx, args.gy, args.z, args.ox, args.oy)
            print(json.dumps({"cx": cx, "cy": cy, "vertices": diamond_verts(cx, cy)}))
            return 0
        if args.command == "pick":
            gx, gy = pick_tile(args.sx, args.sy, args.z, args.ox, args.oy)
            print(json.dumps({"gx": gx, "gy": gy, "z": args.z}))
            return 0
        if args.command == "validate":
            raw = _load_json(args.input)
            errors = validate_map(raw)
            if errors:
                for err in errors:
                    print(f"ERROR: {err}", file=sys.stderr)
                return 1
            print(json.dumps({"valid": True, "name": raw["name"], "tiles": len(_canonicalize_tiles(raw))}))
            return 0
        if args.command == "export-png":
            raw = _load_json(args.input)
            w, h = render_png(raw, args.output, margin=args.margin)
            print(json.dumps({"output": args.output, "width": w, "height": h}))
            return 0
        return 2
    except (FileNotFoundError, json.JSONDecodeError, ValueError, OSError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
