#!/usr/bin/env python3
"""Z9 (C5.32) on-image string pool: enumerate, read by id, and WRITE one string.

    TABDIR  VA 0x42752600  (file 0x25F2600)  29 x u64 -> per-language int32 offset table
    tables  VA 0x426F79BC .. 0x4274F3EC      stride 0x3214 = 3205 int32 per language
    BLOBDIR VA 0x42DF4AC0  (file 0x2C94AC0)  29 x u64 -> per-language UTF-16LE text blob
    text    blob[L] + t[i] .. blob[L] + t[i+1]   (i = string id)

  * id 0..3203 are real strings; t[3204] is the END MARK (= blob length in bytes).
  * every language's t[] is monotone non-decreasing and t[0] == 0.
  * the 29 blobs are PACKED: end(L) == start(L+1) for every L, and
    end(28) == BLOBDIR - 2  ->  there is NO free arena inside the pool.

Consequences (measured, see port/Z9_STRINGS.md):
  * a new id CANNOT be appended for free: one extra int32 per language is needed,
    so every language table has to be relocated (29 * 12824 B = 371,896 B) and
    languages that need brand-new text also need their blob relocated
    (86328..295884 B each) -> usually outside our cave slot.
  * the cheap, safe write is "set_text": rewrite an existing id in place, at the
    END of its own slot, which only changes t[id] and leaves every neighbour
    byte-identical. If the slot is too small, the text is carved out of a
    sacrificial long string and both ids stay inside their old byte ranges.
"""
import argparse, json, struct, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / "tool"))

BASE = 0x40160000
EG_NAME = "eg1990_053200.bi"

TABDIR_VA = 0x42752600
BLOBDIR_VA = 0x42DF4AC0
TAB0_VA = 0x426F79BC
TAB_STRIDE = 0x3214
N_ENTRY = TAB_STRIDE // 4
N_ID = N_ENTRY - 1
N_LANG = 29

# Boot-safe homes for a relocated table set / for the appended text block.
# TABLES: 0x40900000 sits in the 1,235,600 B zero run 0x408C2570..0x409F0000
#   that the cold-boot copy already covers (bound 0x40C00000); the cave at
#   0x409F0000 (precapture_v2) is the next claim, so the arena ends there.
# TEXT: string offsets are signed 32-bit and must be >= the old end mark, so
#   appended text has to live ABOVE the blob pool (0x42DF4ABE).  0x43E3C490 --
#   the arena the first shared patch used -- is LIVE memory during cold boot
#   (see port/Z9_STRINGS_BOOT.md); 0x434320B8..0x4347A778 is a stock zero gap.
TABLES_VA = 0x40900000
TABLES_END = 0x409F0000
TEXT_VA = 0x434320B8
TEXT_END = 0x4347A770

LANG_NAMES = {
    0: "ja", 1: "en", 2: "de", 3: "fr", 4: "es", 5: "it", 6: "sv", 7: "nl",
    8: "zh-Hans", 9: "zh-Hant", 10: "ko", 11: "ru", 12: "th", 13: "id",
    14: "pt", 15: "pl", 16: "fi", 17: "da",
}


class Z9StringsError(Exception):
    pass


class Z9Strings:
    """Read/write access to the Z9 UI string pool inside an eg payload."""

    def __init__(self, eg):
        self.eg = bytearray(eg)
        self._orig = bytes(eg)
        self.tabs = [self.u64(TABDIR_VA + 8 * i) for i in range(N_LANG)]
        self.blobs = [self.u64(BLOBDIR_VA + 8 * i) for i in range(N_LANG)]
        # A table relocated by append_id() carries one extra int32 (the end mark
        # of the new id); canonical tables have exactly N_ENTRY.
        # A relocated table set is written with one common stride, which is how
        # the entry count is recovered (3206 + number of appended ids).
        stride = None
        if self.tabs[0] != TAB0_VA and self.tabs[1] > self.tabs[0]:
            stride = (self.tabs[1] - self.tabs[0]) // 4
        self.t = []
        for L in range(N_LANG):
            if self.tabs[L] == TAB0_VA + L * TAB_STRIDE:
                n = N_ENTRY
            elif stride:
                n = stride
            else:
                n = N_ENTRY + 1
            self.t.append(list(struct.unpack_from("<%di" % n, self.eg,
                                                 self.tabs[L] - BASE)))
        self.n_ids = max(len(t) - 1 for t in self.t)
        self._validate()

    def extended_langs(self):
        return [L for L in range(N_LANG) if len(self.t[L]) > N_ENTRY]

    def u64(self, va):
        return struct.unpack_from("<Q", self.eg, va - BASE)[0]

    def _validate(self):
        # pristine == every table still sits at TAB0_VA + i*stride.  After an
        # append_id() some tables/blob bases live in the arena, so only the
        # per-table invariants below are unconditional.
        self.pristine = all(self.tabs[i] == TAB0_VA + i * TAB_STRIDE
                            for i in range(N_LANG))
        if self.pristine:
            for i in range(N_LANG - 1):
                if self.blobs[i + 1] <= self.blobs[i]:
                    raise Z9StringsError("blob dir not ascending at lang %d" % i)
        eg_lo, eg_hi = BASE, BASE + len(self.eg)
        for L in range(N_LANG):
            if not (eg_lo <= self.blobs[L] < eg_hi):
                raise Z9StringsError("lang %d blob base %#x outside image"
                                     % (L, self.blobs[L]))
            if self.blobs[L] + self.lang_size(L) > eg_hi:
                raise Z9StringsError("lang %d blob overruns image" % L)
        for L in range(N_LANG):
            t = self.t[L]
            if t[0] != 0:
                raise Z9StringsError("lang %d t[0]=%d" % (L, t[0]))
            for i in range(len(t) - 1):
                if t[i] > t[i + 1]:
                    raise Z9StringsError("lang %d not monotone at id %d" % (L, i))

    def span(self, sid, lang):
        if not (0 <= sid < self.n_ids):
            raise Z9StringsError("id %d out of range 0..%d" % (sid, self.n_ids - 1))
        if sid + 1 >= len(self.t[lang]):
            raise Z9StringsError(
                "id %d has no table entry in lang %d (only langs %s were "
                "extended)" % (sid, lang, self.extended_langs()))
        if self.t[lang][sid + 1] < self.t[lang][sid]:
            raise Z9StringsError("lang %d id %d has a broken span" % (lang, sid))
        if not (0 <= lang < N_LANG):
            raise Z9StringsError("lang %d out of range 0..%d" % (lang, N_LANG - 1))
        return self.t[lang][sid], self.t[lang][sid + 1]

    def get_raw(self, sid, lang):
        a, b = self.span(sid, lang)
        base = self.blobs[lang] - BASE
        return bytes(self.eg[base + a:base + b])

    def get(self, sid, lang):
        return self.get_raw(sid, lang).decode("utf-16-le", "replace")

    def find(self, needle, lang=1, limit=None):
        n = needle.lower()
        out = []
        for sid in range(self.n_ids):
            t = self.get(sid, lang)
            if n in t.lower():
                out.append((sid, t))
                if limit and len(out) >= limit:
                    break
        return out

    def charset(self, lang):
        cs = set()
        for sid in range(N_ID):
            cs.update(self.get(sid, lang))
        return cs

    def lang_size(self, lang):
        return self.t[lang][N_ENTRY - 1]

    def arena_free(self):
        end = self.blobs[N_LANG - 1] + self.lang_size(N_LANG - 1)
        return end, BLOBDIR_VA

    def diff_report(self):
        out, start = [], None
        for i in range(len(self._orig)):
            if self._orig[i] != self.eg[i]:
                if start is None:
                    start = i
            elif start is not None:
                out.append({"va": BASE + start, "len": i - start})
                start = None
        if start is not None:
            out.append({"va": BASE + start, "len": len(self.eg) - start})
        return out

    # ---- writing -------------------------------------------------------
    # IMPORTANT structural fact (cost me one bug): t[sid] is BOTH the start of
    # id sid and the END of id sid-1.  So moving t[sid] backwards truncates the
    # PREVIOUS id.  The only zero-side-effect write is therefore: put the new
    # text at the FRONT of the slot and pad the rest with spaces (U+0020),
    # leaving t[sid] and t[sid+1] untouched.
    def set_text(self, sid, lang, text, sacrifice=None, pad=" "):
        """Replace id <sid>'s text in <lang>.

        Fast path (text fits the existing slot): bytes are written from the
        start of the slot and the remainder is padded with 'pad' (default
        space), so t[sid]/t[sid+1] do not move and NO other id changes.
        Slow path (text longer than the slot): the text is carved out of
        'sacrifice' (default: the longest string of that language); that string
        loses its head, everything else inside the blob stays byte-identical.
        """
        raw = text.encode("utf-16-le")
        t = self.t[lang]
        base = self.blobs[lang] - BASE
        a, b = t[sid], t[sid + 1]
        if b - a >= len(raw):
            fill = pad.encode("utf-16-le") * ((b - a - len(raw)) // 2)
            self.eg[base + a:base + b] = raw + fill
            return {"mode": "in-place", "id": sid, "lang": lang,
                    "slot": b - a, "used": len(raw), "padded": (b - a - len(raw)) // 2,
                    "sacrifice": None}
        if sacrifice is None:
            sacrifice = max(range(N_ID), key=lambda i: t[i + 1] - t[i])
        if sacrifice == sid:
            raise Z9StringsError("sacrifice id equals target id")
        sa, sb = t[sacrifice], t[sacrifice + 1]
        if sb - sa < len(raw):
            raise Z9StringsError("sacrifice id %d slot %d B < %d B needed"
                                 % (sacrifice, sb - sa, len(raw)))
        # write our text at the START of the sacrifice slot and let the target id
        # point there; the sacrifice keeps pointing at its own (now truncated) text.
        self.eg[base + sa:base + sa + len(raw)] = raw
        t[sid] = sa
        return {"mode": "carve", "id": sid, "lang": lang, "sacrifice": sacrifice,
                "slot": b - a, "used": len(raw), "carved_at": sa}

    def append_plan(self, texts, arena_va, arena_end, donor=1881, langs=None):
        """Cost of appending ONE new id (number = N_ID = 3204).

        Structural constraint: t[N_ID] is BOTH the start of the new id and the
        end mark of id 3203, so it is pinned at the blob's current end.  The new
        string therefore has to sit right after the blob's bytes -- which means
        the language's blob has to be RELOCATED, not patched in place.  A table
        of N_ENTRY+1 (=3206) int32 is needed as well, so the language's table is
        relocated too.

        Cost is per language: 12,824 B table + lang_size blob + text.  With
        <langs> you only pay for the languages you actually write; the other 28
        keep their pointers and cannot resolve id 3204 (they read past the end
        of their table -> garbage; see Z9_STRINGS.md, section 4).
        Languages in <langs> without explicit text get donor's bytes.
        """
        langs = list(range(N_LANG)) if langs is None else sorted(langs)
        for L in langs:
            if not (0 <= L < N_LANG):
                raise Z9StringsError("bad language %r" % (L,))
        tab_bytes = len(langs) * (N_ENTRY + 1) * 4
        blob_bytes = sum(self.lang_size(L) for L in langs)
        text_bytes, per_lang = 0, {}
        for L in langs:
            s = texts.get(L)
            per_lang[L] = (len(s.encode("utf-16-le")) if s is not None
                           else self.t[L][donor + 1] - self.t[L][donor])
            text_bytes += per_lang[L]
        need = tab_bytes + blob_bytes + text_bytes
        free = arena_end - arena_va
        return {"new_id": N_ID, "langs": langs, "table_bytes": tab_bytes,
                "blob_bytes": blob_bytes, "text_bytes": text_bytes,
                "total_need": need, "arena_free": free, "fits": need <= free,
                "arena_va": "%#x" % arena_va, "arena_end": "%#x" % arena_end,
                "per_lang_text": per_lang,
                "langs_with_text": sorted(L for L in langs if L in texts),
                "ids_unresolvable_in": [L for L in range(N_LANG) if L not in langs]}

    def append_id(self, texts, arena_va, arena_end, donor=1881, langs=None):
        """Actually append id N_ID.  Requires the arena from append_plan()."""
        plan = self.append_plan(texts, arena_va, arena_end, donor, langs)
        if not plan["fits"]:
            raise Z9StringsError("arena too small: need %d B, have %d B"
                                 % (plan["total_need"], plan["arena_free"]))
        langs = plan["langs"]
        cur = arena_va
        new_tab = {}
        for L in langs:
            new_tab[L] = cur
            cur += (N_ENTRY + 1) * 4
        new_blob = {}
        for L in langs:
            cur = (cur + 7) & ~7
            new_blob[L] = cur
            cur += self.lang_size(L) + plan["per_lang_text"][L]
        for L in langs:
            base = self.blobs[L] - BASE
            old = self.t[L][:N_ENTRY]          # indices 0..3204; t[3204] = end mark
            old_len = old[N_ENTRY - 1]
            blob_va = new_blob[L]
            bdst = blob_va - BASE
            self.eg[bdst:bdst + old_len] = self.eg[base:base + old_len]
            s = texts.get(L)
            if s is None:
                a, b = self.t[L][donor], self.t[L][donor + 1]
                raw = bytes(self.eg[base + a:base + b])
            else:
                raw = s.encode("utf-16-le")
            self.eg[bdst + old_len:bdst + old_len + len(raw)] = raw
            tdst = new_tab[L] - BASE
            struct.pack_into("<%di" % N_ENTRY, self.eg, tdst, *old)
            # index 3204 = start of the new id (= old end mark, id 3203 intact)
            # index 3205 = end of the new id
            struct.pack_into("<i", self.eg, tdst + N_ENTRY * 4, old_len + len(raw))
            struct.pack_into("<Q", self.eg, BLOBDIR_VA - BASE + 8 * L, blob_va)
            struct.pack_into("<Q", self.eg, TABDIR_VA - BASE + 8 * L, new_tab[L])
            self.blobs[L] = blob_va
            self.tabs[L] = new_tab[L]
        for L in langs:
            self.t[L] = list(struct.unpack_from(
                "<%di" % (N_ENTRY + 1), self.eg, self.tabs[L] - BASE))
        self.n_ids = min(len(self.t[L]) - 1 for L in langs)
        plan["new_n_ids"] = self.n_ids
        plan["done"] = True
        plan["alloc_end"] = "%#x" % cur
        return plan


    def append_id_shared(self, texts, arena_va, arena_end, fallback_lang=1):
        """Safest append: relocate ALL 29 tables, point the new id at ONE text
        block placed ABOVE the whole blob pool.

        Why: index 3204 is the end mark of id 3203 AND the start of the new id,
        so its offset must equal the blob length -- i.e. the text has to sit
        right after the blob.  Rather than copying 29 blobs (~6.9 MB) this
        variant keeps the blobs in place and stores (text_va - blob_base) as the
        new offset; because the offset is a signed 32-bit value the text block
        must live ABOVE max(blobs) = 0x42DF4ABE to stay positive for every
        language.  Cost = 29 * 12,824 B of tables + the text itself.

        Every language resolves the new id; languages without their own text get
        <fallback_lang>'s bytes (English in all languages is acceptable for a
        prototype).  No stock string, table or blob byte is altered.
        """
        if fallback_lang not in texts:
            raise Z9StringsError("fallback language %r needs a text" % (fallback_lang,))
        nnew = N_ENTRY + 2          # indices 0..3206: 3205 = new id, 3206 = its end
        tables_va = arena_va
        tables_end = tables_va + N_LANG * nnew * 4
        cur = (tables_end + 3) & ~3
        fb_raw = texts[fallback_lang].encode("utf-16-le")
        fb_va = cur
        cur += len(fb_raw)
        per_lang = {}
        for L in sorted(texts):
            if L == fallback_lang:
                continue
            cur = (cur + 3) & ~3
            raw = texts[L].encode("utf-16-le")
            per_lang[L] = (cur, raw)
            cur += len(raw)
        need = cur - arena_va
        free = arena_end - arena_va
        if need > free:
            raise Z9StringsError("arena too small: need %d B, have %d B" % (need, free))
        if fb_va <= max(self.blobs):
            raise Z9StringsError(
                "shared text %#x must sit above the blob pool end %#x "
                "(offsets are signed: a lower address gives a negative offset)"
                % (fb_va, max(self.blobs)))
        lo, hi = arena_va - BASE, cur - BASE
        if any(self.eg[lo:hi]):
            raise Z9StringsError("arena %#x..%#x is not zero-filled" % (arena_va, cur))
        self.eg[fb_va - BASE:fb_va - BASE + len(fb_raw)] = fb_raw
        for L, (va, raw) in per_lang.items():
            self.eg[va - BASE:va - BASE + len(raw)] = raw
        for L in range(N_LANG):
            va, raw = per_lang.get(L, (fb_va, fb_raw))
            off = va - self.blobs[L]
            tdst = tables_va + L * nnew * 4 - BASE
            struct.pack_into("<%di" % N_ENTRY, self.eg, tdst, *self.t[L][:N_ENTRY])
            struct.pack_into("<2i", self.eg, tdst + N_ENTRY * 4, off, off + len(raw))
            struct.pack_into("<Q", self.eg, TABDIR_VA - BASE + 8 * L,
                             tables_va + L * nnew * 4)
        self.tabs = list(struct.unpack_from("<%dQ" % N_LANG, self.eg, TABDIR_VA - BASE))
        self.t = [list(struct.unpack_from("<%di" % nnew, self.eg,
                                          self.tabs[L] - BASE)) for L in range(N_LANG)]
        self.n_ids = N_ENTRY + 1   # 0..3205; index 3204 is a hollow span (do not use)
        return {"mode": "shared", "new_id": N_ENTRY,
                "note": "index 3204 became a hollow span; the new id is 3205",
                "tables_va": "%#x" % tables_va,
                "tables_bytes": N_LANG * (N_ENTRY + 1) * 4,
                "text_va": "%#x" % fb_va, "text_bytes": len(fb_raw),
                "per_lang_text": {"%d" % L: ["%#x" % v[0], len(v[1])]
                                  for L, v in per_lang.items()},
                "total_need": need, "arena_free": free, "alloc_end": "%#x" % cur,
                "new_n_ids": self.n_ids, "done": True}


    # -- boot-safe multi-id append -----------------------------------------
    def append_all_langs(self, texts_per_lang, tables_va=TABLES_VA,
                         tables_end=TABLES_END, text_va=TEXT_VA,
                         text_end=TEXT_END, fallback_lang=1):
        """Add K new ids, readable in ALL 29 languages, without touching stock.

        texts_per_lang = {lang: [text_0, ..., text_{K-1}]}; languages that are
        absent point at <fallback_lang>'s block (English by default).

        Layout produced by one call on a stock image:
          * 29 relocated tables at tables_va, stride (3206+K)*4:
              t[0..3204]  = stock entries, t[3204] = old end mark (id 3203 intact)
              t[3205..3204+K] = cumulative text offsets of this language
            -> new ids are 3205 .. 3204+K; id 3204 is a hollow span (never use it)
          * one contiguous UTF-16LE text block per supplied language at text_va
          * the 29 u64 in TABDIR_VA point at the relocated tables

        Two different arenas are needed because the offset domain is signed:
        tables can live in the cold-copied image (0x40200000..0x40BFFFFC, see
        port/COPY_BOUND.md) but text must sit ABOVE max(blobs) == 0x42DF4ABE.
        0x43E3C490 -- the arena the first shared patch used -- is LIVE memory
        during cold boot and hangs qmenu (port/Z9_STRINGS_BOOT.md).

        Stacking: when the image already carries a pool (self.tabs[0] relocated
        at the matching tables_va), the existing ids are kept verbatim and the
        new ones are appended after them, with the text block placed above the
        already-used text.  The returned patch then covers only the new pieces,
        so it must be applied on top of the earlier pool patch.

        Returns a dict with the new ids, the arena map and a patch list in
        build_all.py format (never touches a stock byte).
        """
        langs = sorted(texts_per_lang)
        if fallback_lang not in texts_per_lang:
            raise Z9StringsError("fallback language %r needs a text" % (fallback_lang,))
        k = len(texts_per_lang[fallback_lang])
        if k < 1:
            raise Z9StringsError("need at least one text")
        for L in langs:
            if len(texts_per_lang[L]) != k:
                raise Z9StringsError("lang %d supplies %d texts, expected %d"
                                     % (L, len(texts_per_lang[L]), k))
        ncur = len(self.t[0])
        if any(len(self.t[L]) != ncur for L in range(N_LANG)):
            raise Z9StringsError("language tables have different lengths")
        # On stock the sentinel slot t[3204] stays untouched, so the first new id
        # (3205) is preceded by a hollow span at 3204.  When stacking onto an
        # image that already carries a pool, the new text continues exactly at
        # the previous text end, so t[ncur-1] doubles as the first new offset and
        # the id sequence stays dense (no further hollow).
        if self.tabs[0] == TAB0_VA:
            nnew, first_id = ncur + k + 1, ncur
        else:
            nnew, first_id = ncur + k, ncur - 1
        tab_bytes = N_LANG * nnew * 4
        tables_va &= ~3
        if tables_va + tab_bytes > tables_end:
            raise Z9StringsError("table arena too small: need %d B, have %d B"
                                 % (tab_bytes, tables_end - tables_va))
        relocated = self.tabs[0] != TAB0_VA
        if relocated:
            for L in range(N_LANG):
                want = tables_va + L * ncur * 4
                if self.tabs[L] != want:
                    raise Z9StringsError(
                        "table set of lang %d sits at %#x, expected %#x -- pass the"
                        " matching tables_va to stack onto this image"
                        % (L, self.tabs[L], want))
            lo, hi = tables_va + N_LANG * ncur * 4 - BASE, tables_va + tab_bytes - BASE
        else:
            lo, hi = tables_va - BASE, tables_va + tab_bytes - BASE
        if any(self.eg[lo:hi]):
            raise Z9StringsError("table arena %#x..%#x is not free in this image"
                                 % (lo + BASE, hi + BASE))
        # text blocks: fallback first, then the other languages in order, so the
        # whole region [cur, end) is one contiguous patch entry.
        used = 0
        for L in range(N_LANG):
            used = max(used, self.blobs[L] + self.t[L][-1])
        cur = used if self.tabs[0] != TAB0_VA else max((text_va + 3) & ~3,
                                                       (used + 3) & ~3)
        if cur <= max(self.blobs):
            raise Z9StringsError(
                "text %#x must sit above the blob pool end %#x (offsets are signed)"
                % (cur, max(self.blobs)))
        blocks = {}
        for L in [fallback_lang] + [l for l in langs if l != fallback_lang]:
            seq = []
            for text in texts_per_lang[L]:
                raw = text.encode("utf-16-le")
                if not raw or raw.endswith(b"\x00\x00\x00\x00"):
                    raise Z9StringsError("bad text %r" % text)
                seq.append((cur, raw))
                cur += len(raw)
            blocks[L] = seq
        if cur > text_end:
            raise Z9StringsError("text arena too small: need %d B, have %d B"
                                 % (cur - text_va, text_end - text_va))
        tlo, thi = blocks[fallback_lang][0][0] - BASE, cur - BASE
        if any(self.eg[tlo:thi]):
            raise Z9StringsError("text arena %#x..%#x is not free in this image"
                                 % (tlo + BASE, thi + BASE))
        for L, seq in blocks.items():
            for va, raw in seq:
                self.eg[va - BASE:va - BASE + len(raw)] = raw
        stock_lens = []
        for L in range(N_LANG):
            seq = blocks.get(L, blocks[fallback_lang])
            base = self.blobs[L]
            ends = self.t[L][ncur - 1]
            first = seq[0][0] - base
            if first < ends:
                raise Z9StringsError(
                    "lang %d text offset %#x is below its previous end mark %#x"
                    % (L, first, ends))
            appended, cum = [first], first
            for va, raw in seq:
                cum += len(raw)
                appended.append(cum)
            ents = list(self.t[L][:ncur]) + (appended[1:] if self.tabs[0] != TAB0_VA
                                             else appended)
            assert len(ents) == nnew, (len(ents), nnew)
            struct.pack_into("<%di" % nnew, self.eg,
                             tables_va + L * nnew * 4 - BASE, *ents)
            struct.pack_into("<Q", self.eg, TABDIR_VA - BASE + 8 * L,
                             tables_va + L * nnew * 4)
        self.tabs = list(struct.unpack_from("<%dQ" % N_LANG, self.eg, TABDIR_VA - BASE))
        self.t = [list(struct.unpack_from("<%di" % nnew, self.eg, self.tabs[L] - BASE))
                  for L in range(N_LANG)]
        self.n_ids = nnew - 1
        return {"mode": "all_langs",
                "new_ids": list(range(first_id, first_id + k)),
                "hollow_id": N_ENTRY,
                "note": "id %d is a hollow span between the stock end mark and the "
                        "appended text; it is new, never a stock id" % N_ENTRY,
                "stacked_on": "stock" if not relocated else "pool(%d ids)" % (ncur - N_ENTRY - 1),
                "nnew": nnew, "table_bytes": tab_bytes,
                "tables_va": "%#x" % tables_va,
                "tables_end": "%#x" % (tables_va + tab_bytes),
                "text_va": "%#x" % (blocks[fallback_lang][0][0]),
                "text_end": "%#x" % cur,
                "text_bytes": cur - blocks[fallback_lang][0][0],
                "langs_with_own_text": sorted(blocks),
                "fallback_lang": fallback_lang,
                "per_lang_text": {"%d" % L: ["%#x" % v[0] for v in seq]
                                  for L, seq in blocks.items()},
                "patch": [{"name": "lang_tabdir",
                           "eg_offset": "0x%x" % (TABDIR_VA - BASE),
                           "new": bytes(self.eg[TABDIR_VA - BASE:
                                                TABDIR_VA - BASE + 8 * N_LANG]).hex()},
                          {"name": "lang_tables",
                           "eg_offset": "0x%x" % (tables_va - BASE),
                           "new": bytes(self.eg[tables_va - BASE:
                                                tables_va + tab_bytes - BASE]).hex()},
                          {"name": "lang_text",
                           "eg_offset": "0x%x" % (blocks[fallback_lang][0][0] - BASE),
                           "new": bytes(self.eg[tlo:thi]).hex()}],
                "done": True}

def load_image(path):
    """-> (plain, body, key, k8, mods, eg_offset, eg_bytes) for a full image."""
    import decrypt_firmware as fw
    import repack_firmware as rp
    key = fw.load_key(str(ROOT / "nikon_key.json"))
    k8 = rp.load_sig(str(ROOT / "sig_z9.json"))
    plain = fw.decrypt(Path(path).read_bytes(), *key)
    body = bytearray(plain[fw.HDR:])
    mods = fw.validate_firmware(memoryview(bytes(body)))
    m = [x for x in mods if x[0] == EG_NAME][0]
    return plain, body, key, k8, mods, m[1], bytes(body[m[1]:m[1] + m[2]])


def save_image(plain, body, key, k8, mods, eg_bytes, dst):
    """Put eg_bytes back into body, re-seal (SHA-1 header + signature) and save."""
    import decrypt_firmware as fw
    import repack_firmware as rp
    off = [m for m in mods if m[0] == EG_NAME][0][1]
    body[off:off + len(eg_bytes)] = eg_bytes
    # NOTE: do NOT call fw.validate_firmware() here - the edited module's stored
    # CRC is stale by construction and validate_firmware raises instead of fixing
    # it.  rp.reseal() recomputes every module CRC, the package CRC and the
    # header SHA-1 (repack_firmware.py:229-236).
    digest = rp.reseal(body, mods, k8)
    image = fw.decrypt(digest + plain[20:fw.HDR] + bytes(body), *key)
    fw.validate_firmware(memoryview(fw.decrypt(image, *key))[fw.HDR:])  # sanity
    Path(dst).write_bytes(image)
    Path(dst).with_suffix(".eg.bin").write_bytes(eg_bytes)
    return image


def main(argv=None):
    try:                       # console is GBK on this host: never die on CJK text
        sys.stdout.reconfigure(errors="replace")
        sys.stderr.reconfigure(errors="replace")
    except Exception:
        pass
    argv = list(sys.argv[1:] if argv is None else argv)
    eg_override = None                     # accept --eg anywhere (before or after the subcommand)
    if "--eg" in argv:
        i = argv.index("--eg")
        if i + 1 >= len(argv):
            ap_ = argparse.ArgumentParser()
            ap_.error("--eg needs a value")
        eg_override = argv[i + 1]
        del argv[i:i + 2]
    ap = argparse.ArgumentParser(description="Z9 C5.32 UI string pool tool")
    ap.add_argument("--eg", default=str(ROOT / "port/burst_analysis/eg_stock.bin"))
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("info")
    sub.add_parser("langs")
    p = sub.add_parser("get")
    p.add_argument("id", type=lambda x: int(x, 0))
    p.add_argument("--lang", type=int, default=1)
    p = sub.add_parser("find")
    p.add_argument("text")
    p.add_argument("--lang", type=int, default=1)
    p.add_argument("--limit", type=int, default=20)
    p = sub.add_parser("dump")
    p.add_argument("a", type=lambda x: int(x, 0))
    p.add_argument("b", type=lambda x: int(x, 0))
    p.add_argument("--lang", type=int, default=1)
    p = sub.add_parser("set")
    p.add_argument("id", type=lambda x: int(x, 0))
    p.add_argument("--lang", type=int, required=True)
    p.add_argument("--text", required=True)
    p.add_argument("--sacrifice", type=lambda x: int(x, 0))
    p = sub.add_parser("append")
    p.add_argument("--write", action="store_true")
    p.add_argument("--image", default=str(ROOT / "out/Z_9_0532_official_patched.bin"))
    p.add_argument("--out")
    p.add_argument("--langs", default="1")
    p.add_argument("--text", default="Reverse S")
    p.add_argument("--arena", type=lambda x: int(x, 0), default=0x40B21000)
    p.add_argument("--arena-end", type=lambda x: int(x, 0), default=0x40B80000)
    p = sub.add_parser("append-shared")
    p.add_argument("--write", action="store_true")
    p.add_argument("--image", default=str(ROOT / "out/Z_9_0532_boundA.bin"))
    p.add_argument("--out")
    p.add_argument("--text", default="Reverse S")
    p.add_argument("--langs", default="")
    p.add_argument("--arena", type=lambda x: int(x, 0), default=0x43E3C490)
    p.add_argument("--arena-end", type=lambda x: int(x, 0), default=0x43E971F4)
    a = ap.parse_args(argv)
    if eg_override:
        a.eg = eg_override
    s = Z9Strings(Path(a.eg).read_bytes())
    if a.cmd == "info":
        print("eg            %s (%d B)" % (a.eg, len(s.eg)))
        print("tabdir  %#010x  blobs %#010x  langs %d  ids %d (0..%d)"
              % (TABDIR_VA, BLOBDIR_VA, N_LANG, N_ID, N_ID - 1))
        print("tab0    %#010x  stride %#x (%d int32)" % (TAB0_VA, TAB_STRIDE, N_ENTRY))
        print("blob0   %#010x  end-of-pool %#x  arena %d B"
              % (s.blobs[0], s.arena_free()[0], s.arena_free()[1] - s.arena_free()[0]))
        print("id 3203 %r | id 848 %r" % (s.get(3203, 1), s.get(848, 1)))
    elif a.cmd == "langs":
        for L in range(N_LANG):
            print("%2d %-8s base %#010x size %6d  first=%r"
                  % (L, LANG_NAMES.get(L, "?"), s.blobs[L], s.lang_size(L), s.get(0, L)[:24]))
    elif a.cmd == "get":
        print("%d [%s] %r" % (a.id, LANG_NAMES.get(a.lang, "?"), s.get(a.id, a.lang)))
    elif a.cmd == "find":
        for sid, t in s.find(a.text, a.lang, a.limit):
            print("%5d  %r" % (sid, t[:70]))
    elif a.cmd == "dump":
        for sid in range(a.a, a.b + 1):
            print("%5d  %r" % (sid, s.get(sid, a.lang)))
    elif a.cmd == "set":
        print(json.dumps(s.set_text(a.id, a.lang, a.text,
                                    sacrifice=getattr(a, "sacrifice", None))))
    elif a.cmd == "append":
        langs = [int(x) for x in a.langs.split(",") if x.strip()]
        texts = {L: a.text for L in langs}
        if a.out:                      # operate on the base image's own eg
            plain, body, key, k8, mods, _, egb = load_image(a.image)
            s = Z9Strings(egb)
        if not a.write:
            print(json.dumps(s.append_plan(texts, a.arena, a.arena_end,
                                           langs=langs), indent=1))
        else:
            plan = s.append_id(texts, a.arena, a.arena_end, langs=langs)
            print(json.dumps(plan, indent=1))
            for L in langs:
                print("id %d [%s] = %r" % (N_ID, LANG_NAMES.get(L, L),
                                           s.get(N_ID, L)))
            print("id 3203 [%s] still = %r" % (LANG_NAMES.get(langs[0], langs[0]),
                                               s.get(3203, langs[0])))
            if a.out:
                plain, body, key, k8, mods, off, _ = load_image(a.image)
                save_image(plain, body, key, k8, mods, bytes(s.eg), a.out)
                print("wrote %s (%d B)" % (a.out, len(Path(a.out).read_bytes())))
    elif a.cmd == "append-shared":
        texts = {1: a.text}
        for L in [int(x) for x in a.langs.split(",") if x.strip()]:
            texts[L] = a.text
        if a.out:
            plain, body, key, k8, mods, _, egb = load_image(a.image)
            s = Z9Strings(egb)
        if not a.write:
            print(json.dumps({"note": "cost = 29 tables + text",
                              "est_need": N_LANG * (N_ENTRY + 1) * 4 +
                                          len(a.text.encode("utf-16-le")),
                              "arena_free": a.arena_end - a.arena}, indent=1))
        else:
            plan = s.append_id_shared(texts, a.arena, a.arena_end)
            print(json.dumps(plan, indent=1))
            nid = plan["new_id"]
            got = [s.get(nid, L) for L in range(N_LANG)]
            print("new id=%d  langs=%d  all_equal=%s  distinct=%d"
                  % (nid, N_LANG, all(v == a.text for v in got), len(set(got))))
            print("id 3204 en raw bytes=%d (hollow span, do not reference)"
                  % len(s.get_raw(3204, 1)))
            print("id 3203 [en] still = %r" % (s.get(3203, 1),))
            print("id 3203 [ja] still ok=%s  len=%d"
                  % (s.get(3203, 0).endswith("DX"), len(s.get(3203, 0))))
            if a.out:
                plain, body, key, k8, mods, off, _ = load_image(a.image)
                save_image(plain, body, key, k8, mods, bytes(s.eg), a.out)
                print("wrote %s (%d B)" % (a.out, len(Path(a.out).read_bytes())))


if __name__ == "__main__":
    main()
