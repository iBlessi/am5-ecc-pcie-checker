# SPDX-License-Identifier: MIT
"""Unit tests for am5check covering all 138 ECC pairs and 18 lane-matrix boards."""

from __future__ import annotations

import io
import json
import re
import sys
import unittest
from contextlib import redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data"
sys.path.insert(0, str(ROOT / "src"))

from am5check import cli, validator  # noqa: E402


class EccCompatibilityTests(unittest.TestCase):
    def setUp(self) -> None:
        self.catalog = validator.load_ecc_catalog(DATA_DIR)

    def test_dataset_integrity_and_sha256_excerpts(self) -> None:
        self.assertEqual(len(self.catalog["boards"]), 23)
        self.assertEqual(len(self.catalog["cpus"]), 6)
        self.assertEqual(len(self.catalog["sources"]), 159)
        source_ids = {s["id"] for s in self.catalog["sources"]}
        for s in self.catalog["sources"]:
            self.assertRegex(s["excerpt_sha256"], re.compile(r"^[0-9a-f]{64}$"))
        total_pairs = 0
        for board in self.catalog["boards"]:
            for sid in board["source_ids"]:
                self.assertIn(sid, source_ids)
            for rec in board["cpu_records"]:
                total_pairs += 1
                for sid in rec["source_ids"]:
                    self.assertIn(sid, source_ids)
        self.assertEqual(total_pairs, 138)

    def test_8700g_fails_on_all_21_asus_boards(self) -> None:
        asus_boards = [b for b in self.catalog["boards"] if b["id"].startswith("asus-")]
        self.assertEqual(len(asus_boards), 21)
        for board in asus_boards:
            res = validator.check_ecc("8700g", board["id"], data_dir=DATA_DIR)
            self.assertEqual(res["decision"], "not_documented", board["name"])
            self.assertEqual(res["ecc_udimm_validation"], "no", board["name"])
            self.assertTrue(any("monolithic APU trap" in w for w in res["warnings"]))

    def test_non_pro_8600g_fails_on_all_21_asus_boards(self) -> None:
        asus_boards = [b for b in self.catalog["boards"] if b["id"].startswith("asus-")]
        for board in asus_boards:
            res = validator.check_ecc("8600g", board["id"], data_dir=DATA_DIR)
            self.assertEqual(res["cpu_id"], "amd-ryzen-5-8600g")
            self.assertEqual(res["cpu_vendor_ecc_field"], "not_published_by_cpu_vendor")
            self.assertEqual(res["decision"], "not_documented", board["name"])
            self.assertEqual(res["ecc_udimm_validation"], "no", board["name"])

    def test_pro_8600g_passes_on_all_21_asus_boards(self) -> None:
        asus_boards = [b for b in self.catalog["boards"] if b["id"].startswith("asus-")]
        for board in asus_boards:
            res = validator.check_ecc("pro 8600g", board["id"], data_dir=DATA_DIR)
            self.assertEqual(res["cpu_id"], "amd-ryzen-5-pro-8600g")
            self.assertEqual(res["decision"], "documented_exact", board["name"])
            self.assertEqual(res["ecc_udimm_validation"], "yes", board["name"])

    def test_desktop_raphael_and_granite_ridge_pass_on_all_21_asus_boards(self) -> None:
        asus_boards = [b for b in self.catalog["boards"] if b["id"].startswith("asus-")]
        for cpu in ("9950x", "9800x3d", "7950x"):
            for board in asus_boards:
                res = validator.check_ecc(cpu, board["id"], data_dir=DATA_DIR)
                self.assertEqual(res["decision"], "documented_exact", f"{cpu} @ {board['name']}")
                self.assertEqual(res["ecc_udimm_validation"], "yes")

    def test_asrock_rack_b650d4u_stays_incomplete_evidence(self) -> None:
        for cpu in self.catalog["cpus"]:
            res = validator.check_ecc(cpu["id"], "b650d4u", data_dir=DATA_DIR)
            self.assertEqual(res["decision"], "incomplete_evidence")

    def test_gigabyte_mc13_le0_distinguishes_family_vs_undocumented_apu(self) -> None:
        for cpu in ("9950x", "9800x3d", "7950x"):
            res = validator.check_ecc(cpu, "mc13-le0", data_dir=DATA_DIR)
            self.assertEqual(res["decision"], "incomplete_evidence")
        for cpu in ("8700g", "8600g", "pro 8600g"):
            res = validator.check_ecc(cpu, "mc13-le0", data_dir=DATA_DIR)
            self.assertEqual(res["decision"], "not_documented")

    def test_ambiguous_or_unknown_queries_raise_value_error(self) -> None:
        with self.assertRaises(ValueError):
            validator.check_ecc("ryzen", "x670e-pro", data_dir=DATA_DIR)
        with self.assertRaises(ValueError):
            validator.check_ecc("9950x", "nonexistent-board", data_dir=DATA_DIR)


class LaneSharingTests(unittest.TestCase):
    def test_lane_matrix_row_count(self) -> None:
        rows = validator.load_lane_matrix(DATA_DIR)
        self.assertEqual(len(rows), 18)

    def test_crosshair_x870e_hero_splits_to_x8_with_two_m2(self) -> None:
        r1 = validator.check_lanes("crosshair x870e hero", m2_populated=1, data_dir=DATA_DIR)
        self.assertEqual(r1["gpu_lane_width"], "x16")
        self.assertFalse(r1["gpu_bifurcated"])

        r2 = validator.check_lanes("crosshair x870e hero", m2_populated=2, data_dir=DATA_DIR)
        self.assertEqual(r2["gpu_lane_width"], "x8")
        self.assertTrue(r2["gpu_bifurcated"])

    def test_aorus_elite_x870e_splits_to_x8_with_two_m2(self) -> None:
        r1 = validator.check_lanes("aorus elite wifi7", m2_populated=1, data_dir=DATA_DIR)
        self.assertFalse(r1["gpu_bifurcated"])
        r2 = validator.check_lanes("aorus elite wifi7", m2_populated=2, data_dir=DATA_DIR)
        self.assertEqual(r2["gpu_lane_width"], "x8")
        self.assertTrue(r2["gpu_bifurcated"])

    def test_msi_x870e_tomahawk_keeps_x16_and_flags_usb4_sharing(self) -> None:
        res = validator.check_lanes("mag x870e tomahawk", m2_populated=2, data_dir=DATA_DIR)
        self.assertEqual(res["gpu_lane_width"], "x16")
        self.assertFalse(res["gpu_bifurcated"])
        self.assertTrue(any("USB4 controller shares lanes" in i for i in res["impacts"]))

    def test_gigabyte_x870e_eagle_keeps_x16_at_four_m2(self) -> None:
        res = validator.check_lanes("x870e eagle wifi7", m2_populated=4, data_dir=DATA_DIR)
        self.assertEqual(res["gpu_lane_width"], "x16")
        self.assertFalse(res["gpu_bifurcated"])
        self.assertEqual(res["warnings"], [])

    def test_strix_b850_a_disables_secondary_slot_at_three_m2(self) -> None:
        res = validator.check_lanes("b850-a gaming wifi r2", m2_populated=3, data_dir=DATA_DIR)
        self.assertTrue(any("PCIEX16(G4) expansion slot disables" in i for i in res["impacts"]))

    def test_m2_overflow_warns_when_exceeding_physical_slots(self) -> None:
        res = validator.check_lanes("b850m eagle wifi6e", m2_populated=3, data_dir=DATA_DIR)
        self.assertEqual(res["m2_slots_total"], 2)
        self.assertTrue(any("exceeding" in w for w in res["warnings"]))


class CombinedAuditAndCliTests(unittest.TestCase):
    def test_combined_audit_on_overlap_board_and_strict_exit_code(self) -> None:
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = cli.main(
                ["--cpu", "8700g", "--board", "crosshair x870e hero", "--m2-populated", "2", "--json", "--strict", "--data-dir", str(DATA_DIR)]
            )
        self.assertEqual(rc, 2)
        doc = json.loads(buf.getvalue())
        self.assertEqual(doc["ecc"]["decision"], "not_documented")
        self.assertEqual(doc["lanes"]["gpu_lane_width"], "x8")

        buf2 = io.StringIO()
        with redirect_stdout(buf2):
            rc2 = cli.main(
                ["--cpu", "pro 8600g", "--board", "crosshair x870e hero", "--m2-populated", "1", "--json", "--strict", "--data-dir", str(DATA_DIR)]
            )
        self.assertEqual(rc2, 0)
        doc2 = json.loads(buf2.getvalue())
        self.assertEqual(doc2["ecc"]["decision"], "documented_exact")
        self.assertEqual(doc2["lanes"]["gpu_lane_width"], "x16")

    def test_data_files_have_zero_affiliate_urls_or_tags(self) -> None:
        banned = ("linksynergy", "techfuelhq-20", "amazon.com", "amzn.to", "tag=", "murl=", "newegg")
        for path in DATA_DIR.iterdir():
            if path.is_file():
                low = path.read_text(encoding="utf-8").lower()
                for token in banned:
                    self.assertNotIn(token, low, f"Found '{token}' in {path.name}")


if __name__ == "__main__":
    unittest.main()
