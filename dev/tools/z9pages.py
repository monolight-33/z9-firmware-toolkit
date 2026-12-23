#!/usr/bin/env python3
"""Z9 C5.32 page / state-table constructors (UI port toolbox).

Facts this module encodes (all verified on eg_stock.bin, see
port/MENU_PAGE_REGISTRY.md and port/Z9_MENU_SITES.json):

  * there is NO pointer registry from a menu id to a page.  The only link is
    the state table: entry(sid) at 0x44D519B0 + 96*sid, field +0x50 holds the
    page-object pointer (u64).  Stock values point at RAM cells
    (0xA028BE230 + slot*0x50); a static page VA works too (community Z8 does
    exactly that: 0x409DA9CC).
  * the mirror page-descriptor array lives at 0x44D13230 (stride 0x50,
    1539 dense slots).  Page record:
        +0x00 u32 flags     +0x04 u32 pad
        +0x08 u64 layout    +0x10 u64 rows    +0x18 u64 item-ptr array
        +0x20 u16 count     +0x22 s16[4] geom
  * a row is 11*u32 = 44 B; label id in [0], ids/help in [5]/[6], [10]=2.
  * an item struct is 0x1E0 B = 15 events of 4*u64
        (event_id, action_fn, available_fn, target_state)
    target <  0x6B8  -> switch to that state's page (top menu rows use this:
    PHOTO SHOOTING MENU -> target 25).  target 0x6B8/0x6B9 are pseudo targets
    ("stay"/"close"), 0x1B1 is the stock "currently unable" page.

No function here writes a file: every builder returns a *plan* -- a list of
{va, before, after} patches -- and apply_plan() is the single place that
touches bytes, with before-value assertions.
"""
import struct
import sys
from pathlib import Path

BASE = 0x40160000
STATE_TABLE_VA = 0x44D519B0
STATE_STRIDE = 96
STATE_N = 1396
STATE_PAGE_OFF = 0x50
RAM_STATE_BASE = 0xA028BE230
PAGE_ARRAY_VA = 0x44D13230
PAGE_STRIDE = 0x50
PAGE_SLOTS = 1539
ROW = 44
ITEM_SIZE = 0x1E0
EV_SIZE = 32
EV_COUNT = ITEM_SIZE // EV_SIZE
PSEUDO_TARGETS = (0x6B8, 0x6B9)

sys.path.insert(0, str(Path(__file__).resolve().parent))


class PagesError(Exception):
    pass


def _u64(eg, va):
    return struct.unpack_from("<Q", eg, va - BASE)[0]


# ---------------------------------------------------------------- readers
def load_state_table(eg, with_pages=True):
    """-> {sid: dict(id, va, ram08, ram28, page, page_cell, slot)} for ids 1..1395."""
    out = {}
    for sid in range(1, STATE_N):
        va = STATE_TABLE_VA + STATE_STRIDE * sid
        ent = struct.unpack_from("<12Q", eg, va - BASE)
        ident = ent[0] >> 16
        if ident != sid:
            raise PagesError("state %d: id field %#x decodes to %d" % (sid, ent[0], ident))
        page = ent[10]
        slot = None
        if RAM_STATE_BASE <= page < RAM_STATE_BASE + PAGE_SLOTS * PAGE_STRIDE:
            off = page - RAM_STATE_BASE
            if off % PAGE_STRIDE:
                raise PagesError("state %d: page %#x misaligned" % (sid, page))
            slot = off // PAGE_STRIDE
        out[sid] = {
            "id": sid, "va": va, "ram08": ent[1], "ram28": ent[5],
            "page": page, "page_cell": va + STATE_PAGE_OFF, "slot": slot,
        }
    return out


def page_slot_va(slot):
    if not 0 <= slot < PAGE_SLOTS:
        raise PagesError("page slot %d out of range" % slot)
    return PAGE_ARRAY_VA + PAGE_STRIDE * slot


def load_page(eg, va):
    off = va - BASE
    if off < 0 or off + PAGE_STRIDE > len(eg):
        raise PagesError("page %#x outside eg payload" % va)
    flags, = struct.unpack_from("<I", eg, off)
    pad, = struct.unpack_from("<I", eg, off + 4)
    layout, rows, ptrs = struct.unpack_from("<3Q", eg, off + 8)
    count, = struct.unpack_from("<H", eg, off + 0x20)
    geom = struct.unpack_from("<4h", eg, off + 0x22)
    fields, items = [], []
    if rows and ptrs and count:
        if not (BASE <= rows < BASE + len(eg)) or not (BASE <= ptrs < BASE + len(eg)):
            raise PagesError("page %#x: rows/ptrs outside payload" % va)
        for i in range(count):
            f = struct.unpack_from("<11I", eg, rows - BASE + ROW * i)
            it, = struct.unpack_from("<Q", eg, ptrs - BASE + 8 * i)
            fields.append(f)
            items.append(it)
    return {"va": va, "flags": flags, "pad": pad, "layout": layout,
            "rows": rows, "ptrs": ptrs, "count": count, "geom": geom,
            "fields": fields, "items": items}


def load_events(eg, item_va):
    """-> 15 dicts(va, index, event, action, available, target)."""
    out = []
    for k in range(EV_COUNT):
        va = item_va + EV_SIZE * k
        e, a, av, t = struct.unpack_from("<4Q", eg, va - BASE)
        out.append({"va": va, "index": k, "event": e, "action": a,
                    "available": av, "target": t})
    return out


def page_of_state(states, sid):
    return states[sid]["page"]


def page_image_va(states, sid):
    """Page record VA actually used by state sid (RAM slot resolved to mirror)."""
    e = states[sid]
    return page_slot_va(e["slot"]) if e["slot"] is not None else e["page"]


def find_state_by_page(states, page_va):
    return [s for s, e in states.items()
            if (e["slot"] is not None and page_slot_va(e["slot"]) == page_va)
            or (e["slot"] is None and e["page"] == page_va)]


# ---------------------------------------------------------------- builders
def row_bytes(fields):
    if len(fields) != 11:
        raise PagesError("a menu row is exactly 11 u32")
    return struct.pack("<11I", *fields)


def page_bytes(flags, layout, rows_va, ptrs_va, count, geom, pad=0):
    rec = (struct.pack("<II", flags, pad)
           + struct.pack("<3Q", layout, rows_va, ptrs_va)
           + struct.pack("<H", count) + struct.pack("<4h", *geom))
    if len(rec) > PAGE_STRIDE:
        raise PagesError("page record overflow")
    return rec + bytes(PAGE_STRIDE - len(rec))


def item_bytes(template, overrides):
    """overrides: {(event_index, field_name): value} with field in ev/act/av/tgt."""
    buf = bytearray(template)
    idx = {"ev": 0, "act": 1, "av": 2, "tgt": 3}
    for (k, fld), val in overrides.items():
        if not 0 <= k < EV_COUNT:
            raise PagesError("event index %d out of range" % k)
        struct.pack_into("<Q", buf, EV_SIZE * k + 8 * idx[fld], val)
    return bytes(buf)


def clone_page_plan(eg, src_va, dst_va, new_count=None, extra_row=None,
                    extra_item=None, alloc=None, insert_at=None):
    """Clone page src_va to dst_va, optionally adding one row.

    alloc: dict(rows_va=, ptrs_va=) required when new_count != src count.
    insert_at: index to insert the extra row at (default: append at the end).
      Only the rows/itemptr arrays move; the page record is re-pointed.
    Returns (plan, info) where info carries the final page layout.
    """
    src = load_page(eg, src_va)
    count = new_count if new_count is not None else src["count"]
    plan = []
    if new_count is None or new_count == src["count"]:
        rows_va, ptrs_va = src["rows"], src["ptrs"]
        fields = list(src["fields"])
        items = list(src["items"])
        if extra_row is not None:
            raise PagesError("extra_row needs new_count")
    else:
        if extra_row is None or alloc is None:
            raise PagesError("clone with new_count needs extra_row and alloc")
        if new_count != src["count"] + 1:
            raise PagesError("only +1 row supported")
        rows_va, ptrs_va = alloc["rows_va"], alloc["ptrs_va"]
        at = len(src["fields"]) if insert_at is None else int(insert_at)
        if not 0 <= at <= len(src["fields"]):
            raise PagesError("insert_at %d outside 0..%d" % (at, len(src["fields"])))
        fields = list(src["fields"][:at]) + [extra_row] + list(src["fields"][at:])
        items = list(src["items"][:at]) + [extra_item] + list(src["items"][at:])
        blob = b"".join(row_bytes(f) for f in fields)
        plan.append({"va": rows_va, "before": bytes(eg[rows_va - BASE:rows_va - BASE + len(blob)]),
                     "after": blob, "note": "rows array (%d rows)" % count})
        plan.append({"va": ptrs_va, "before": bytes(eg[ptrs_va - BASE:ptrs_va - BASE + 8 * count]),
                     "after": struct.pack("<%dQ" % count, *items), "note": "item pointer array"})
    page = page_bytes(src["flags"], src["layout"], rows_va, ptrs_va, count, src["geom"])
    plan.append({"va": dst_va, "before": bytes(eg[dst_va - BASE:dst_va - BASE + PAGE_STRIDE]),
                 "after": page, "note": "page record (clone of %#x)" % src_va})
    info = {"va": dst_va, "flags": src["flags"], "layout": src["layout"],
            "rows": rows_va, "ptrs": ptrs_va, "count": count, "geom": src["geom"],
            "fields": fields, "items": items}
    return plan, info


def wire_state_page(state_id, page_va, states=None, eg=None):
    """-> plan patch that points state_id's +0x50 at page_va."""
    if states is None:
        states = load_state_table(eg)
    ent = states[state_id]
    va = ent["page_cell"]
    before = bytes(eg[va - BASE:va - BASE + 8]) if eg is not None else None
    return {"va": va, "before": before, "after": struct.pack("<Q", page_va),
            "note": "state %d +0x50 -> %#x (was %#x)" % (state_id, page_va, ent["page"])}


def wire_event_target(eg, item_va, index, target):
    va = item_va + EV_SIZE * index + 24
    before = bytes(eg[va - BASE:va - BASE + 8])
    return {"va": va, "before": before, "after": struct.pack("<Q", target),
            "note": "item %#x event %d target -> %#x" % (item_va, index, target)}


# ---------------------------------------------------------------- strings
def append_donor_id(pool, arena_va, texts=None, langs=None, donor_id=3203):
    """Append exactly ONE string id (index N_ENTRY) without copying any blob.

    Structural constraint: string offsets must stay monotone, and t[N_ENTRY-1]
    is simultaneously "end of the last stock id" and "start of the new id".
    Therefore the ONLY zero-cost slot for the new id is the tail of the pool --
    the span of the last stock id (default id 3203).  So:

      * t_new[N_ENTRY-1] = t[donor_id]      (start of the new id)
      * t_new[N_ENTRY]   = end of that span (blob length, or carve start + len)
      * languages in <texts> get the donor's slot overwritten in place with
        their text (the donor id then reads that text -- it is the price of a
        zero-copy append; pick an id that no visible menu row uses).

    Cost: len(langs) * (N_ENTRY + 1) * 4 B of arena (12,824 B per language).
    """
    from z9strings import N_ENTRY, N_LANG, TABDIR_VA, BASE as SBASE
    texts = texts or {}
    langs = list(range(N_LANG)) if langs is None else list(langs)
    donor_id = N_ENTRY - 2 if donor_id is None else donor_id
    if donor_id != N_ENTRY - 2:
        raise PagesError("only the last stock id (%d) can donate a zero-copy slot" % (N_ENTRY - 2))
    new_id = pool.n_ids
    plan, cur = [], arena_va
    info = {"new_id": new_id, "tables": {}, "texts": {}, "carved": []}
    for L in langs:
        t = pool.t[L]
        ntab = cur
        cur += (N_ENTRY + 1) * 4
        tbl = list(t[:N_ENTRY])
        a, b = t[donor_id], t[donor_id + 1]
        text = texts.get(L)
        raw = text.encode("utf-16-le") if text is not None else None
        if raw is not None and (not set(text) <= pool.charset(L) or len(raw) > (b - a)):
            raw = None
        if raw is not None:
            base = pool.blobs[L] - SBASE
            fill = b"  " * ((b - a - len(raw)) // 2)
            before = bytes(pool.eg[base + a:base + b])
            after = raw + fill
            pool.eg[base + a:base + b] = after
            plan.append({"va": pool.blobs[L] + a, "before": before, "after": after,
                         "note": "carve label id %d lang %d (donor id %d slot)"
                                 % (new_id, L, donor_id)})
            tbl[donor_id] = a
            info["texts"][L] = {"carved": True, "len": len(raw)}
            info["carved"].append(L)
        else:
            info["texts"][L] = {"carved": False, "text": pool.get(donor_id, L)}
        tbl.append(b)
        payload = struct.pack("<%di" % (N_ENTRY + 1), *tbl)
        before = bytes(pool.eg[ntab - SBASE:ntab - SBASE + len(payload)])
        pool.eg[ntab - SBASE:ntab - SBASE + len(payload)] = payload
        plan.append({"va": ntab, "before": before, "after": payload,
                     "note": "string table + %d lang %d" % (new_id, L)})
        old = struct.unpack_from("<Q", pool.eg, TABDIR_VA - SBASE + 8 * L)[0]
        plan.append({"va": TABDIR_VA + 8 * L, "before": struct.pack("<Q", old),
                     "after": struct.pack("<Q", ntab), "note": "TABDIR[%d] -> %#x" % (L, ntab)})
        struct.pack_into("<Q", pool.eg, TABDIR_VA - SBASE + 8 * L, ntab)
        info["tables"][L] = ntab
    info["arena_end"] = cur
    info["arena_bytes"] = cur - arena_va
    return plan, info



def carve_donor_text(pool, texts=None, donor_id=3203, langs=None, default=None):
    """Rewrite the text of ONE stock id in place, in as many languages as fit.

    No tables, no TABDIR, no arena: the id keeps its own offset span, so the
    patch is a pure in-place overwrite of that id's slot in every language.
    A language is skipped when the text uses a character outside that
    language's stock charset or is longer than the slot; a skipped language
    keeps the original stock text.

    -> (plan, info{donor_id, span, texts{L: dict(carved, reason, len)}, carved,
                   skipped})
    """
    from z9strings import N_LANG, BASE as SBASE
    texts = dict(texts or {})
    langs = list(range(N_LANG)) if langs is None else list(langs)
    if default is not None:
        for L in langs:
            texts.setdefault(L, default)
    plan = []
    info = {"donor_id": donor_id, "texts": {}, "carved": [], "skipped": []}
    for L in langs:
        t = pool.t[L]
        a, b = t[donor_id], t[donor_id + 1]
        info.setdefault("span", (a, b))
        text = texts.get(L)
        if text is None:
            info["texts"][L] = {"carved": False, "reason": "no text",
                                "len": pool.get(donor_id, L)}
            info["skipped"].append(L)
            continue
        raw = text.encode("utf-16-le")
        missing = sorted({c for c in text if c not in pool.charset(L)})
        if missing:
            info["texts"][L] = {"carved": False, "text": text,
                                "reason": "charset lacks %r" % missing}
            info["skipped"].append(L)
            continue
        if len(raw) > b - a:
            info["texts"][L] = {"carved": False, "text": text,
                                "reason": "slot %d B < %d B" % (b - a, len(raw))}
            info["skipped"].append(L)
            continue
        base = pool.blobs[L] - SBASE
        fill = b"  " * ((b - a - len(raw)) // 2)
        after = raw + fill
        if len(after) < b - a and (b - a - len(raw)) % 2:
            after += b"  "[:1]
        before = bytes(pool.eg[base + a:base + a + len(after)])
        plan.append({"va": pool.blobs[L] + a, "before": before, "after": after,
                     "note": "carve id %d lang %d in place (%d B of %d)"
                             % (donor_id, L, len(raw), b - a)})
        pool.eg[base + a:base + a + len(after)] = after
        info["texts"][L] = {"carved": True, "text": text, "len": len(raw),
                            "slot": b - a}
        info["carved"].append(L)
    return plan, info


# ---------------------------------------------------------------- apply
def apply_plan(eg, plan, strict=True):
    buf = bytearray(eg)
    for p in plan:
        off = p["va"] - BASE
        if off < 0 or off + len(p["after"]) > len(buf):
            raise PagesError("patch %#x outside payload" % p["va"])
        if strict and p["before"] is not None:
            cur = bytes(buf[off:off + len(p["after"])])
            if cur != p["before"]:
                raise PagesError("patch %#x: expected %s, found %s (%s)"
                                 % (p["va"], p["before"][:8].hex(),
                                    cur[:8].hex(), p.get("note")))
        buf[off:off + len(p["after"])] = p["after"]
    return bytes(buf)


# ---------------------------------------------------------------- self test
def self_test(eg_path="port/burst_analysis/eg_stock.bin"):
    import z9strings as Z
    eg = open(eg_path, "rb").read()
    states = load_state_table(eg)
    src_va = 0x44D15580
    src = load_page(eg, src_va)
    assert src["count"] == 50 and src["rows"] == 0x42EBDF24
    who = find_state_by_page(states, src_va)
    assert 434 in who, who
    assert page_image_va(states, 434) == src_va
    dst_va = 0x40A00000
    plan, info = clone_page_plan(eg, src_va, dst_va)
    plan.append(wire_state_page(909, dst_va, states, eg))
    out = apply_plan(eg, plan)
    got = load_page(out, dst_va)
    assert got["count"] == src["count"] and got["flags"] == src["flags"]
    assert got["fields"] == src["fields"] and got["items"] == src["items"]
    for k in ("layout", "geom"):
        assert got[k] == src[k], k
    st2 = load_state_table(out)
    assert st2[909]["page"] == dst_va and st2[434]["page"] == 0xA028C0580
    # events round-trip
    ev = load_events(eg, src["items"][3])
    assert ev[0]["event"] == 0x290 and ev[5]["target"] == 0x1B1
    # idempotency: rebuild the plan against the patched image -> no-op
    st2b = load_state_table(out)
    plan2, _ = clone_page_plan(out, src_va, dst_va)
    plan2.append(wire_state_page(909, dst_va, st2b, out))
    out2 = apply_plan(out, plan2, strict=True)
    assert out2 == out, "re-deriving the plan must be a no-op"
    # strings helper cost
    pool = Z.Z9Strings(eg)
    p2, i2 = append_donor_id(pool, 0x40A10000,
                             texts={1: "Pixel shift", 8: "\u50cf\u7d20\u504f\u79fb"})
    assert i2["new_id"] == 3204
    print("self-test ok: page clone 0x%x, state 909 wired, %d patches, "
          "string arena end %#x" % (dst_va, len(plan), i2["arena_end"]))
    return True


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--eg", default="port/burst_analysis/eg_stock.bin")
    a = ap.parse_args()
    if a.selftest:
        self_test(a.eg)
    else:
        ap.print_help()
