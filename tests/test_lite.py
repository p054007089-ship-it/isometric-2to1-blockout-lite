"""Automated unit tests for Isometric 2:1 Blockout Studio Lite CLI (MIT)."""

from __future__ import annotations

import json
import os
import re
import struct
import subprocess
import sys
import tempfile
import unittest
import zlib

LITE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MAPS_DIR = os.path.join(LITE_DIR, "maps")
LITE_PATH = os.path.join(LITE_DIR, "iso_lite.py")

if LITE_DIR not in sys.path:
    sys.path.insert(0, LITE_DIR)

import iso_lite  # noqa: E402


def _parse_png(data: bytes):
    assert data[:8] == b"\x89PNG\r\n\x1a\n"
    pos = 8
    header = None
    idat_parts = []
    seen_iend = False
    while pos < len(data):
        (length,) = struct.unpack(">I", data[pos : pos + 4])
        ctype = data[pos + 4 : pos + 8]
        payload = data[pos + 8 : pos + 8 + length]
        (crc_stored,) = struct.unpack(">I", data[pos + 8 + length : pos + 12 + length])
        assert crc_stored == (zlib.crc32(ctype + payload) & 0xFFFFFFFF)
        if ctype == b"IHDR":
            header = struct.unpack(">IIBBBBB", payload)
        elif ctype == b"IDAT":
            idat_parts.append(payload)
        elif ctype == b"IEND":
            seen_iend = True
            break
        pos += 12 + length
    assert seen_iend and header is not None
    w, h, bd, ct, _, _, _ = header
    assert bd == 8 and ct == 6
    raw = zlib.decompress(b"".join(idat_parts))
    stride = w * 4
    rgba = bytearray(w * h * 4)
    for y in range(h):
        rgba[y * stride : (y + 1) * stride] = raw[y * (stride + 1) + 1 : (y + 1) * (stride + 1)]
    return header, bytes(rgba)


def _run_cli(*args: str):
    return subprocess.run(
        [sys.executable, "-I", "-B", LITE_PATH, *args],
        capture_output=True,
        text=True,
        check=False,
    )


def _load_entry_map():
    with open(os.path.join(MAPS_DIR, "courtyard_entry.json"), "r", encoding="utf-8") as fh:
        return json.load(fh)


class TestIsoLite(unittest.TestCase):
    def test_01_projection_and_pick_roundtrip(self):
        for z in (0, 1):
            for gx in range(5):
                for gy in range(5):
                    cx, cy = iso_lite.project_tile(gx, gy, z, 160.0, 80.0)
                    self.assertEqual(cx, 160.0 + (gx - gy) * 32)
                    self.assertEqual(cy, 80.0 + (gx + gy) * 16 - z * 16)
                    for dx, dy in ((0, 0), (12, 0), (-12, 0), (0, 6), (0, -6)):
                        self.assertEqual(iso_lite.pick_tile(cx + dx, cy + dy, z, 160.0, 80.0), (gx, gy))

    def test_02_courtyard_entry_validates_and_single_map_only(self):
        files = sorted(f for f in os.listdir(MAPS_DIR) if f.endswith(".json"))
        self.assertEqual(files, ["courtyard_entry.json"])
        m = _load_entry_map()
        self.assertEqual(iso_lite.validate_map(m), [])
        self.assertEqual((m["width"], m["height"]), (8, 8))
        self.assertEqual((m["tile_width"], m["tile_height"]), (64, 32))
        self.assertEqual(m["max_layers"], 2)
        self.assertEqual(m["palette"], "stone_citadel")
        self.assertLessEqual(max(t["z"] for t in m["tiles"]), 1)

    def test_03_rejects_elevation_ge_2(self):
        m = _load_entry_map()
        m["tiles"] = list(m["tiles"]) + [{"x": 0, "y": 0, "z": 2, "kind": "cube"}]
        errs = iso_lite.validate_map(m)
        self.assertTrue(any("0..1" in e for e in errs), errs)
        with self.assertRaises(ValueError):
            iso_lite.project_tile(0, 0, 2)
        with self.assertRaises(ValueError):
            iso_lite.pick_tile(0, 0, 2)

        m_layers = _load_entry_map()
        m_layers["max_layers"] = 3
        errs2 = iso_lite.validate_map(m_layers)
        self.assertTrue(any("max_layers" in e for e in errs2), errs2)

    def test_04_rejects_non_64x32_tile_sizes_and_other_palettes(self):
        for tw, th in ((32, 16), (128, 64), (48, 24)):
            m = _load_entry_map()
            m["tile_width"] = tw
            m["tile_height"] = th
            errs = iso_lite.validate_map(m)
            self.assertTrue(any("64x32" in e for e in errs), errs)

        other_pal = "_".join(["moss", "ruins"])
        m2 = _load_entry_map()
        m2["palette"] = other_pal
        errs2 = iso_lite.validate_map(m2)
        self.assertTrue(any("stone_citadel" in e for e in errs2), errs2)

    def test_05_export_png_valid_rgba(self):
        with tempfile.TemporaryDirectory() as tmp:
            out_png = os.path.join(tmp, "entry.png")
            res = _run_cli("export-png", os.path.join(MAPS_DIR, "courtyard_entry.json"), "-o", out_png)
            self.assertEqual(res.returncode, 0, res.stderr)
            with open(out_png, "rb") as fh:
                header, rgba = _parse_png(fh.read())
            self.assertGreater(header[0], 200)
            self.assertGreater(header[1], 150)
            self.assertGreater(sum(1 for a in rgba[3::4] if a == 255), 3000)

    def test_06_cli_exit_codes_and_blocks_extra_commands(self):
        res_ok = _run_cli("validate", os.path.join(MAPS_DIR, "courtyard_entry.json"))
        self.assertEqual(res_ok.returncode, 0, res_ok.stderr)

        with tempfile.TemporaryDirectory() as tmp:
            bad = os.path.join(tmp, "bad.json")
            m = _load_entry_map()
            m["tile_width"] = 128
            m["tile_height"] = 64
            with open(bad, "w", encoding="utf-8") as fh:
                json.dump(m, fh)
            res_err = _run_cli("validate", bad)
            self.assertEqual(res_err.returncode, 1)

        blocked_cmds = [
            "-".join(["export", "godot"]),
            "-".join(["export", "unity"]),
            "-".join(["export", "collision"]),
            "-".join(["export", "atlas"]),
            "".join(["ba", "tch"]),
            "".join(["so", "rt"]),
        ]
        for cmd in blocked_cmds:
            res = _run_cli(cmd)
            self.assertEqual(res.returncode, 2, f"Expected Lite to reject {cmd!r}")

    def test_07_zero_pro_leakage(self):
        tokens = [
            "-".join(["export", "godot"]),
            "_".join(["export", "godot"]),
            "-".join(["export", "unity"]),
            "_".join(["export", "unity"]),
            "-".join(["export", "collision"]),
            "_".join(["export", "collision"]),
            "-".join(["export", "atlas"]),
            "_".join(["export", "atlas"]),
            "_".join(["render", "atlas"]),
            "".join(["ba", "tch"]),
            "_".join(["moss", "ruins"]),
            "_".join(["sand", "mesa"]),
            "_".join(["slate", "foundry"]),
            "_".join(["courtyard", "keep"]),
            "_".join(["twin", "ramps", "gate"]),
            "_".join(["ziggurat", "steps"]),
            "_".join(["foundry", "catwalk"]),
            "_".join(["watchtower", "bridge"]),
            "_".join(["sunken", "oasis"]),
        ]
        with open(LITE_PATH, "r", encoding="utf-8") as fh:
            lite_src = fh.read().lower()
        for tok in tokens:
            self.assertNotIn(tok, lite_src, f"Pro token leaked into iso_lite.py: {tok!r}")

    def test_08_hygiene_no_trademarks_cjk_or_pii(self):
        forbidden = [
            "".join(["ti", "led"]),
            "".join(["ld", "tk"]),
            "".join(["ase", "prite"]),
            "".join(["photo", "shop"]),
            "".join(["st", "eam"]),
            "".join(["fig", "ma"]),
            "".join(["can", "va"]),
            "".join(["ex", "cel"]),
        ]
        cjk_re = re.compile(r"[\u4e00-\u9fff\u3000-\u303f\uff00-\uffef]")
        email_re = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
        for path in (
            LITE_PATH,
            os.path.join(MAPS_DIR, "courtyard_entry.json"),
            os.path.join(LITE_DIR, "LICENSE"),
            os.path.join(LITE_DIR, "LICENSE-ART-CC0.txt"),
            os.path.join(LITE_DIR, "tests", "test_lite.py"),
        ):
            with open(path, "r", encoding="utf-8") as fh:
                text = fh.read()
            low = text.lower()
            for term in forbidden:
                self.assertIsNone(
                    re.search(rf"\b{term}\b", low),
                    f"{term!r} in {os.path.basename(path)}",
                )
            pro_tm = " ".join(["isometric", "tileset", "pro"])
            self.assertNotIn(pro_tm, low, f"Forbidden trademark in {os.path.basename(path)}")
            self.assertIsNone(cjk_re.search(text), f"CJK in {os.path.basename(path)}")
            self.assertIsNone(email_re.search(text), f"PII email in {os.path.basename(path)}")
            self.assertNotIn("/" + "Users/", text)
            self.assertNotIn("/" + "Volumes/", text)


if __name__ == "__main__":
    unittest.main()
