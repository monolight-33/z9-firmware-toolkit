"""host_to_wsl: Windows paths from the PowerShell launcher.

D:/x, D:\\x and C:/Users/... must all become /mnt/<drive>/...; anything else
(already-converted /mnt paths, POSIX paths, relative paths) must pass through.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # direct runs

import unittest
from pathlib import Path

import qmenu


class HostToWsl(unittest.TestCase):

    def test_forward_slash_drive(self):
        self.assertEqual(qmenu.host_to_wsl("D:/x"), Path("/mnt/d/x"))

    def test_backslash_drive(self):
        self.assertEqual(qmenu.host_to_wsl(r"D:\x"), Path("/mnt/d/x"))

    def test_mixed_separators(self):
        self.assertEqual(qmenu.host_to_wsl(r"D:\repos\nikon-fw"),
                         Path("/mnt/d/repos/nikon-fw"))

    def test_users_path(self):
        self.assertEqual(qmenu.host_to_wsl("C:/Users/csp_9/fw.bin"),
                         Path("/mnt/c/Users/csp_9/fw.bin"))
        self.assertEqual(qmenu.host_to_wsl(r"C:\Users\csp_9\fw.bin"),
                         Path("/mnt/c/Users/csp_9/fw.bin"))

    def test_drive_letter_is_lowercased(self):
        self.assertEqual(qmenu.host_to_wsl("d:/x"), Path("/mnt/d/x"))

    def test_already_converted_paths_are_unchanged(self):
        for text in ("/mnt/c/Users/x", "/root/qmenu/runs", "/tmp/x"):
            with self.subTest(path=text):
                converted = qmenu.host_to_wsl(text)
                self.assertEqual(converted, Path(text))
                self.assertIsInstance(converted, Path)

    def test_relative_path_is_unchanged(self):
        self.assertEqual(qmenu.host_to_wsl("qmenu/recipes.json"),
                         Path("qmenu/recipes.json"))