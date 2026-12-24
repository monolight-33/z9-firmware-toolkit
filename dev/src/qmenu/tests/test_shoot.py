"""qmenu shoot: the burst driver argv and the pixel-region hash must stay pinned."""
import argparse
import hashlib
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

import qmenu  # noqa: E402


def shoot_args(**over):
    base = dict(name=None, drive_mode="c15", hold_seconds=6.0, bursts=1,
                seconds=900, menu_actions=None, release_mode_actions=None,
                profile=None, burst_arg=[], qemu="/opt/qemu-system-aarch64",
                raw="/data/z9-14bit.raw")
    base.update(over)
    return argparse.Namespace(**base)


IMAGE = dict(payload="/tmp/payload.eg.bin")


class BurstCommand(unittest.TestCase):
    def test_default_name_and_payload(self):
        argv = qmenu.burst_command(shoot_args(), IMAGE, "/tmp/out")
        self.assertIn("--name", argv)
        self.assertEqual(argv[argv.index("--name") + 1], "z9-qmenu")
        self.assertEqual(argv[argv.index("--firmware") + 1], IMAGE["payload"])
        self.assertEqual(argv[argv.index("--output") + 1], "/tmp/out/burst")

    def test_drive_mode_bounds_are_forwarded(self):
        for mode in ("c15", "c30", "ch"):
            argv = qmenu.burst_command(shoot_args(drive_mode=mode), IMAGE, "/tmp/out")
            self.assertEqual(argv[argv.index("--drive-mode") + 1], mode)

    def test_optional_groups_only_when_given(self):
        argv = qmenu.burst_command(shoot_args(), IMAGE, "/tmp/out")
        for flag in ("--menu-actions", "--release-mode-actions", "--profile"):
            self.assertNotIn(flag, argv)

    def test_burst_arg_is_repeatable_and_appended_last(self):
        argv = qmenu.burst_command(shoot_args(burst_arg=["--ccomp-gpio",
                                                         "--skip-drive-mode-write"]),
                                   IMAGE, "/tmp/out")
        self.assertEqual(argv[-2:], ["--ccomp-gpio", "--skip-drive-mode-write"])
        self.assertEqual(argv[argv.index("--hold-seconds") + 1], "6.0")

    def test_hold_seconds_survives_float_formatting(self):
        argv = qmenu.burst_command(shoot_args(hold_seconds=0.5), IMAGE, "/tmp/out")
        self.assertEqual(argv[argv.index("--hold-seconds") + 1], "0.5")


class CardReport(unittest.TestCase):
    def setUp(self):
        import tempfile
        self.tmp = Path(tempfile.mkdtemp())

    def test_nef_rows_carry_pixel_region_sha(self):
        data = bytes(0x100000) + b"\x11" * 4096
        (self.tmp / "DSC_0001.NEF").write_bytes(data)
        (self.tmp / "notes.txt").write_text("ignored")
        rows = qmenu.nef_report(self.tmp)
        self.assertEqual([row["name"] for row in rows], ["DSC_0001.NEF"])
        self.assertEqual(rows[0]["bytes"], len(data))
        self.assertEqual(rows[0]["sha256"], hashlib.sha256(data).hexdigest())
        self.assertEqual(rows[0]["pixels_sha256"],
                         hashlib.sha256(data[0x100000:]).hexdigest())

    def test_small_file_has_no_pixel_hash(self):
        (self.tmp / "clip.MOV").write_bytes(b"x" * 32)
        rows = qmenu.nef_report(self.tmp)
        self.assertEqual(len(rows), 1)
        self.assertNotIn("pixels_sha256", rows[0])


if __name__ == "__main__":
    unittest.main()
