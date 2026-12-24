"""Container slicing: the real full1 container, and the classic wrong slice.

Guards:
  * qmenu image extracts 81,823,629 B with sha 1fa1a746... from the
    101,846,611 B container (eg1990 MAIN, table offset 0x8e0f4, length 81823631).
  * The documented killer: plain[offset:offset+length-2] (forgetting the 0x20
    plaintext header) produces a different sha -- the mistake that made 92/94
    writes look unapplied.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # direct runs

import hashlib
import tempfile
import unittest
from pathlib import Path

from support import (CONTAINER, CONTAINER_AVAILABLE, CONTAINER_SKIP,
                     FW_ROOT, PAYLOAD_BYTES, PAYLOAD_SHA256, qmenu,
                     run_qmenu, stdout_json)


@unittest.skipUnless(CONTAINER_AVAILABLE, CONTAINER_SKIP)
class ImageSlice(unittest.TestCase):

    def test_image_extracts_eg1990_payload(self):
        with tempfile.TemporaryDirectory(prefix="qmenu-image-") as tmp:
            out = Path(tmp) / "img"
            completed = run_qmenu("image", "--image", CONTAINER, "--out", out)
            self.assertEqual(completed.returncode, 0,
                             completed.stdout + completed.stderr)
            # resolve_image() extracts into <out>/image/ (see QMENU.md).
            payload = out / "image" / "payload.eg.bin"
            self.assertTrue(payload.is_file(), "image did not write %s" % payload)
            self.assertEqual(payload.stat().st_size, PAYLOAD_BYTES)
            self.assertEqual(qmenu.sha256_file(payload), PAYLOAD_SHA256)

            info = stdout_json(completed)
            self.assertEqual(info["payload_bytes"], PAYLOAD_BYTES)
            self.assertEqual(info["payload_sha256"], PAYLOAD_SHA256)
            self.assertTrue(info["module"].startswith("eg"),
                            "expected an eg module, got %r" % info["module"])
            self.assertEqual(info["container"], str(CONTAINER))

    def test_naive_slice_produces_a_different_sha(self):
        # The regression is in the formula, so recompute both slices from the
        # decrypted container rather than trusting qmenu's own output.
        try:
            sys.path.insert(0, str(FW_ROOT / "tool"))
            import decrypt_firmware as fw
        except ImportError as exc:  # numpy/key tooling unavailable
            self.skipTest("decrypt_firmware unavailable: %r" % (exc,))

        t1, t2, t3 = fw.load_key(str(FW_ROOT / "nikon_key.json"))
        raw = CONTAINER.read_bytes()
        plain = fw.decrypt(raw, t1, t2, t3)
        del raw
        entries = fw.parse_table(plain[fw.HDR:], limit=64)
        hits = [entry for entry in entries if str(entry[0]).startswith("eg")]
        self.assertTrue(hits, "container table has no eg module")
        name, offset, length = hits[-1]          # qmenu takes the last eg entry
        self.assertEqual(length - 2, PAYLOAD_BYTES)

        wrong = plain[offset:offset + length - 2]
        self.assertEqual(len(wrong), PAYLOAD_BYTES)
        wrong_sha = hashlib.sha256(wrong).hexdigest()
        self.assertNotEqual(wrong_sha, PAYLOAD_SHA256,
                            "naive slice unexpectedly matches the eg payload")

        # And the documented correct slice must match, so the test pins the
        # difference to the header offset and not to a stale file.
        correct = plain[fw.HDR + offset:fw.HDR + offset + length - 2]
        self.assertEqual(hashlib.sha256(correct).hexdigest(), PAYLOAD_SHA256)