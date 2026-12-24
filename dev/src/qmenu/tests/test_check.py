"""check semantics and process exit codes.

A synthetic run directory (qmenu_report.json + run/menu_dump.json + ocr.json)
is evaluated with the real qmenu.py check subcommand.  Four behaviours are
pinned:
  * a well-formed plan passes and exits 0;
  * a missing OCR word fails and exits 1;
  * an unknown expectation key fails (a plan bug must never be a silent PASS);
  * a payload_sha256 mismatch fails and exits 1.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # direct runs

import tempfile
import unittest
from pathlib import Path

from support import PAYLOAD_SHA256, read_json, run_qmenu, write_json

SCREEN_A = "a" * 64
SCREEN_B = "b" * 64


class CheckSemantics(unittest.TestCase):

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix="qmenu-check-")
        self.root = Path(self._tmp.name)
        self.addCleanup(self._tmp.cleanup)
        write_json(self.root / "qmenu_report.json", {
            "qmenu": 1,
            "result": "ok",
            "image": {"payload_sha256": PAYLOAD_SHA256,
                      "payload_bytes": 81823629},
            "unmodeled_mmio": {"count": 0, "first": []},
            "frames": [],
        })
        write_json(self.root / "run" / "menu_dump.json", {
            "mode": "actions",
            "firmware_sha256": PAYLOAD_SHA256,
            "steps": [
                {"label": "000-down",
                 "observation": {"screen_sha256": SCREEN_A,
                                 "painted_pixels": 50000, "values": {}}},
                {"label": "001-ok",
                 "observation": {"screen_sha256": SCREEN_B,
                                 "painted_pixels": 40000, "values": {}}},
            ],
        })
        write_json(self.root / "ocr.json", {
            "lang": "eng",
            "frames": 2,
            "rows": [
                {"frame": "run/000-down.png",
                 "ocr": {"text": "PHOTO SHOOTING MENU\nFile naming",
                         "lines": ["PHOTO SHOOTING MENU", "File naming"]}},
                {"frame": "run/001-ok.png",
                 "ocr": {"text": "Image area", "lines": ["Image area"]}},
            ],
        })

    def run_check(self, checks, plan_name="plan.json"):
        plan = write_json(self.root / plan_name,
                          {"name": Path(plan_name).stem, "checks": checks})
        return run_qmenu("check", "--dir", self.root, "--plan", plan)

    def check_summary(self):
        return read_json(self.root / "check.json")

    # -- PASS ---------------------------------------------------------------
    def test_good_plan_passes_with_exit_code_zero(self):
        completed = self.run_check([
            {"name": "engine-framing",
             "expect": {"result": "ok", "frames_min": 2,
                        "distinct_frames_min": 2}},
            {"name": "panel",
             "expect": {"painted_min": 2000, "unmodeled_max": 0}},
            {"name": "ocr",
             "expect": {"ocr_contains_any": ["photo shooting menu", "File naming"],
                        "ocr_absent": ["PIXEL SHIFT"]}},
            {"name": "image",
             "expect": {"payload_sha256": PAYLOAD_SHA256}},
        ])
        self.assertEqual(completed.returncode, 0,
                         completed.stdout + completed.stderr)
        summary = self.check_summary()
        self.assertEqual(summary["checks"], 4)
        self.assertEqual(summary["passed"], 4)
        self.assertEqual(summary["failed"], [])
        self.assertEqual(summary["frames"], 2)
        self.assertEqual(summary["distinct_frames"], 2)
        self.assertEqual(summary["ocr_frames"], 2)

    # -- FAIL: OCR word missing --------------------------------------------
    def test_missing_ocr_word_fails_with_exit_code_one(self):
        completed = self.run_check([
            {"name": "ocr-missing",
             "expect": {"ocr_contains_any": ["SENSOR PIXEL SHIFT"]}},
        ], plan_name="plan-ocr.json")
        self.assertEqual(completed.returncode, 1,
                         completed.stdout + completed.stderr)
        summary = self.check_summary()
        self.assertEqual(summary["passed"], 0)
        self.assertEqual(len(summary["failed"]), 1)
        reasons = " ".join(summary["failed"][0]["reasons"])
        self.assertIn("OCR lacks any of", reasons)
        self.assertIn("SENSOR PIXEL SHIFT", reasons)

    # -- FAIL: unknown expectation key -------------------------------------
    def test_unknown_expectation_key_fails(self):
        completed = self.run_check([
            {"name": "bad-plan",
             "expect": {"sharpness_min": 3}},
        ], plan_name="plan-unknown.json")
        self.assertEqual(completed.returncode, 1,
                         completed.stdout + completed.stderr)
        summary = self.check_summary()
        self.assertEqual(summary["failed"][0]["name"], "bad-plan")
        reasons = " ".join(summary["failed"][0]["reasons"])
        self.assertIn("unknown expectation key", reasons)
        self.assertIn("sharpness_min", reasons)

    # -- FAIL: wrong payload sha -------------------------------------------
    def test_payload_sha_mismatch_fails(self):
        completed = self.run_check([
            {"name": "wrong-image",
             "expect": {"payload_sha256": "0" * 64}},
        ], plan_name="plan-sha.json")
        self.assertEqual(completed.returncode, 1,
                         completed.stdout + completed.stderr)
        summary = self.check_summary()
        reasons = " ".join(summary["failed"][0]["reasons"])
        self.assertIn("payload sha256 differs from the plan", reasons)