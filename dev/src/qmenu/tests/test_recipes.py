"""recipes.json: every entry must be parseable, and hypotheses stay marked.

The recipe table is the one place where a guess could masquerade as a
measurement, so the test also enforces the evidence/unverified convention.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # direct runs

import json
import re
import unittest

import qmenu
from support import SUPPORTED_KEYS

REPEAT = re.compile(r"([a-z]+)\*(\d+)")


def token_count(text):
    total = 0
    for token in [part.strip() for part in str(text).split(",") if part.strip()]:
        match = REPEAT.fullmatch(token)
        total += int(match.group(2)) if match else 1
    return total


class RecipeTable(unittest.TestCase):

    def setUp(self):
        self.recipes = qmenu.load_recipes()

    def test_ships_the_measured_recipes(self):
        self.assertGreater(len(self.recipes), 0)
        for name in ("photo/menu", "photo/pixel_shift_subpage", "video/menu"):
            self.assertIn(name, self.recipes)

    def test_every_recipe_actions_parse(self):
        for name, row in sorted(self.recipes.items()):
            with self.subTest(recipe=name):
                self.assertIn("actions", row)
                text = row["actions"]
                self.assertIsInstance(text, str)
                self.assertTrue(text.strip())
                actions = qmenu.expand_actions(text, set(SUPPORTED_KEYS))
                self.assertEqual(len(actions), token_count(text))
                self.assertTrue(1 <= len(actions) <= 512)
                for action in actions:
                    self.assertIn(action, SUPPORTED_KEYS)

    def test_down_star_eight_expands_to_eight_contacts(self):
        self.assertEqual(qmenu.expand_actions("down*8", set(SUPPORTED_KEYS)),
                         ["down"] * 8)
        photo_menu = self.recipes["photo/menu"]["actions"]
        expanded = qmenu.expand_actions(photo_menu, set(SUPPORTED_KEYS))
        self.assertEqual(expanded, ["menu", "menu"] + ["down"] * 8 + ["ok"])

    def test_every_recipe_has_note_and_evidence_or_unverified_marker(self):
        for name, row in sorted(self.recipes.items()):
            with self.subTest(recipe=name):
                self.assertTrue(str(row.get("note", "")).strip(),
                                "%s has no note" % name)
                evidence = str(row.get("evidence", "")).strip()
                marked = "unverified" in json.dumps(row).lower()
                self.assertTrue(
                    marked or evidence,
                    "%s has neither measured evidence nor an unverified marker"
                    % name)

    def test_file_type_recipe_carries_measured_evidence(self):
        row = self.recipes.get("video/file_type_rows")
        self.assertIsNotNone(row, "video/file_type_rows disappeared")
        self.assertIn("down*5", str(row.get("actions", "")),
                      "file_type_rows must keep the measured down*5 offset")
        self.assertIn("measured", json.dumps(row).lower(),
                      "file_type_rows must point at measured evidence")

    def test_supported_keys_match_the_vendored_engine(self):
        try:
            engine = qmenu.import_engine()
        except Exception as exc:  # z9m tools absent on this machine
            self.skipTest("vendored engine not importable here: %r" % (exc,))
        self.assertEqual(set(engine.BINDINGS), set(SUPPORTED_KEYS),
                         "engine.BINDINGS drifted from the documented key set")


class ExpandActions(unittest.TestCase):
    KEYS = set(SUPPORTED_KEYS)

    def test_lists_repeats_and_whitespace(self):
        self.assertEqual(
            qmenu.expand_actions("menu, menu ,down*8,ok", self.KEYS),
            ["menu", "menu"] + ["down"] * 8 + ["ok"])

    def test_unknown_key_is_rejected(self):
        with self.assertRaises(SystemExit) as caught:
            qmenu.expand_actions("menu,turbo", self.KEYS)
        self.assertIn("unsupported key", str(caught.exception))
        self.assertIn("turbo", str(caught.exception))

    def test_contact_count_bounds(self):
        for text in ("", "down*0", "down*513"):
            with self.subTest(text=text):
                with self.assertRaises(SystemExit):
                    qmenu.expand_actions(text, self.KEYS)

    def test_huge_repeat_is_rejected_without_allocating(self):
        # Regression: the list used to be materialised before the 1..512 guard,
        # so a typo like down*1000000000 tried to allocate gigabytes of
        # pointers instead of failing cleanly.
        with self.assertRaises(SystemExit) as caught:
            qmenu.expand_actions("down*1000000000", self.KEYS)
        self.assertIn("1..512 contacts per run (got 1000000000)",
                      str(caught.exception))

    def test_unsupported_key_inside_repeat_is_named(self):
        with self.assertRaises(SystemExit) as caught:
            qmenu.expand_actions("turbo*8", self.KEYS)
        self.assertIn("unsupported key 'turbo'", str(caught.exception))

    def test_total_counts_expanded_repeats(self):
        with self.assertRaises(SystemExit) as caught:
            qmenu.expand_actions("down*300,down*300", self.KEYS)
        self.assertIn("(got 600)", str(caught.exception))