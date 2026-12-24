#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""qmenu -- one complete, scriptable Z9 menu engine on the local QEMU lab.

qmenu is a front end over the vendored engine in engine/z9menu.py (the proven
"external MCU key contact" menu walker). It adds everything that was missing
around it:

  * container input      --image accepts a full firmware container (.bin) and
                         extracts the eg1990 MAIN payload for you, or a payload
                         that is already 81,823,629 bytes.
  * one machine lock     -- every run takes flock /root/qemu.lock, because the
                         emulator is a single global resource.
  * OCR                  -- tesseract over the captured LCD PNGs.
  * machine-checkable    -- a JSON check plan turns a run into pass/fail.
  * one report           -- qmenu_report.json per run, plus evidence.jsonl and
                         menu_dump.json from the engine.

Subcommands
  doctor    environment self-check (no emulator started)
  image     container -> eg payload, with sha256 and module table
  recipes   list the measured navigation recipes
  run       boot one image and drive it (actions/path/plan/dump-all/shots)
  ocr       OCR a run directory
  check     evaluate a check plan against a run directory

The rule that shaped the engine stays: keys are delivered only as original MCU
contact frames, the LCD is only ever screendumped while the guest is held
still, and RAM values are read back as evidence. Nothing here pokes guest RAM
to make a menu appear.
"""
import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
FW_ROOT = HERE.parent                      # nikon-fw/
ENGINE = HERE / "engine"
Z9M_TOOLS = Path(os.environ.get("Z9M_TOOLS", "/root/src/z9m/tools"))
DEFAULT_QEMU = Z9M_TOOLS.parent / ".build/build/qemu-system-aarch64"
DEFAULT_RAW = Path(os.environ.get("QMENU_RAW", "/root/fw/z9-14bit.raw"))
LOCK = Path(os.environ.get("QMENU_LOCK", "/root/qemu.lock"))
RUN_ROOT = Path(os.environ.get("QMENU_RUNS", "/root/qmenu/runs"))
PAYLOAD_SIZE = 81823629
REQUIRED_TOOLS = (
    "run.py", "boot.py", "guest.py", "probe.py", "capture_support.py",
    "service_z9_mcu.py", "service_serial8.py", "z9_navigation_input.py",
    "z9_global1_boundary_input.py",
)


# ---------------------------------------------------------------- utilities
def progress(message):
    print("[qmenu %s] %s" % (time.strftime("%H:%M:%S"), message), flush=True)


def sha256_file(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def host_to_wsl(path):
    """Accept a Windows path -- D:/x or D:\\x -- from a Windows-side caller."""
    text = str(path)
    match = re.fullmatch(r"([A-Za-z]):[\\/](.*)", text)
    if match:
        drive, rest = match.group(1).lower(), match.group(2).replace("\\", "/")
        return Path("/mnt/%s/%s" % (drive, rest))
    return Path(text)


def expand_actions(text, bindings):
    # Validate and count first: materialising the list up front lets a typo such
    # as down*1000000000 allocate gigabytes before the 1..512 guard can fire.
    parsed = []
    total = 0
    for token in str(text).split(","):
        token = token.strip()
        if not token:
            continue
        repeat = re.fullmatch(r"([a-z]+)\*(\d+)", token)
        key, count = (repeat.group(1), int(repeat.group(2))) if repeat else (token, 1)
        if key not in bindings:
            raise SystemExit("unsupported key %r; supported: %s"
                             % (key, ", ".join(sorted(bindings))))
        parsed.append((key, count))
        total += count
    if not 1 <= total <= 512:
        raise SystemExit("1..512 contacts per run (got %d)" % total)
    actions = []
    for key, count in parsed:
        actions += [key] * count
    return actions


def load_recipes():
    table = {}
    path = HERE / "recipes.json"
    if path.exists():
        data = json.loads(path.read_text())
        table = dict(data.get("recipes", {}))
    return table


# --------------------------------------------------------------- image input
def extract_payload(container, out_dir):
    """Container .bin -> eg1990 MAIN payload bytes (offset+0x20, length-2 CRC)."""
    sys.path.insert(0, str(FW_ROOT / "tool"))
    import decrypt_firmware as fw
    t1, t2, t3 = fw.load_key(str(FW_ROOT / "nikon_key.json"))
    raw = Path(container).read_bytes()
    plain = fw.decrypt(raw, t1, t2, t3)
    entries = fw.parse_table(plain[fw.HDR:], limit=64)
    hit = None
    for name, offset, length in entries:
        if str(name).startswith("eg"):
            hit = (str(name), offset, length)
    if hit is None:
        raise SystemExit("no eg1990 module in %s" % container)
    name, offset, length = hit
    payload = plain[fw.HDR + offset:fw.HDR + offset + length - 2]
    out_dir.mkdir(parents=True, exist_ok=True)
    target = out_dir / "payload.eg.bin"
    target.write_bytes(payload)
    if len(payload) != PAYLOAD_SIZE:
        raise SystemExit("eg payload is %d bytes, expected %d"
                         % (len(payload), PAYLOAD_SIZE))
    return dict(payload=str(target), payload_sha256=hashlib.sha256(payload).hexdigest(),
                payload_bytes=len(payload), module=name,
                container=str(container), container_sha256=sha256_file(container),
                modules=[dict(name=str(n), offset=hex(o), length=l) for n, o, l in entries])


def resolve_image(image, out_dir):
    image = host_to_wsl(image).resolve()
    if not image.exists():
        raise SystemExit("image not found: %s" % image)
    size = image.stat().st_size
    if size == PAYLOAD_SIZE:
        return dict(payload=str(image), payload_sha256=sha256_file(image),
                    payload_bytes=size, module=image.name, container=None,
                    container_sha256=None, modules=[])
    info = extract_payload(image, out_dir / "image")
    progress("extracted %s payload %d B sha256 %s"
             % (info["module"], info["payload_bytes"], info["payload_sha256"][:16]))
    return info


# -------------------------------------------------------------------- locking
class MachineLock:
    """The emulator is one global machine: serialise every run through flock."""

    def __init__(self, path, wait, timeout):
        self.path, self.wait, self.timeout = Path(path), wait, timeout
        self.handle = None

    def __enter__(self):
        import fcntl
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.handle = self.path.open("a+")
        deadline = time.monotonic() + self.timeout
        while True:
            try:
                flags = fcntl.LOCK_EX | (0 if self.wait else fcntl.LOCK_NB)
                fcntl.flock(self.handle, flags)
                break
            except BlockingIOError:
                if time.monotonic() > deadline:
                    raise SystemExit("machine lock %s busy for %ds; another run owns "
                                     "the emulator" % (self.path, self.timeout))
                progress("waiting for the machine lock %s" % self.path)
                time.sleep(5)
        self.handle.seek(0)
        self.handle.truncate()
        self.handle.write("pid=%d host=%s since=%s\n"
                          % (os.getpid(), time.strftime("%Y-%m-%d %H:%M:%S"),
                             time.time()))
        self.handle.flush()
        return self

    def __exit__(self, *exc):
        import fcntl
        try:
            fcntl.flock(self.handle, fcntl.LOCK_UN)
        finally:
            self.handle and self.handle.close()
        return False


# --------------------------------------------------------------- engine glue
def import_engine():
    if not ENGINE.exists():
        raise SystemExit("engine copy missing: %s" % ENGINE)
    for path in (str(ENGINE), str(Z9M_TOOLS)):
        if path not in sys.path:
            sys.path.insert(0, path)
    import z9menu as engine                      # noqa: E402
    return engine


def build_namespace(args, image, out, engine):
    """The engine wants an argparse.Namespace with these exact attributes."""
    ns = argparse.Namespace()
    ns.firmware = Path(image["payload"])
    ns.qemu = Path(args.qemu).resolve()
    ns.raw = Path(args.raw).resolve()
    ns.output = Path(out)
    ns.seconds = args.seconds
    ns.liveview_timeout = args.liveview_timeout
    ns.gap_seconds = args.gap_seconds
    ns.press_ms = args.press_ms
    ns.settle_timeout = args.settle_timeout
    ns.no_frames = args.no_frames
    ns.mode = args.mode
    ns.profile = None
    ns.firmware_sha256 = image["payload_sha256"]
    ns.max_depth = args.max_depth
    ns.max_items = args.max_items
    ns.ram_base, ns.ram_size, ns.ram_chunk = 0x40000000, 0x1000000, 0x10000
    ns.diff_limit = 200
    ns.globals = list(engine.DEFAULT_GLOBALS)
    for item in (getattr(args, "probe", None) or "").split(","):
        item = item.strip()
        if not item:
            continue
        name, _, address = item.partition("=")
        if not name.strip() or not address.strip():
            raise SystemExit("--probe wants NAME=0xADDR, got %r" % item)
        ns.globals.append((name.strip(), int(address.strip(), 16)))
    return ns


HARNESS_ENV = ("WL_ALLOW_MODIFIED", "WL_EXTRA_MACHINE", "WL_EXTRA_QEMU")


def apply_harness_env(args):
    """guest.py refuses patched payloads and needs the 1508 fixtures; set both.

    Anything already exported by the caller wins, so a hand-tuned environment is
    never silently rewritten. The effective values go into the report.
    """
    applied = {}
    if args.strict_sha:
        os.environ.pop("WL_ALLOW_MODIFIED", None)
        applied["WL_ALLOW_MODIFIED"] = None
    else:
        applied["WL_ALLOW_MODIFIED"] = os.environ.setdefault("WL_ALLOW_MODIFIED", "1")
    if args.no_extra_machine:
        os.environ.pop("WL_EXTRA_MACHINE", None)
        applied["WL_EXTRA_MACHINE"] = None
    elif args.extra_machine:
        current = os.environ.get("WL_EXTRA_MACHINE", "")
        merged = [item for item in current.split("|") if item]
        for item in args.extra_machine.split("|"):
            if item and item not in merged:
                merged.append(item)
        os.environ["WL_EXTRA_MACHINE"] = "|".join(merged)
        applied["WL_EXTRA_MACHINE"] = os.environ["WL_EXTRA_MACHINE"]
    else:
        applied["WL_EXTRA_MACHINE"] = os.environ.get("WL_EXTRA_MACHINE")
    applied["WL_EXTRA_QEMU"] = os.environ.get("WL_EXTRA_QEMU")
    return applied


def cmd_run(args):
    out = host_to_wsl(args.out).resolve()
    if out.exists() and any(out.iterdir()) and not args.force:
        raise SystemExit("output %s already has content; pass --force or a fresh --out"
                         % out)
    out.mkdir(parents=True, exist_ok=True)
    image = resolve_image(args.image, out)
    if not Path(args.qemu).exists():
        raise SystemExit("qemu binary missing: %s (see qmenu doctor)" % args.qemu)
    if not Path(args.raw).exists():
        raise SystemExit("sensor RAW missing: %s" % args.raw)

    engine = import_engine()
    recipes = load_recipes()
    if args.recipe:
        if args.recipe not in recipes:
            raise SystemExit("unknown recipe %r; known: %s"
                             % (args.recipe, ", ".join(sorted(recipes))))
        args.actions = recipes[args.recipe]["actions"]
        unverified = "unverified" in json.dumps(recipes[args.recipe]).lower()
        if unverified:
            progress("WARNING recipe %r is marked unverified: its presses are a "
                     "hypothesis, and a green run does not make it a measurement"
                     % args.recipe)
    keys = []
    if args.actions:
        keys = expand_actions(args.actions, engine.BINDINGS)
    plan = None
    if args.plan:
        data = json.loads(host_to_wsl(args.plan).read_text())
        raw_steps = data["steps"] if isinstance(data, dict) else data
        plan = [dict(key=item) if isinstance(item, str) else dict(item)
                for item in raw_steps]
        for item in plan:
            if item["key"] not in engine.BINDINGS:
                raise SystemExit("unsupported key in plan: %r" % item["key"])
    modes = [bool(keys), bool(plan), bool(args.dump_all), bool(args.shots)]
    if sum(modes) != 1:
        raise SystemExit("choose exactly one of --actions/--recipe/--path/--plan/"
                         "--dump-all/--shots")

    started = time.monotonic()
    record = dict(qmenu=1, image=image, mode=args.mode, out=str(out),
                  started=time.strftime("%Y-%m-%d %H:%M:%S"),
                  actions=keys, engine_sha256=sha256_file(ENGINE / "z9menu.py"),
                  harness_tools=str(Z9M_TOOLS), qemu=str(Path(args.qemu).resolve()),
                  raw=str(Path(args.raw).resolve()), frames=[], result="running")
    record["harness_env"] = apply_harness_env(args)
    if args.recipe:
        record["recipe"] = dict(name=args.recipe,
                                **{k: v for k, v in recipes[args.recipe].items()
                                   if k in ("note", "evidence")})
    (out / "qmenu_report.json").write_text(json.dumps(record, indent=2) + "\n")

    with MachineLock(args.lock, wait=not args.no_wait, timeout=args.lock_timeout):
        out_session = out / "run"
        ns = build_namespace(args, image, out_session, engine)
        with engine.MenuSession(ns, out_session) as session:
            session.planned = keys or [item["key"] for item in (plan or [])]
            session.save()
            if args.dump_all:
                summary = engine.run_dump_all(session, ns)
                record["dump"] = summary
            elif args.shots:
                for index in range(args.shots):
                    session.pump(args.interval)
                    row = session.snapshot("frame-%02d" % index)
                    record["frames"].append(row)
                    progress("frame %02d painted=%d sha=%s"
                             % (index, row["painted_pixels"],
                                row["screen_sha256"][:16]))
            else:
                steps = plan if plan else [dict(key=key) for key in keys]
                engine.run_plan(session, steps)
                if args.cycle or args.options:
                    record["option_states"] = engine.option_states(session)
            record["unmodeled_mmio"] = dict(count=len(session.unmodeled),
                                            first=session.unmodeled[:3])
            record["steps"] = len(session.steps)
            record["result"] = "ok"
    record["wall_seconds"] = round(time.monotonic() - started, 1)
    (out / "qmenu_report.json").write_text(json.dumps(record, indent=2) + "\n")
    rc = 0
    if args.ocr:
        cmd_ocr(argparse.Namespace(dir=str(out), lang=args.ocr_lang,
                                   pattern="*.png", limit=0))
    if args.checks:
        rc = cmd_check(argparse.Namespace(dir=str(out), plan=str(args.checks)))
    print(json.dumps(dict(out=str(out), mode=args.mode, steps=record.get("steps"),
                          frames=len(record["frames"]), result=record["result"]),
                     ensure_ascii=False))
    return rc


# ------------------------------------------------------------------- shooting
def nef_report(out):
    """Every NEF the guest wrote into the virtual card, with a pixel-region hash."""
    rows = []
    for path in sorted(Path(out).rglob("*")):
        if not path.is_file() or path.suffix.upper() not in (".NEF", ".TIF", ".MOV", ".MP4"):
            continue
        data = path.read_bytes()
        row = dict(name=path.name, path=str(path), bytes=len(data),
                   sha256=hashlib.sha256(data).hexdigest())
        if len(data) > 0x100000:
            row["pixels_sha256"] = hashlib.sha256(data[0x100000:]).hexdigest()
        rows.append(row)
    return rows


def read_json(path):
    try:
        return json.loads(Path(path).read_text())
    except Exception:
        return None


MEASUREMENT_KEYS = ("samples", "frames_in_hold", "frames_at_hold_end",
                    "measured_fps_median", "stopped_in_hold", "observed_stall_ns",
                    "card_write_bytes_in_hold", "backlog_proxy",
                    "mode_field_changed", "drive_mode_verified",
                    "drive_mode_behavior_verified")


def burst_command(args, image, out):
    """Argv for the upstream held-shutter driver; kept pure so tests can pin it."""
    command = [sys.executable, str(Z9M_TOOLS / "burst_sequence.py"),
               "--name", args.name or "z9-qmenu",
               "--firmware", image["payload"],
               "--raw", str(Path(args.raw).resolve()),
               "--output", str(Path(out) / "burst"),
               "--drive-mode", args.drive_mode,
               "--hold-seconds", str(args.hold_seconds),
               "--bursts", str(args.bursts),
               "--seconds", str(args.seconds)]
    if args.profile:
        command += ["--profile", str(host_to_wsl(args.profile).resolve())]
    if args.menu_actions:
        command += ["--menu-actions", args.menu_actions]
    if args.release_mode_actions:
        command += ["--release-mode-actions", args.release_mode_actions]
    if getattr(args, "qemu", None):
        command += ["--qemu", str(Path(args.qemu).resolve())]
    command += list(args.burst_arg or [])
    return command


def cmd_shoot(args):
    """Hold the shutter down on the modelled guest and count the frames it takes."""
    out = host_to_wsl(args.out).resolve()
    if out.exists() and any(out.iterdir()) and not args.force:
        raise SystemExit("output %s already has content; pass --force or a fresh --out"
                         % out)
    out.mkdir(parents=True, exist_ok=True)
    image = resolve_image(args.image, out)
    burst_tool = Z9M_TOOLS / "burst_sequence.py"
    audit_tool = Z9M_TOOLS / "audit_burst_sequence.py"
    if not burst_tool.exists():
        raise SystemExit("burst driver missing: %s" % burst_tool)

    command = burst_command(args, image, out)

    record = dict(qmenu=1, mode="shoot", image=image, out=str(out),
                  started=time.strftime("%Y-%m-%d %H:%M:%S"), result="running",
                  params=dict(drive_mode=args.drive_mode,
                              hold_seconds=args.hold_seconds, bursts=args.bursts,
                              name=args.name or "z9-qmenu",
                              seconds=args.seconds, menu_actions=args.menu_actions,
                              release_mode_actions=args.release_mode_actions),
                  command=command, audit=None, nefs=[])
    (out / "qmenu_report.json").write_text(json.dumps(record, indent=2) + "\n")

    started = time.monotonic()
    record["harness_env"] = apply_harness_env(args)
    env = dict(os.environ)
    progress("holding the shutter for %.1f s in drive mode %s"
             % (args.hold_seconds, args.drive_mode))
    with MachineLock(args.lock, wait=not args.no_wait, timeout=args.lock_timeout):
        result = subprocess.run(command, capture_output=True, text=True, env=env)
        (out / "shoot.log").write_text((result.stdout or "") + (result.stderr or ""))
        if result.returncode != 0:
            record["result"] = "driver-failed"
            record["driver_returncode"] = result.returncode
            record["driver_tail"] = ((result.stderr or result.stdout or "")
                                     .strip().splitlines() or [""])[-3:]
            (out / "qmenu_report.json").write_text(json.dumps(record, indent=2) + "\n")
            print(json.dumps(dict(out=str(out), mode="shoot", result=record["result"]),
                             ensure_ascii=False))
            return 1

    run_dir = out / "burst"
    burst_result = read_json(run_dir / "result.json") or {}
    measurement = read_json(run_dir / "burst-measurement.json") or {}
    record["measurement"] = {key: measurement.get(key) for key in MEASUREMENT_KEYS
                             if key in measurement}
    record["receipt"] = {key: burst_result.get(key) for key in
                         ("name", "mode", "drive_mode", "release_mode_value",
                          "hold_seconds", "bursts", "planned_contacts",
                          "contacts", "not_verified")
                         if key in burst_result}
    if audit_tool.exists():
        audit = subprocess.run([sys.executable, str(audit_tool),
                                "--output", str(run_dir)],
                               capture_output=True, text=True, env=env)
        (out / "audit.log").write_text((audit.stdout or "") + (audit.stderr or ""))
        record["audit"] = dict(returncode=audit.returncode,
                               tail=((audit.stdout or "").strip().splitlines()
                                     or [""])[-6:])
    record["nefs"] = nef_report(out)
    record["wall_seconds"] = round(time.monotonic() - started, 1)
    run_ok = (record.get("audit") or {}).get("returncode") == 0
    record["result"] = "ok" if run_ok else "audit-failed"
    (out / "qmenu_report.json").write_text(json.dumps(record, indent=2) + "\n")
    print(json.dumps(dict(out=str(out), mode="shoot", result=record["result"],
                          frames_in_hold=record["measurement"].get("frames_in_hold"),
                          fps=record["measurement"].get("measured_fps_median"),
                          nefs=[row["name"] for row in record["nefs"]]),
                     ensure_ascii=False))
    return 0 if run_ok else 1


# --------------------------------------------------------------------- OCR
def ocr_image(png, lang):
    result = subprocess.run(["tesseract", str(png), "stdout", "-l", lang,
                             "--psm", "6"], capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError("tesseract failed on %s: %s" % (png, result.stderr[:200]))
    lines = [line.strip() for line in result.stdout.splitlines() if line.strip()]
    return dict(text="\n".join(lines), lines=lines)


def cmd_ocr(args):
    out = host_to_wsl(args.dir).resolve()
    if not out.exists():
        raise SystemExit("run directory not found: %s" % out)
    lang = args.lang
    frames = sorted(out.rglob(args.pattern))
    if args.limit:
        frames = frames[-args.limit:]
    rows, joined = [], []
    for png in frames:
        row = dict(frame=str(png.relative_to(out)), ocr=ocr_image(png, lang))
        rows.append(row)
        joined.append("===== %s =====\n%s" % (row["frame"], row["ocr"]["text"]))
    (out / "ocr.json").write_text(json.dumps(dict(lang=lang, frames=len(rows),
                                                  rows=rows), indent=2,
                                             ensure_ascii=False) + "\n")
    (out / "ocr.txt").write_text("\n".join(joined) + "\n", encoding="utf-8")
    progress("OCR: %d frames -> %s" % (len(rows), out / "ocr.txt"))
    return 0


# ------------------------------------------------------------------- checks
def evaluate_checks(out, plan_path):
    plan = json.loads(host_to_wsl(plan_path).read_text())
    checks = plan["checks"] if isinstance(plan, dict) else plan
    report = json.loads((out / "qmenu_report.json").read_text()) if \
        (out / "qmenu_report.json").exists() else {}
    dump_path = out / "run" / "menu_dump.json"
    dump = json.loads(dump_path.read_text()) if dump_path.exists() else {}
    steps = dump.get("steps", []) + [dict(label=row["label"],
                                          observation=row)
                                     for row in report.get("frames", [])]
    ocr_path = out / "ocr.json"
    ocr_rows = json.loads(ocr_path.read_text())["rows"] if ocr_path.exists() else []
    all_text = "\n".join(" ".join(row["ocr"]["lines"]) for row in ocr_rows)
    distinct = {step["observation"]["screen_sha256"] for step in steps}
    painted_max = max((step["observation"].get("painted_pixels") or 0
                       for step in steps), default=0)
    results = []
    for check in checks:
        name = check.get("name") or "check-%d" % len(results)
        reasons = []
        for key, value in check.get("expect", {}).items():
            if key == "frames_min":
                if len(steps) < value:
                    reasons.append("only %d frames captured (< %d)" % (len(steps), value))
            elif key == "distinct_frames_min":
                if len(distinct) < value:
                    reasons.append("%d distinct screens (< %d)" % (len(distinct), value))
            elif key == "painted_min":
                if painted_max < value:
                    reasons.append("max painted pixels %d (< %d)" % (painted_max, value))
            elif key == "unmodeled_max":
                count = (report.get("unmodeled_mmio") or {}).get("count", 0)
                if count > value:
                    reasons.append("%d unmodeled MMIO accesses (> %d)" % (count, value))
            elif key == "ocr_contains_any":
                haystack = all_text
                frame = check.get("frame")
                if frame:
                    rows = [row for row in ocr_rows if frame in row["frame"]]
                    haystack = "\n".join(" ".join(row["ocr"]["lines"]) for row in rows)
                    if not rows:
                        reasons.append("no OCR row for frame %r" % frame)
                if not any(needle.lower() in haystack.lower() for needle in value):
                    reasons.append("OCR lacks any of %s" % value)
            elif key == "ocr_absent":
                if any(needle.lower() in all_text.lower() for needle in value):
                    reasons.append("OCR contains forbidden text %s" % value)
            elif key == "payload_sha256":
                if (report.get("image") or {}).get("payload_sha256") != value:
                    reasons.append("payload sha256 differs from the plan")
            elif key == "result":
                if report.get("result") != value:
                    reasons.append("run result %r != %r" % (report.get("result"), value))
            else:
                reasons.append("unknown expectation key %r (plan bug, not pass)"
                               % key)
        results.append(dict(name=name, passed=not reasons, reasons=reasons,
                            expect=check.get("expect", {})))
    summary = dict(plan=str(host_to_wsl(plan_path)), checks=len(results),
                   passed=sum(1 for row in results if row["passed"]),
                   failed=[row for row in results if not row["passed"]],
                   frames=len(steps), distinct_frames=len(distinct),
                   painted_max=painted_max, ocr_frames=len(ocr_rows),
                   results=results)
    (out / "check.json").write_text(json.dumps(summary, indent=2,
                                               ensure_ascii=False) + "\n")
    for row in results:
        progress("check %-28s %s%s" % (row["name"], "PASS" if row["passed"] else "FAIL",
                                       "" if row["passed"] else " <- " +
                                       "; ".join(row["reasons"])))
    return 0 if summary["failed"] == [] else 1


def cmd_check(args):
    return evaluate_checks(host_to_wsl(args.dir).resolve(), args.plan)


# --------------------------------------------------------------------- tree
BT = chr(96)


def build_tree_markdown(out):
    """Render a dump-all walk as a readable menu tree.

    The dump records actions and screen hashes, never item names (names would
    have to be guessed from pixels). OCR text is attached when it exists, and
    every node keeps its hash so any claim can be re-checked against the PNG.
    """
    dump_path = out / "run" / "menu_dump.json"
    if not dump_path.exists():
        raise SystemExit("no dump in %s (run with --dump-all first)" % out)
    payload = json.loads(dump_path.read_text())
    dump = payload.get("dump") or payload
    nodes = dump.get("nodes") or []
    edges = dump.get("edges") or []
    if not nodes:
        raise SystemExit("dump has no nodes: %s" % dump_path)
    ocr_path = out / "ocr.json"
    ocr_rows = json.loads(ocr_path.read_text())["rows"] if ocr_path.exists() else []
    report = {}
    if (out / "qmenu_report.json").exists():
        report = json.loads((out / "qmenu_report.json").read_text())
    summary = dump.get("summary") or {}

    def ocr_for(node):
        prefix = "d%d-" % node["index"]
        rows = [row for row in ocr_rows if Path(row["frame"]).name.startswith(prefix)]
        lines = []
        for row in rows:
            for line in row["ocr"]["lines"]:
                if line not in lines:
                    lines.append(line)
        return lines

    children = {}
    for edge in edges:
        children.setdefault(edge["parent"], []).append(edge)
    lines = ["# menu tree", "",
             "- image: " + BT + str((report.get("image") or {}).get("payload_sha256")) + BT,
             "- nodes: %d, screens: %d" % (len(nodes), summary.get("screens", 0)),
             "- OCR: %s" % ("attached" if ocr_rows else "not run (qmenu ocr --dir)"),
             ""]
    root = [edge for edge in edges if edge["parent"] is None]
    if not root:
        lines.append("_(no edge from the live view: the walk never left the anchor)_")
    seen = set()

    def walk(edges_here, depth):
        for edge in edges_here:
            child = nodes[edge["child"]]
            if child["index"] in seen:
                continue
            seen.add(child["index"])
            keys = " ".join(item["key"] for item in child["path"])
            indent = "  " * depth
            values = ", ".join("%s=%s" % (name, value)
                               for name, value in sorted(child["values"].items()))
            lines.append("%s- %s%s%s %s%s" % (
                indent, BT, keys, BT, child["screen_sha256"][:12],
                " changed" if edge["screen_changed"] else " unchanged"))
            if values:
                lines.append("%s  - ram: %s" % (indent, values))
            for text in ocr_for(child)[:6]:
                lines.append("%s  - %s" % (indent, text))
            walk(children.get(child["index"], []), depth + 1)

    walk(root, 0)
    if not seen:
        for node in nodes[:40]:
            keys = " ".join(item["key"] for item in node["path"])
            lines.append("- %s%s%s %s" % (BT, keys, BT, node["screen_sha256"][:12]))
    lines += ["", "Item names are not read from the LCD: a node is a screen hash plus",
              "the key path that reached it. Attach a measured recipe to name it."]
    return "\n".join(lines) + "\n"


def cmd_tree(args):
    out = host_to_wsl(args.dir).resolve()
    text = build_tree_markdown(out)
    if args.out:
        target = host_to_wsl(args.out)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
        progress("tree -> %s" % target)
    else:
        print(text, end="")
    return 0


# ------------------------------------------------------------------- doctor
def cmd_doctor(args):
    rows, ok = [], True

    def check(name, condition, detail):
        nonlocal ok
        ok = ok and bool(condition)
        rows.append(dict(check=name, passed=bool(condition), detail=str(detail)))

    check("z9m harness tools", all((Z9M_TOOLS / name).exists() for name in REQUIRED_TOOLS),
          "%s (%d/%d files)" % (Z9M_TOOLS,
                                sum((Z9M_TOOLS / n).exists() for n in REQUIRED_TOOLS),
                                len(REQUIRED_TOOLS)))
    check("vendored engine", (ENGINE / "z9menu.py").exists(), ENGINE / "z9menu.py")
    qemu = Path(args.qemu)
    check("qemu-system-aarch64", qemu.exists() and os.access(qemu, os.X_OK),
          "%s (%s B)" % (qemu, qemu.stat().st_size if qemu.exists() else 0))
    raw = Path(args.raw)
    check("14-bit sensor RAW", raw.exists(), "%s (%s B)" % (raw, raw.stat().st_size
                                                           if raw.exists() else 0))
    for module in ("PIL", "tesseract"):
        if module == "PIL":
            try:
                import PIL                                  # noqa: F401
                check("python PIL", True, PIL.__version__)
            except Exception as exc:
                check("python PIL", False, repr(exc))
        else:
            found = subprocess.run(["which", "tesseract"], capture_output=True, text=True)
            check("tesseract OCR", found.returncode == 0, found.stdout.strip() or "missing")
    check("machine lock", os.access(LOCK.parent, os.W_OK), LOCK)
    check("run root", True, RUN_ROOT)
    if ok:
        try:
            import_engine()
            check("engine import", True, "z9menu imported with z9m tools")
        except Exception as exc:
            check("engine import", False, repr(exc))
    print(json.dumps(dict(ok=ok, rows=rows), indent=2, ensure_ascii=False))
    return 0 if ok else 1


def cmd_image(args):
    out = host_to_wsl(args.out).resolve()
    info = resolve_image(args.image, out)
    print(json.dumps(info, indent=2, ensure_ascii=False))
    return 0


def cmd_recipes(args):
    recipes = load_recipes()
    if not recipes:
        raise SystemExit("no recipes.json next to qmenu.py")
    for name in sorted(recipes):
        row = recipes[name]
        print("%-28s %-46s %s" % (name, row["actions"], row.get("note", "")))
    return 0


# --------------------------------------------------------------------- main
def main(argv=None):
    try:
        import resource
        resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    except Exception:
        pass
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)

    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--qemu", type=host_to_wsl, default=DEFAULT_QEMU)
    common.add_argument("--raw", type=host_to_wsl, default=DEFAULT_RAW)

    doctor = sub.add_parser("doctor", parents=[common], help="environment self-check")
    doctor.set_defaults(func=cmd_doctor)

    image = sub.add_parser("image", help="container -> eg payload")
    image.add_argument("--image", required=True)
    image.add_argument("--out", default=str(RUN_ROOT / "image"))
    image.set_defaults(func=cmd_image)

    recipes = sub.add_parser("recipes", help="list measured navigation recipes")
    recipes.set_defaults(func=cmd_recipes)

    run = sub.add_parser("run", parents=[common], help="boot an image and drive it")
    run.add_argument("--image", required=True, help="container .bin or eg payload")
    run.add_argument("--out", default=None, help="fresh output directory")
    run.add_argument("--actions", help="e.g. menu,menu,down*8,ok")
    run.add_argument("--path", help="recipe name from recipes.json")
    run.add_argument("--recipe", help="recipe name from recipes.json")
    run.add_argument("--plan", help="JSON step plan [{key,label,gap_s,press_ms}]")
    run.add_argument("--probe",
                     help="extra NAME=0xADDR value globals read after every step, "
                          "comma separated (e.g. mode=0xA03D9D218)")
    run.add_argument("--dump-all", action="store_true", help="breadth-first menu walk")
    run.add_argument("--shots", type=int, default=0, help="plain LCD sampling only")
    run.add_argument("--interval", type=float, default=5.0)
    run.add_argument("--scan", type=int, default=0)
    run.add_argument("--cycle", type=int, default=0)
    run.add_argument("--options", type=int, default=0)
    run.add_argument("--seconds", type=int, default=600)
    run.add_argument("--liveview-timeout", type=float, default=1800.0)
    run.add_argument("--gap-seconds", type=float, default=0.6)
    run.add_argument("--press-ms", type=int, default=60)
    run.add_argument("--settle-timeout", type=float, default=4.0)
    run.add_argument("--max-depth", type=int, default=2)
    run.add_argument("--max-items", type=int, default=24)
    run.add_argument("--no-frames", action="store_true")
    run.add_argument("--ocr", action="store_true", help="OCR the frames after the run")
    run.add_argument("--ocr-lang", default="eng")
    run.add_argument("--checks", help="check plan JSON evaluated after the run")
    run.add_argument("--strict-sha", action="store_true",
                     help="do not set WL_ALLOW_MODIFIED (guest.py then demands the "
                          "stock C5.32 payload sha and patched images are refused)")
    run.add_argument("--extra-machine",
                     default="snapshot-register-image=0x15080000:0xF000;"
                             "0x15280000:0x1000",
                     help="extra -M fragments, '|' separated (default: the 1508 "
                          "register fixture the capture sequence needs)")
    run.add_argument("--no-extra-machine", action="store_true",
                     help="run with the bare machine description")
    run.add_argument("--lock", default=str(LOCK))
    run.add_argument("--no-wait", action="store_true", help="fail instead of queueing")
    run.add_argument("--lock-timeout", type=int, default=14400)
    run.add_argument("--force", action="store_true")
    run.set_defaults(func=cmd_run)

    shoot = sub.add_parser("shoot", parents=[common],
                           help="hold the shutter down and count the frames taken")
    shoot.add_argument("--image", required=True, help="container .bin or eg payload")
    shoot.add_argument("--out", default=None, help="fresh output directory")
    shoot.add_argument("--name", default=None,
                       help="run name handed to the burst driver (default z9-qmenu)")
    shoot.add_argument("--drive-mode", default="c15", choices=("c15", "c30", "ch"),
                       help="release-mode word written into guest RAM afterwards")
    shoot.add_argument("--hold-seconds", type=float, default=6.0,
                       help="how long the full-press contact stays down")
    shoot.add_argument("--bursts", type=int, default=1, help="1..4 held bursts")
    shoot.add_argument("--seconds", type=int, default=900, help="virtual-time budget")
    shoot.add_argument("--menu-actions", help="stock menu contacts played before the burst")
    shoot.add_argument("--release-mode-actions",
                       help="stock menu contacts that select the release mode")
    shoot.add_argument("--profile", help="burst driver profile JSON")
    shoot.add_argument("--burst-arg", action="append", default=[],
                       help="extra burst_sequence.py flag, repeatable (e.g. --ccomp-gpio)")
    shoot.add_argument("--strict-sha", action="store_true")
    shoot.add_argument("--extra-machine",
                       default="snapshot-register-image=0x15080000:0xF000;"
                               "0x15280000:0x1000")
    shoot.add_argument("--no-extra-machine", action="store_true")
    shoot.add_argument("--lock", default=str(LOCK))
    shoot.add_argument("--no-wait", action="store_true")
    shoot.add_argument("--lock-timeout", type=int, default=14400)
    shoot.add_argument("--force", action="store_true")
    shoot.set_defaults(func=cmd_shoot)

    ocr = sub.add_parser("ocr", help="OCR a run directory")
    ocr.add_argument("--dir", required=True)
    ocr.add_argument("--lang", default="eng")
    ocr.add_argument("--pattern", default="*.png")
    ocr.add_argument("--limit", type=int, default=0)
    ocr.set_defaults(func=cmd_ocr)

    check = sub.add_parser("check", help="evaluate a check plan against a run")
    check.add_argument("--dir", required=True)
    check.add_argument("--plan", required=True)
    check.set_defaults(func=cmd_check)

    tree = sub.add_parser("tree", help="render a dump-all walk as a menu tree")
    tree.add_argument("--dir", required=True)
    tree.add_argument("--out", help="write markdown here instead of stdout")
    tree.set_defaults(func=cmd_tree)

    args = parser.parse_args(argv)
    if args.command == "shoot" and args.out is None:
        args.out = str(RUN_ROOT / time.strftime("shoot-%Y%m%d-%H%M%S"))
    if args.command == "run":
        if args.out is None:
            args.out = str(RUN_ROOT / time.strftime("run-%Y%m%d-%H%M%S"))
        args.out = host_to_wsl(args.out)
        if args.path and not args.recipe:
            args.recipe = args.path
        recipe = (load_recipes().get(args.recipe) or {}) if args.recipe else {}
        args.mode = ("dump-all" if args.dump_all else "shots" if args.shots else
                     "plan" if args.plan else "recipe" if args.recipe else "actions")
        if args.recipe and not args.actions:
            args.actions = recipe.get("actions")
        if args.scan or args.cycle or args.options:
            extra = (args.actions + "," if args.actions else "")
            extra += ",".join(["down"] * args.scan) if args.scan else ""
            args.actions = extra.strip(",") or args.actions
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
