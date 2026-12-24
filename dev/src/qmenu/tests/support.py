"""Shared fixtures for the qmenu offline suite.

No qemu, no network, no /root writes: everything here runs on a copy of the
repository plus (optionally) the real Z9 5.32 container.
"""
import json
import os
import subprocess
import sys
from pathlib import Path

TESTS_DIR = Path(__file__).resolve().parent
QMENU_DIR = TESTS_DIR.parent
FW_ROOT = QMENU_DIR.parent
QMENU_PY = QMENU_DIR / "qmenu.py"

if str(QMENU_DIR) not in sys.path:
    sys.path.insert(0, str(QMENU_DIR))

import qmenu  # noqa: E402  (the module under test)

# The real container is 101,846,611 B; its eg1990 MAIN payload is
# 81,823,629 B with the sha below (ported from nikon-fw/port/QMENU.md and
# re-measured on 2026-11-16).  Override with QMENU_TEST_CONTAINER if the
# firmware lives elsewhere.
CONTAINER = Path(os.environ.get(
    "QMENU_TEST_CONTAINER",
    "/mnt/c/Users/csp_9/Desktop/摄影工具/尼康z9固件版本/dsh_build/Z_9_0532_full1.bin"))
CONTAINER_BYTES = 101_846_611
PAYLOAD_BYTES = 81_823_629
PAYLOAD_SHA256 = ("1fa1a746fba3dcae1f638b4f562a24a6"
                  "ffadcfb5f81bd2fc7993b74b9c5ef52a")

# Mirrors z9_navigation_input.BINDINGS; test_recipes upgrades this to an
# equality check whenever the vendored engine can be imported.
SUPPORTED_KEYS = ("down", "left", "menu", "ok", "release-mode", "right", "up")

CONTAINER_AVAILABLE = CONTAINER.is_file() and CONTAINER.stat().st_size == CONTAINER_BYTES
CONTAINER_SKIP = (
    "real Z9 5.32 container not present at %s (expected %d B); set "
    "QMENU_TEST_CONTAINER to run the slicing test" % (CONTAINER, CONTAINER_BYTES))


def run_qmenu(*argv, timeout=600):
    """Run qmenu.py as a subprocess exactly the way a user would."""
    return subprocess.run(
        [sys.executable, str(QMENU_PY), *[str(arg) for arg in argv]],
        capture_output=True, text=True, timeout=timeout)


def write_json(path, payload):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n",
                    encoding="utf-8")
    return path


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def stdout_json(completed):
    """qmenu prints progress lines (and stderr noise) around the JSON payload."""
    text = completed.stdout
    start = text.find("{")
    if start < 0:
        raise AssertionError("no JSON object in stdout:\n%s\nstderr:\n%s"
                             % (completed.stdout, completed.stderr))
    return json.loads(text[start:])
