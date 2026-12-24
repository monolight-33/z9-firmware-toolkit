"""tree rendering: dump-all walk -> Markdown.

Guards the shape of the menu map a human reads: key path, 12-char screen hash,
RAM values, OCR text, and the hard failure when there is no dump to render.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # direct runs

import tempfile
import unittest
from pathlib import Path

from support import read_json, run_qmenu, write_json

SCREEN_A = "0123456789abcdef" + "0" * 48
SCREEN_B = "fedcba9876543210" + "0" * 48
REPORT_SHA = "c0ffee" * 10 + "c0ff"


def dump_payload():
    return {
        "mode": "dump-all",
        "steps": [],
        "dump": {
            "nodes": [
                {"index": 0, "depth": 0,
                 "path": [{"key": "down"}],
                 "screen_sha256": SCREEN_A,
                 "values": {"menu_bank": 3, "page": 4660},
                 "returned_from_menu": True, "menu_opened": True},
                {"index": 1, "depth": 1,
                 "path": [{"key": "down"}, {"key": "ok"}],
                 "screen_sha256": SCREEN_B,
                 "values": {"menu_bank": 4},
                 "returned_from_menu": True, "menu_opened": True},
            ],
            "edges": [
                {"parent": None, "key": "down", "child": 0,
                 "screen_changed": True},
                {"parent": 0, "key": "ok", "child": 1,
                 "screen_changed": False},
            ],
            "summary": {"mode": "dump-all", "nodes": 2, "edges": 2,
                        "screens": 2, "max_depth": 1},
        },
    }


class TreeRender(unittest.TestCase):

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix="qmenu-tree-")
        self.root = Path(self._tmp.name)
        self.addCleanup(self._tmp.cleanup)
        write_json(self.root / "run" / "menu_dump.json", dump_payload())
        write_json(self.root / "qmenu_report.json", {
            "result": "ok",
            "image": {"payload_sha256": REPORT_SHA},
        })
        write_json(self.root / "ocr.json", {
            "lang": "eng", "frames": 2,
            "rows": [
                {"frame": "run/d0-000-down.png",
                 "ocr": {"text": "PHOTO SHOOTING MENU\nShooting menu bank",
                         "lines": ["PHOTO SHOOTING MENU", "Shooting menu bank"]}},
                {"frame": "run/d1-001-ok.png",
                 "ocr": {"text": "File naming", "lines": ["File naming"]}},
            ],
        })

    def test_renders_paths_hashes_ram_and_ocr(self):
        completed = run_qmenu("tree", "--dir", self.root)
        self.assertEqual(completed.returncode, 0,
                         completed.stdout + completed.stderr)
        out = completed.stdout
        self.assertIn("- image: `" + REPORT_SHA + "`", out)
        self.assertIn("- nodes: 2, screens: 2", out)
        self.assertIn("OCR: attached", out)
        # key path + 12-char sha prefix
        self.assertIn("`down` 0123456789ab", out)
        self.assertIn("`down ok` fedcba987654", out)
        # RAM values, sorted by global name
        self.assertIn("ram: menu_bank=3, page=4660", out)
        # OCR text attached per node
        self.assertIn("PHOTO SHOOTING MENU", out)
        self.assertIn("File naming", out)
        # the second edge did not change the panel
        self.assertIn("unchanged", out)
        # item names are never invented
        self.assertIn("Item names are not read from the LCD", out)

    def test_out_writes_markdown_file(self):
        target = self.root / "docs" / "menu_map.md"
        completed = run_qmenu("tree", "--dir", self.root, "--out", target)
        self.assertEqual(completed.returncode, 0,
                         completed.stdout + completed.stderr)
        self.assertTrue(target.is_file())
        text = target.read_text(encoding="utf-8")
        self.assertIn("`down ok`", text)
        self.assertIn("PHOTO SHOOTING MENU", text)
        self.assertNotIn("# menu tree", completed.stdout)

    def test_missing_dump_fails_loudly(self):
        with tempfile.TemporaryDirectory(prefix="qmenu-tree-empty-") as tmp:
            empty = Path(tmp) / "empty-run"
            empty.mkdir()
            completed = run_qmenu("tree", "--dir", empty)
            self.assertNotEqual(completed.returncode, 0)
            self.assertIn("no dump", completed.stderr)

    def test_dump_without_nodes_fails_loudly(self):
        with tempfile.TemporaryDirectory(prefix="qmenu-tree-nonodes-") as tmp:
            empty = Path(tmp) / "empty-dump"
            write_json(empty / "run" / "menu_dump.json",
                       {"dump": {"nodes": [], "edges": []}})
            completed = run_qmenu("tree", "--dir", empty)
            self.assertNotEqual(completed.returncode, 0)
            self.assertIn("no nodes", completed.stderr)