#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Verify Z9 feature menus: walk a menu entry and dump every selectable value.

Reuses the existing infrastructure instead of a second stack:

* run.PreparedGuest (guest.py + boot.py + parameter/init fixtures) for the boot
* z9_navigation_input.states for the original MCU key contact records
* service_z9_mcu.Peer for the continuous MCU transport (TX/RX clocks)
* QMP hmp "xp /1xw 0x..." and qtest reads for the menu value globals in RAM
* QMP screendump for LCD evidence and screen identity

The payload, the built binary and guest RAM are never modified: every input
below is an external MCU contact, every value is read-only.

Value globals: the brief listed the 0xA00000000 plane
(G_QTYPE 0xA04A81248, G_QGRADE 0xA04A8124C, G_QSTAR 0xA04A81250,
G_RAWREC 0xA04A81258, G_MODE 0xA03D9D218).  Measured on this build those
addresses read 0 from both HMP "xp /1xw" and qtest: the payload is a flat
AArch64 image loaded at 0x40000000 (its code sits at 0x40C00000, the guest PC
runs at 0x40c1f750), so the briefing's plane has no counterpart here, and
0x44A81248 (base + file offset 0x4A81248, an all-zero .bss range in the
payload) never moves either.  The read path stays because it becomes the value
source the moment a live address is found; --discover finds one:

    --discover --ram-base 0x44a80000 --ram-size 0x10000 --diff-limit 40

prints every dword that moves around one key contact.  Until such a word is
found, --options (press down N times, fold the settled LCD frames) is the
honest option-count evidence: N distinct frames = N selectable values, each
with a screenshot hash and a virtual-clock timestamp.

Two guest quirks shaped this file:

* Unmapped addresses poison the run.  service_z9_mcu raises
  "strict device fault before MCU clock" as soon as "Z9_UNKNOWN" appears in the
  guest log, and that log accumulates, so a single probe of an unmapped address
  kills every later pump.  Keep probes inside mapped RAM (0x40000000-0x44E00000
  is safe) and let note_unmodeled() downgrade the marker to a counted warning.
* The menu needs two MENU contacts to open, and keys pressed during the open
  animation are swallowed, so every contact settles on a stable frame first.

Usage:
    check_feature_menus.py --firmware /root/fw/Z_9_0532_control.eg.bin \\
        --profile tools/capture-profile.json \\
        --path "拍摄菜单/图像品质" --seconds 300 --output /root/out/menu-1
    check_feature_menus.py --firmware ... --dump-all --seconds 600 --output /root/out/dump-1
"""
import argparse
import hashlib
import json
import re
import sys
import time
from contextlib import ExitStack
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import run as runner                                    # noqa: E402  (tools/ reuse)
from boot import boot                                   # noqa: E402
from capture_support import output_path                 # noqa: E402
from guest import ROOT                                  # noqa: E402
from probe import sha                                   # noqa: E402
from service_z9_mcu import Peer                         # noqa: E402
from service_serial8 import WritePeer                   # noqa: E402
from z9_global1_boundary_input import Peer as BoundaryPeer   # noqa: E402
from z9_navigation_input import BINDINGS, states as navigation_states  # noqa: E402
from PIL import Image                                   # noqa: E402

DEFAULT_GLOBALS = (
    ("G_QTYPE", 0xA04A81248),
    ("G_QGRADE", 0xA04A8124C),
    ("G_QSTAR", 0xA04A81250),
    ("G_RAWREC", 0xA04A81258),
    ("G_MODE", 0xA03D9D218),
    ("screen_index", 0xA0330DE30),
)

# Navigation recipes measured on the control payload; a longer table can be
# kept next to this file in menu_paths.json without touching the tool.
BUILTIN_PATHS = {
    # Profile-proven PHOTO-menu prefix from tools/capture-profile.json
    "拍摄菜单": "menu,menu,down*8,ok",
    "拍摄菜单/图像品质": "menu,menu,down*8,ok,up,ok",
    "PHOTO/ImageQuality": "menu,menu,down*8,ok,up,ok",
}

MVP_ACTIONS = "menu,menu,down*8,ok,up,ok"


def progress(message):
    print("[%s] %s" % (time.strftime("%H:%M:%S"), message), flush=True)


def painted_pixels(frame):
    """Pixels brighter than the black background, used to tell a drawn UI from
    an empty panel without recognising any text."""
    histogram = frame.convert("L").histogram()
    return sum(histogram[8:])


def parse_xp(reply):
    match = re.search(r":\s*(0x[0-9a-fA-F]+)", reply or "")
    if not match:
        raise ValueError("unexpected HMP xp reply: %r" % reply)
    return int(match.group(1), 16)


def expand_actions(text):
    actions = []
    for token in text.split(","):
        token = token.strip()
        if not token:
            continue
        repeat = re.fullmatch(r"([a-z]+)\*(\d+)", token)
        if repeat:
            actions += [repeat.group(1)] * int(repeat.group(2))
        else:
            actions.append(token)
    for action in actions:
        if action not in BINDINGS:
            raise ValueError("unsupported action %r (use %s)" % (action, ", ".join(BINDINGS)))
    if not 1 <= len(actions) <= 512:
        raise ValueError("1..512 actions required")
    return actions


def load_paths():
    table = dict(BUILTIN_PATHS)
    extra = HERE / "menu_paths.json"
    if extra.exists():
        table.update(json.loads(extra.read_text()))
    return table


def path_actions(path):
    table = load_paths()
    key = path.strip().strip("/")
    if key in table:
        return expand_actions(table[key])
    similar = [name for name in table if name.endswith("/" + key) or key.endswith("/" + name)]
    raise SystemExit("unknown menu path %r; known: %s%s" % (
        path, sorted(table), ("; similar: " + str(similar)) if similar else ""))


class MenuSession:
    """One owned emulator, driven only through original MCU key contacts."""

    def __init__(self, args, out):
        self.args, self.out = args, out
        self.globals = args.globals
        self.steps = []
        self.stack = ExitStack()
        self.planned = []
        self._written = 0
        self.started = time.monotonic()
        self.unmodeled = []
        self.unmodeled_count = 0
        self.extras = {}
        self.deadline = self.started + args.seconds
        self.stopped_for_budget = False

    # -- lifecycle ---------------------------------------------------------
    def __enter__(self):
        args = self.args
        self.g = self.stack.enter_context(
            runner.Guest(args.firmware, args.qemu, args.raw, self.out))
        boot(self.g, progress)
        self.peer = Peer(self.g, limit_frames=1024, config_reply=True, all_mode_replies=True)
        self.clock = BoundaryPeer(self.g, 33, auxiliary_masked=True)
        self.spi8 = WritePeer(self.g)
        self.spi9 = WritePeer(self.g, channel=9, wire_bits=9, allow_dummy_rx=True)
        progress("Waiting for the original shooting UI on the LCD")
        self.wait_until(self.ui_ready, args.liveview_timeout, "shooting UI")
        progress("Shooting UI ready: %s" % json.dumps(self.ui_state))
        # The wall-clock budget only covers interaction: boot may take any time.
        self.deadline = time.monotonic() + args.seconds
        return self

    def __exit__(self, *exc):
        try:
            if getattr(self, "peer", None):
                # run.py closes its peer while the guest is held still; the
                # close path peeks at the modeled breakpoints over GDB.
                self.g.qmp.command("stop")
                try:
                    self.peer.close()
                except Exception as exc:
                    progress("peer close reported %r (results already written)" % (exc,))
        finally:
            self.stack.close()

    # -- guest helpers -----------------------------------------------------
    def grab_frame(self, ppm):
        """Screendump the original LCD while the guest is held still."""
        self.g.qmp.command("stop")
        try:
            self.g.qmp.command("screendump", filename=str(ppm))
            with Image.open(ppm) as image:
                frame = image.convert("RGB")
        finally:
            self.g.qmp.command("cont")
        return frame

    def ui_ready(self):
        """The shooting UI has painted on the original LCD.

        run.py gates on RAW-derived video frames; menu work does not need sensor
        frames, only a drawn UI, so gate on painted pixels instead and record
        both so a reader can see which gate passed."""
        raw = runner.state(self.g, "raw-pipeline-state")
        lcd = runner.state(self.g, "engine1548-scanout-state")
        frame = self.grab_frame(self.out / "ready.ppm")
        painted = painted_pixels(frame)
        self.ui_state = dict(raw_frames=raw["frames"],
                             lcd_video_frames=lcd.get("video_frames", 0),
                             last_frame_has_video=lcd.get("last_frame_has_video", False),
                             painted_pixels=painted,
                             virtual_ns=self.virtual_ns())
        return painted >= 2000

    def virtual_ns(self):
        return runner.state(self.g, "runtime-clock-state")["virtual_ns"]

    def pump(self, virtual_seconds):
        """Run the guest with its peers serviced for a virtual interval.

        Same stop protocol as run.py's worker loop: our own stop requests are
        explicit, a breakpoint reached by the modeled peer is expected, and any
        other halt is a hard error."""
        g = self.g
        target = self.virtual_ns() + int(virtual_seconds * 1e9)
        explicit_stop = False
        g.qmp.command("cont")
        try:
            while True:
                self.note_unmodeled()
                if not g.qmp.command("query-status")["running"]:
                    handled = self.peer.handle()
                    if not handled and not explicit_stop:
                        raise RuntimeError("guest stopped outside the modeled MCU peer")
                    explicit_stop = False
                    g.qmp.command("cont")
                    continue
                if self.virtual_ns() >= target:
                    return
                self.clock.tick()
                channels = runner.state(g, "serial-state")
                if self.peer.clock_if_ready(channels):
                    explicit_stop = True
                    continue
                self.spi8.clock_if_ready(channels[8])
                self.spi9.clock_if_ready(channels[9])
                time.sleep(.002)
        finally:
            g.qmp.command("stop")

    def note_unmodeled(self):
        """Record unmodeled-MMIO lines instead of aborting the run.

        The guest logs "Z9_UNKNOWN ..." for an access the board model does not
        implement. A run must not die on a single one -- but it must not hide it
        either, because a wrong value address is exactly how one appears."""
        text = self.g.log()
        count = text.count("Z9_UNKNOWN")
        if count != self.unmodeled_count:
            lines = [line for line in text.splitlines() if "Z9_UNKNOWN" in line]
            new = lines[self.unmodeled_count:]
            self.unmodeled_count = count
            for line in new[:4]:
                self.unmodeled.append(dict(host_s=round(time.monotonic() - self.started, 3),
                                           line=line.strip()))

    def read_window(self, base, size, chunk=0x10000):
        """Read a RAM window through qtest while the guest is held still.

        qtest "read" takes a length, so a whole window costs a handful of
        commands; unmapped pages are recorded as failures instead of aborting."""
        self.g.qmp.command("stop")
        blocks, failures = [], []
        try:
            for offset in range(0, size, chunk):
                length = min(chunk, size - offset)
                try:
                    blocks.append(self.g.read_bytes(base + offset, length))
                except Exception as exc:
                    blocks.append(b"\0" * length)
                    failures.append(dict(address=hex(base + offset), size=length,
                                         error=str(exc)[:200]))
        finally:
            self.g.qmp.command("cont")
        return b"".join(blocks), failures

    def diff_words(self, base, before, after, limit=200):
        """Words that differ between two windows, in address order."""
        changed = []
        size = min(len(before), len(after))
        for offset in range(0, size - 3, 4):
            a = int.from_bytes(before[offset:offset + 4], "little")
            b = int.from_bytes(after[offset:offset + 4], "little")
            if a != b:
                changed.append(dict(address=hex(base + offset), before=a, before_hex=hex(a),
                                    after=b, after_hex=hex(b)))
                if len(changed) >= limit:
                    break
        return changed

    def wait_until(self, predicate, timeout_s, what):
        deadline = time.monotonic() + timeout_s
        announced = time.monotonic()
        while True:
            ready = predicate()
            if ready:
                return True
            if time.monotonic() > deadline:
                raise TimeoutError("timed out after %.0fs waiting for %s" % (timeout_s, what))
            if time.monotonic() - announced > 10:
                announced = time.monotonic()
                raw = runner.state(self.g, "raw-pipeline-state")
                lcd = runner.state(self.g, "engine1548-scanout-state")
                progress("waiting for %s: raw_frames=%s lcd_video_frames=%s has_video=%s painted=%s"
                         % (what, raw["frames"], lcd.get("video_frames", 0),
                            lcd.get("last_frame_has_video", False),
                            getattr(self, "ui_state", {}).get("painted_pixels")))
            self.pump(0.25)

    def budget_exceeded(self):
        if not self.stopped_for_budget and time.monotonic() > self.deadline:
            self.stopped_for_budget = True
            progress("Wall-clock budget of %ds reached; finishing" % self.args.seconds)
        return self.stopped_for_budget

    # -- observation -------------------------------------------------------
    def read_word(self, address):
        """Read one 32-bit menu global.

        Two independent read paths are recorded for every value: the HMP
        "xp /1xw" dump and a qtest readl. Only the qtest path returns the menu
        plane for these addresses; on this build HMP xp echoes the address but
        reads 0 because that physical range is not in the monitor address space,
        so the qtest word is authoritative and the HMP word is kept as
        evidence."""
        try:
            hmp_reply = self.g.qmp.hmp("xp /1xw %#x" % address).strip()
            hmp_value = parse_xp(hmp_reply)
        except Exception as exc:
            hmp_reply, hmp_value = "error: %r" % (exc,), None
        try:
            qtest_value = self.g.rd(address)
            qtest_error = None
        except Exception as exc:
            qtest_value, qtest_error = None, str(exc)[:200]
        return dict(address=hex(address), hmp_reply=hmp_reply,
                    hmp_value=hmp_value, qtest_value=qtest_value,
                    qtest_error=qtest_error, value=qtest_value,
                    agree=hmp_value is not None and hmp_value == qtest_value)

    def read_globals(self):
        return {name: self.read_word(address) for name, address in self.globals}

    def snapshot(self, label):
        safe = re.sub(r"[^0-9A-Za-z_.-]+", "_", label)[:80]
        ppm = self.out / (safe + ".ppm")
        frame = self.grab_frame(ppm)
        png = frame.copy()
        digest = hashlib.sha256(frame.tobytes()).hexdigest()
        painted = painted_pixels(frame)
        self.g.qmp.command("stop")
        try:
            values = self.read_globals()
            virtual = self.virtual_ns()
        finally:
            self.g.qmp.command("cont")
        if not self.args.no_frames:
            png.save(self.out / (safe + ".png"))
        ppm.unlink(missing_ok=True)
        return dict(label=safe, virtual_ns=virtual,
                    host_s=round(time.monotonic() - self.started, 3),
                    screen_sha256=digest, painted_pixels=painted,
                    screen_png=None if self.args.no_frames else safe + ".png",
                    values=values)

    def enqueue(self, body_hex):
        self.g.qmp.command("stop")
        try:
            self.peer.enqueue_external(bytes.fromhex(body_hex), 2)
        finally:
            self.g.qmp.command("cont")

    def settle(self, gap_s):
        """Wait until the LCD stops changing after a contact.

        Fixed gaps lose contacts while the menu is still animating, so every
        contact waits for the panel to hold still before the next one."""
        self.pump(gap_s)
        previous = None
        stable = 0
        deadline = time.monotonic() + self.args.settle_timeout
        while stable < 2 and time.monotonic() < deadline:
            frame = self.grab_frame(self.out / "settle.ppm")
            digest = hashlib.sha256(frame.tobytes()).hexdigest()
            stable = stable + 1 if digest == previous else 0
            previous = digest
            if stable < 2:
                self.pump(0.2)
        (self.out / "settle.ppm").unlink(missing_ok=True)
        return previous

    def press(self, key, press_ms=60, gap_s=0.5, label=None):
        if key not in BINDINGS:
            raise ValueError("unsupported key " + key)
        rows = navigation_states([key])
        press_row, release_row = rows[1], rows[2]
        before = self.virtual_ns()
        self.enqueue(press_row["body_hex"])
        self.pump(press_ms / 1000.0)
        pressed = self.virtual_ns()
        self.enqueue(release_row["body_hex"])
        settled_sha = self.settle(gap_s)
        idle = self.peer.tx is None and self.peer.rx is None and not self.peer.pending
        record = dict(action=key, label=label or key,
                      press_virtual_ns=before, released_virtual_ns=pressed,
                      settled_virtual_ns=self.virtual_ns(),
                      host_s=round(time.monotonic() - self.started, 3),
                      press_body_hex=press_row["body_hex"],
                      settled_screen_sha256=settled_sha,
                      transport=dict(rx_frames=len(self.peer.record["rx"]), idle=idle))
        record["observation"] = self.snapshot(label or key)
        self.steps.append(record)
        self.save()
        return record

    # -- results -----------------------------------------------------------
    def value_sequence(self):
        """Per-global distinct value sequence with the step that first showed it."""
        sequence = {}
        for name, _ in self.globals:
            seen, order = set(), []
            for index, step in enumerate(self.steps):
                value = step["observation"]["values"][name].get("value")
                if value not in seen:
                    seen.add(value)
                    order.append(dict(value=value, value_hex=hex(value),
                                      first_step=step["label"], step_index=index,
                                      virtual_ns=step["observation"]["virtual_ns"]))
            sequence[name] = order
        return sequence

    def payload(self, extra=None):
        data = dict(mode=self.args.mode, firmware=str(self.args.firmware),
                    firmware_sha256=self.args.firmware_sha256,
                    profile=str(self.args.profile) if self.args.profile else None,
                    clock="QEMU_CLOCK_VIRTUAL",
                    value_globals={n: hex(a) for n, a in self.globals},
                    scope="external original MCU key contacts; read-only RAM values; "
                          "LCD screenshots are evidence, not text recognition",
                    actions_planned=self.planned,
                    unmodeled_mmio=dict(count=len(self.unmodeled), first=self.unmodeled[:2]),
                    steps=self.steps, value_sequence=self.value_sequence(),
                    wall_seconds=round(time.monotonic() - self.started, 1),
                    owned_qemu=True)
        if extra:
            data.update(extra)
        return data

    def save(self, extra=None):
        if extra:
            self.extras.update(extra)
        data = self.payload(self.extras)
        (self.out / "menu_dump.json").write_text(
            json.dumps(data, indent=2, ensure_ascii=False) + "\n")
        with (self.out / "evidence.jsonl").open("a", encoding="utf-8") as stream:
            for step in self.steps[self._written:]:
                stream.write(json.dumps(step, ensure_ascii=False) + "\n")
        self._written = len(self.steps)
        return data


def option_states(session, prefix=("item-enter", "cycle-")):
    """Collapse the cycle contacts into distinct selectable states.

    Each state is one settled LCD frame plus the value globals read at that
    frame, so an option list carries evidence (screenshot hash, virtual clock,
    RAM words) rather than a recognition guess."""
    states, order = {}, []
    for index, step in enumerate(session.steps):
        if not step["label"].startswith(prefix):
            continue
        observation = step["observation"]
        digest = observation["screen_sha256"]
        row = dict(first_step=step["label"], step_index=index,
                   virtual_ns=observation["virtual_ns"],
                   screen_sha256=digest, screen_png=observation["screen_png"],
                   values={name: value.get("value")
                           for name, value in observation["values"].items()})
        states.setdefault(digest, row)
        order.append(dict(step=step["label"], screen_sha256=digest))
    unique = [states[digest] for digest in
              dict.fromkeys(row["screen_sha256"] for row in order)]
    return dict(options=len(unique), states=unique, timeline=order)


def plan_from_args(args):
    """Build the ordered action plan for this run."""
    if args.plan:
        data = json.loads(Path(args.plan).read_text())
        raw = data["steps"] if isinstance(data, dict) else data
        plan = []
        for item in raw:
            plan.append(dict(key=item) if isinstance(item, str) else dict(item))
        for item in plan:
            if item["key"] not in BINDINGS:
                raise SystemExit("unsupported key in plan: %r" % item["key"])
        return plan
    if args.actions:
        return [dict(key=a) for a in expand_actions(args.actions)]
    if args.path:
        return [dict(key=a) for a in path_actions(args.path)]
    if args.mvp:
        return [dict(key=a) for a in expand_actions(MVP_ACTIONS)]
    raise SystemExit("one of --path/--actions/--plan/--mvp/--dump-all is required")


def run_plan(session, plan):
    """Drive the plan. A step may carry retry=N: when the LCD is byte-identical
    to the frame before the contact, the contact was swallowed by the panel and
    is repeated (up to N extra attempts) so a long scroll cannot drift."""
    for index, item in enumerate(plan):
        if session.budget_exceeded():
            break
        key = item["key"]
        retry = int(item.get("retry", 0))
        label = item.get("label") or "%03d-%s" % (index, key)
        attempt = 0
        while True:
            before = session.steps[-1]["observation"]["screen_sha256"] if session.steps else None
            session.press(key,
                          press_ms=int(item.get("press_ms", session.args.press_ms)),
                          gap_s=float(item.get("gap_s", session.args.gap_seconds)),
                          label=label if attempt == 0 else "%s-r%d" % (label, attempt))
            after = session.steps[-1]["observation"]["screen_sha256"]
            if attempt >= retry or before is None or after != before:
                break
            attempt += 1
            progress("contact %d/%d %s retry %d" % (index + 1, len(plan), key, attempt))
        progress("contact %d/%d %s done" % (index + 1, len(plan), key))


def reset_to_liveview(session, anchor_sha, label, attempts=4):
    """Press MENU until the panel matches the live-view anchor again."""
    for attempt in range(attempts):
        session.press("menu", gap_s=1.8, label="%s-menu%d" % (label, attempt))
        if session.steps[-1]["observation"]["screen_sha256"] == anchor_sha:
            return True
    return False


def open_menu(session, anchor_sha, label, attempts=3):
    """Press MENU until the panel differs from the live-view anchor."""
    for attempt in range(attempts):
        session.press("menu", gap_s=1.8, label="%s-menu%d" % (label, attempt))
        if session.steps[-1]["observation"]["screen_sha256"] != anchor_sha:
            return True
    return False


def run_dump_all(session, args):
    """Breadth-first menu walk. Every node is reached by replaying its action
    path from the live view, so a popup or submenu cannot trap the traversal.
    Node identity is the LCD frame hash; values come from guest RAM."""
    anchor = session.snapshot("anchor-liveview")
    progress("anchor screen %s" % anchor["screen_sha256"][:16])
    frontier = [dict(path=[], screen=anchor["screen_sha256"], index=None)]
    nodes, edges = [], []
    while frontier:
        if session.budget_exceeded():
            break
        parent = frontier.pop(0)
        for key in ("down", "ok"):
            if session.budget_exceeded() or len(nodes) >= args.max_items:
                break
            actions = parent["path"] + [dict(key=key)]
            returned = reset_to_liveview(session, anchor["screen_sha256"],
                                         "reset-%d" % len(nodes))
            opened = open_menu(session, anchor["screen_sha256"], "enter-%d" % len(nodes))
            for index, item in enumerate(actions):
                if session.budget_exceeded():
                    break
                session.press(item["key"], gap_s=0.7,
                              label="d%d-%03d-%s" % (len(nodes), index, item["key"]))
            observed = session.steps[-1]["observation"]
            node = dict(index=len(nodes), depth=len(parent["path"]), path=actions,
                        screen_sha256=observed["screen_sha256"],
                        values={n: v["value"] for n, v in observed["values"].items()},
                        returned_from_menu=returned, menu_opened=opened)
            nodes.append(node)
            edges.append(dict(parent=parent["index"], key=key, child=node["index"],
                              screen_changed=node["screen_sha256"] != parent["screen"]))
            progress("dump-all node %d: parent %s + %s -> %s (changed=%s, frontier=%d)"
                     % (node["index"], parent["index"], key, node["screen_sha256"][:12],
                        node["screen_sha256"] != parent["screen"], len(frontier)))
            session.save(dict(dump=dict(nodes=nodes, edges=edges)))
            if node["screen_sha256"] != parent["screen"] and node["depth"] < args.max_depth:
                frontier.append(dict(path=actions, screen=node["screen_sha256"],
                                     index=node["index"]))
    summary = dict(mode="dump-all", anchor_screen_sha256=anchor["screen_sha256"],
                   nodes=len(nodes), edges=len(edges),
                   max_depth=max([n["depth"] for n in nodes], default=0),
                   screens=len({n["screen_sha256"] for n in nodes}),
                   reached_root_from_menu=sum(1 for n in nodes if n["returned_from_menu"]),
                   limitations="item names are not read from the LCD; nodes are identified "
                               "by LCD hash and RAM values. Add measured recipes to "
                               "menu_paths.json to name them.")
    session.save(dict(dump=dict(nodes=nodes, edges=edges, summary=summary)))
    return summary


def run_discover(session, plan):
    """Locate the RAM word behind a menu value by diffing a window per contact.

    The briefing addresses read 0 on this build, so the tool finds the real
    word instead of trusting a table: snapshot the window, send one original
    MCU contact, snapshot again, and report every dword that moved."""
    base, size, chunk = session.args.ram_base, session.args.ram_size, session.args.ram_chunk
    progress("discover window %#x+%#x" % (base, size))

    def snap(tag):
        data, failures = session.read_window(base, size, chunk)
        row = dict(tag=tag, sha256=hashlib.sha256(data).hexdigest(),
                   failed_pages=len(failures), failures=failures[:8],
                   virtual_ns=session.virtual_ns())
        session.note_unmodeled()
        return row, data

    current, data = snap("initial")
    steps = []
    for index, item in enumerate(plan):
        if session.budget_exceeded():
            break
        key = item["key"]
        label = item.get("label") or "%03d-%s" % (index, key)
        session.press(key, press_ms=int(item.get("press_ms", session.args.press_ms)),
                      gap_s=float(item.get("gap_s", session.args.gap_seconds)), label=label)
        after, after_data = snap("after-%s" % label)
        changed = session.diff_words(base, data, after_data, session.args.diff_limit)
        steps.append(dict(index=index, key=key, label=label, before=current, after=after,
                          screen_sha256=session.steps[-1]["observation"]["screen_sha256"],
                          changed=changed))
        progress("discover %s: %d changed dwords" % (label, len(changed)))
        current, data = after, after_data
    hits = {}
    for step in steps:
        for word in step["changed"]:
            hits.setdefault(word["address"], []).append(step["label"])
    summary = dict(window=dict(base=hex(base), size=hex(size), chunk=hex(chunk)),
                   steps=len(steps),
                   distinct_addresses=len(hits),
                   changed_in_every_step=sorted(a for a, labels in hits.items()
                                               if len(labels) == len(steps))[:40],
                   hits={address: labels for address, labels in sorted(hits.items())[:400]},
                   note="candidates for a menu value are addresses that move on exactly "
                        "the contacts that change the value; re-run with "
                        "--probe NAME=0xADDR to read one as a value global")
    session.save(dict(discover=dict(summary=summary, steps=steps)))
    return summary


def main():
    try:
        import resource
        resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    except Exception:
        pass
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--firmware", type=Path, required=True)
    parser.add_argument("--profile", type=Path,
                        help="optional capture profile carrying the menu recipe")
    parser.add_argument("--raw", type=Path, default=Path("/root/fw/z9-14bit.raw"))
    parser.add_argument("--qemu", type=Path,
                        default=ROOT / ".build/build/qemu-system-aarch64")
    parser.add_argument("--path", help="menu path such as 拍摄菜单/图像品质")
    parser.add_argument("--actions", help="explicit action list, down*8 repeats allowed")
    parser.add_argument("--plan", type=Path, help="JSON step plan for experiments")
    parser.add_argument("--mvp", action="store_true",
                        help="built-in minimal plan: PHOTO menu prefix then value scan")
    parser.add_argument("--scan", type=int, default=0,
                        help="append this many down contacts after the plan")
    parser.add_argument("--options", type=int, default=0,
                        help="press down N times and fold the distinct screens "
                             "into an option list (no extra ok before the sweep)")
    parser.add_argument("--options-prefix", default="",
                        help="comma separated step-label prefixes that count as options")
    parser.add_argument("--cycle", type=int, default=0,
                        help="enter the item with ok, then step it down this many times "
                             "and collapse the distinct screens into an option list")
    parser.add_argument("--dump-all", action="store_true", help="breadth-first menu walk")
    parser.add_argument("--max-depth", type=int, default=2)
    parser.add_argument("--max-items", type=int, default=24)
    parser.add_argument("--seconds", type=int, default=300,
                        help="wall-clock budget for the whole run")
    parser.add_argument("--liveview-timeout", type=float, default=1800.0,
                        help="host seconds allowed for the original live view")
    parser.add_argument("--gap-seconds", type=float, default=0.6,
                        help="virtual seconds between a contact release and the next "
                             "observation (menu/ok releases use 2s)")
    parser.add_argument("--press-ms", type=int, default=60,
                        help="virtual milliseconds a contact stays pressed")
    parser.add_argument("--settle-timeout", type=float, default=4.0,
                        help="host seconds allowed for the LCD to stop changing "
                             "after a contact")
    parser.add_argument("--no-frames", action="store_true", help="skip LCD PNGs")
    parser.add_argument("--discover", action="store_true",
                        help="diff a RAM window before/after every contact to locate the "
                             "word a menu value lives in (needs --actions/--plan)")
    parser.add_argument("--ram-base", type=lambda text: int(text, 0), default=0x40000000)
    parser.add_argument("--ram-size", type=lambda text: int(text, 0), default=0x1000000)
    parser.add_argument("--ram-chunk", type=lambda text: int(text, 0), default=0x10000)
    parser.add_argument("--diff-limit", type=int, default=200)
    parser.add_argument("--probe", default="",
                        help="extra NAME=0xADDR RAM globals, comma separated")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    if not any((args.path, args.actions, args.plan, args.mvp, args.dump_all)):
        parser.error("one of --path/--actions/--plan/--mvp/--dump-all is required")
    if args.plan and (args.path or args.actions or args.mvp or args.dump_all):
        parser.error("--plan is exclusive")
    if args.seconds <= 0 or args.press_ms <= 0 or args.gap_seconds <= 0:
        parser.error("positive --seconds/--press-ms/--gap-seconds required")

    args.firmware = Path(args.firmware).resolve()
    args.raw = Path(args.raw).resolve()
    args.qemu = Path(args.qemu).resolve()
    if args.firmware.stat().st_size != 81823629:
        parser.error("payload must be the 81823629-byte Z9 MAIN payload")
    args.firmware_sha256 = sha(args.firmware)
    if args.discover and not (args.actions or args.plan or args.path or args.mvp):
        parser.error("--discover needs --actions/--plan/--path/--mvp")
    args.mode = ("discover" if args.discover else "dump-all" if args.dump_all else
                 "plan" if args.plan else "path" if args.path else
                 "actions" if args.actions else "mvp")
    globals_ = list(DEFAULT_GLOBALS)
    for chunk in filter(None, (x.strip() for x in args.probe.split(","))):
        name, _, address = chunk.partition("=")
        if address.lower().startswith("0x"):
            globals_.append((name.strip(), int(address, 16)))
    args.globals = globals_

    out = output_path(args.output)
    if args.profile:
        profile = json.loads(Path(args.profile).read_text())
        recipe = profile.get("arguments", {}).get("menu_actions")
        if recipe and not (args.path or args.actions or args.plan or args.mvp):
            args.actions = recipe
            args.mode = "actions"

    plan = [] if args.dump_all else plan_from_args(args)
    if args.scan:
        plan += [dict(key="down", label="scan-%03d" % i) for i in range(args.scan)]
    option_prefix = ("option-",)
    if args.options_prefix:
        option_prefix = tuple(part for part in args.options_prefix.split(",") if part)
    if args.cycle:
        plan.append(dict(key="ok", label="item-enter"))
        plan += [dict(key="down", label="cycle-%02d" % i) for i in range(args.cycle)]
    if args.options:
        plan += [dict(key="down", label="option-%02d" % i) for i in range(args.options)]

    with MenuSession(args, out) as session:
        session.planned = [item["key"] for item in plan]
        session.save()
        if args.discover:
            summary = run_discover(session, plan)
            progress("discover: %d dwords moved, %d stale addresses"
                     % (summary["distinct_addresses"], len(summary["hits"])))
        elif args.dump_all:
            summary = run_dump_all(session, args)
            progress("dump-all: %d nodes, %d screens, depth %d"
                     % (summary["nodes"], summary["screens"], summary["max_depth"]))
        else:
            run_plan(session, plan)
            item = dict(path=args.path, actions=session.planned)
            if args.cycle or args.options:
                item["option_states"] = option_states(session, prefix=option_prefix)
            data = session.save(dict(item=item))
            changing = {name: len(values)
                        for name, values in data["value_sequence"].items() if len(values) > 1}
            progress("value sequence: " + json.dumps(changing))
        session.save()
    print(json.dumps(dict(output=str(out), mode=args.mode), ensure_ascii=False))


if __name__ == "__main__":
    main()
