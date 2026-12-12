# SPDX-License-Identifier: AGPL-3.0-or-later
# XPlaM 2.0 — explainable process models
# Copyright (C) 2026 Ahmad Alelaimat
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published
# by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the
# GNU Affero General Public License for more details.
#
# You should have received a copy of the GNU Affero General Public License
# along with this program. If not, see <https://www.gnu.org/licenses/>.
"""Turn the AI reader's JSON into explainable models.

The AI's answer is treated as a proposal and checked:
- every step must quote a sentence that is really in the document (steps whose quote cannot be found
  are kept but flagged, so invented steps are visible);
- every id must exist and be used once; unknown ids are dropped, unused steps are added at the end;
- decisions need at least one branch, parallel blocks at least two;
- empty names fall back to the quoted sentence.
The checked reading becomes the same Task / Xor / And blocks the rule-based reader produces, so the
BPMN layout, explanations, rules and reports are built by XPlaM exactly as before.
"""
from __future__ import annotations

import re
from types import SimpleNamespace

from .text2bpmn import (And, Document, Extractor, Task, TextModel, TraceRow, Xor, ar_norm, detect_language,
                        fix_merged_words, segment)


def document_text(text: str, lang: str | None = None) -> tuple[str, list, str]:
    """The cleaned document the AI reads (broken lines joined, glued words split), its paragraphs and language."""
    lang = lang if lang in ("en", "ar") else detect_language(text)
    probe = Extractor(lang)
    paras = segment(text, lang, probe._has_action)
    return "\n".join(p.text for p in paras), paras, lang


def _words(t: str, lang: str) -> list[str]:
    if lang == "ar":
        t = fix_merged_words(ar_norm(t))
        t = re.sub(r"[إأآ]", "ا", t).replace("ة", "ه").replace("ى", "ي")
    return re.findall(r"[A-Za-zء-ي0-9]{2,}", t.lower())


class _Sentences:
    """The document's sentences, numbered as in the 'How the text was read' table, with quote matching."""

    def __init__(self, paras: list, lang: str):
        self.lang = lang
        self.rows = [(i + 1, raw, p) for i, (raw, p) in enumerate(Extractor(lang).sentences(paras))]
        self.bags = [set(_words(raw, lang)) for _, raw, _ in self.rows]

    def find(self, quote: str, after: int = 0) -> tuple[int, str, float]:
        """(sentence number, sentence, share of the quote's words found there). Prefers sentences after `after`."""
        q = _words(quote or "", self.lang)
        if not q or not self.rows:
            return 0, "", 0.0
        qs = set(q)
        best = (0, "", 0.0)
        for (n, raw, _), bag in zip(self.rows, self.bags):
            if not bag:
                continue
            share = len(qs & bag) / len(qs)
            # a long quote may span two sentences: also try this sentence with the next one
            if share < 0.9 and n < len(self.rows):
                both = bag | self.bags[n]
                share = max(share, 0.97 * len(qs & both) / len(qs))
            score = share + (0.02 if n > after else 0)
            if score > best[2] + (0.02 if best[0] > after else 0):
                best = (n, raw, share)
        return best


def _proc_blocks(proc: dict, sents: _Sentences, lang: str, warnings: list):
    """(main blocks, all tasks, rules, rule_targets, trace readings) for one procedure."""
    en = lang == "en"
    steps = {}
    for st in proc.get("steps") or []:
        sid = str(st.get("id") or "").strip()
        if not sid or sid in steps:
            warnings.append(("A step without an id, or with a repeated id, was ignored: " if en else
                             "تم تجاهل خطوة بلا معرّف أو بمعرّف مكرر: ") + str(st.get("name", ""))[:60])
            continue
        steps[sid] = st
    used, tasks, readings, by_id = set(), [], {}, {}
    last_n = [0]

    def read(n, text):
        if n:
            readings.setdefault(n, []).append(text)

    def build(ids, depth=0):
        out = []
        for sid in ids or []:
            sid = str(sid).strip()
            if sid not in steps:
                warnings.append(f"Unknown step id '{sid}' was ignored." if en else f"تم تجاهل معرّف خطوة غير معروف: {sid}")
                continue
            if sid in used:
                warnings.append(f"Step '{sid}' was used twice; the second use was ignored." if en else
                                f"استُخدمت الخطوة {sid} مرتين؛ تم تجاهل الاستخدام الثاني.")
                continue
            if depth > 12:
                warnings.append("Decisions nested too deeply were cut." if en else "تم قطع قرارات متداخلة بعمق كبير.")
                continue
            used.add(sid)
            st = steps[sid]
            kind = st.get("kind", "task")
            n, sent, share = sents.find(st.get("source", ""), last_n[0])
            name = re.sub(r"\s+", " ", str(st.get("name") or "")).strip(" .،:")
            if kind == "task":
                found = share >= 0.6
                if n and found:
                    last_n[0] = n
                if not name:
                    name = " ".join((st.get("source") or sent).split()[:6]) or sid
                t = Task(label=name, actor=str(st.get("actor") or "").strip(), goal=str(st.get("goal") or "").strip(),
                         pre=str(st.get("condition") or "").strip(), sentence=n if found else 0,
                         source=sent if found else str(st.get("source") or ""))
                tasks.append(t)
                by_id[sid] = t
                if found:
                    read(n, (f"Step «{name}»" if en else f"خطوة «{name}»") +
                         (f" — {t.actor}" if t.actor else ""))
                else:
                    warnings.append((f"The step «{name}» quotes a sentence that was not found in the document; check it."
                                     if en else f"الخطوة «{name}» تستند إلى جملة لم يُعثر عليها في المستند؛ يرجى التحقق منها."))
                out.append(t)
            elif kind == "decision":
                branches = []
                for br in st.get("branches") or []:
                    blocks = build(br.get("steps") or [], depth + 1)
                    cond = str(br.get("condition") or "").strip()
                    if blocks and isinstance(blocks[0], Task):
                        blocks[0].branch_cond = cond
                    branches.append([cond, False, blocks, bool(br.get("ends_process"))])
                if not branches:
                    warnings.append((f"The decision «{name}» had no paths and was left out." if en else
                                     f"القرار «{name}» بلا مسارات فتم حذفه."))
                    continue
                if len(branches) == 1:                       # one stated path: add the implicit "otherwise"
                    branches.append(["", False, [], False])
                x = Xor(branches=branches, sentence=n)
                x.question = name
                if n and share >= 0.6:
                    read(n, (f"Decision «{name}»: " if en else f"قرار «{name}»: ") +
                         " / ".join(b[0] for b in branches if b[0]))
                out.append(x)
            else:                                            # parallel
                brs = [build(br.get("steps") or [], depth + 1) for br in st.get("branches") or []]
                brs = [b for b in brs if b]
                if len(brs) >= 2:
                    out.append(And(branches=brs))
                    if n and share >= 0.6:
                        read(n, "Parallel steps" if en else "خطوات متوازية")
                else:
                    out += [b for br in brs for b in br]
        return out

    main = build(proc.get("main") or [])
    rest = [sid for sid in steps if sid not in used]
    if rest:
        warnings.append((f"{len(rest)} step(s) not placed in the flow were added at the end." if en else
                         f"أُضيفت {len(rest)} خطوة لم توضع في التسلسل إلى نهاية العملية."))
        main += build(rest)
    rules, targets = [], {}
    for r in proc.get("rules") or []:
        txt = str(r.get("text") or "").strip()
        if not txt:
            continue
        first = min([t.sentence for t in tasks if t.sentence] or [0])
        n, sent, share = sents.find(txt, max(0, first - 15))     # prefer this procedure's part of the text
        rules.append(TraceRow(n if share >= 0.6 else 0, txt, ""))
        tgt = by_id.get(str(r.get("applies_to") or "").strip())
        targets[len(rules) - 1] = tgt
        if n and share >= 0.6:
            read(n, (f"Rule → «{tgt.label}»" if tgt else "Rule (whole procedure)") if en else
                 (f"قاعدة ← «{tgt.label}»" if tgt else "قاعدة (للإجراء كله)"))
    return main, tasks, rules, targets, readings


def models_from_ai(data: dict, text: str, cfg: dict | None = None, lang: str | None = None) -> Document:
    """Build the explainable models (one per procedure) from the AI reader's checked JSON."""
    from .errors import AIError
    _, paras, lang = document_text(text, lang)
    lang = data.get("language") if data.get("language") in ("en", "ar") else lang
    en = lang == "en"
    sents = _Sentences(paras, lang)
    ai = data.get("_ai") or {}
    model = ai.get("model") or "AI"
    note = f"read by AI ({model})" if en else f"قراءة بالذكاء الاصطناعي ({model})"
    models, all_read = [], {}
    for proc in data.get("procedures") or []:
        warnings = []
        main, tasks, rules, targets, readings = _proc_blocks(proc, sents, lang, warnings)
        if not tasks:
            continue
        for n, rs in readings.items():
            all_read.setdefault(n, []).extend(rs)
        lo = min([t.sentence for t in tasks if t.sentence] or [0])
        hi = max([t.sentence for t in tasks if t.sentence] or [0])
        trace = []
        for n, raw, p in sents.rows:
            if lo and (lo - 25 <= n <= hi + 3):              # this procedure's part of the document
                rs = readings.get(n)
                trace.append(TraceRow(n, raw, " · ".join(rs) if rs else
                                      ("Not a step (AI)" if en else "ليست خطوة (حسب القراءة بالذكاء الاصطناعي)")))
        ex = SimpleNamespace(main=main, tasks=tasks, rules=rules, rule_targets=targets, trace=trace,
                             start_event=str(proc.get("start_event") or "").strip(),
                             title=str(proc.get("title") or "").strip(), warnings=warnings)
        title = ex.title or str(data.get("document_title") or "")
        models.append(TextModel(None, cfg or {}, lang, title, extractor=ex, source_note=note))
    if not models:
        raise AIError("The AI found no process steps in this document." if en else
                      "لم يعثر الذكاء الاصطناعي على خطوات عملية في هذا المستند.",
                      "Check that the file describes a procedure, or try the rule-based reader.")
    skipped = [(str(s.get("title") or "").strip() or ("Section" if en else "قسم"), None, str(s.get("reason") or ""))
               for s in data.get("not_modelled") or []]
    doc = Document(str(data.get("document_title") or models[0].title), lang, models, skipped)
    doc.ai = ai
    return doc


# --------------------------------------------------------------------------- long documents in parts
def split_parts(paras: list, max_chars: int) -> list[str]:
    """Cut the document into parts of at most max_chars, at procedure headings where possible.
    Header-table cells, legislation lists and form templates ('meta') are not sent."""
    sections, cur = [], []
    for p in paras:
        if p.kind == "meta":
            continue
        if p.kind == "heading" and cur:
            sections.append(cur)
            cur = []
        cur.append(p.text)
    if cur:
        sections.append(cur)
    parts, buf = [], []

    def flush():
        if buf:
            parts.append("\n".join(buf))
            buf.clear()

    def size():
        return sum(len(x) + 1 for x in buf)

    for sec in sections:
        text = "\n".join(sec)
        if len(text) <= max_chars:
            if size() + len(text) > max_chars:
                flush()
            buf.append(text)
            continue
        flush()                                     # a section longer than one part: cut between paragraphs
        for line in sec:
            pieces = [line] if len(line) <= max_chars else \
                [x for x in re.split(r"(?<=[.!?؟؛;])\s+", line) if x]
            for piece in pieces:
                while len(piece) > max_chars:       # one huge sentence
                    if buf:
                        flush()
                    parts.append(piece[:max_chars])
                    piece = piece[max_chars:]
                if size() + len(piece) > max_chars:
                    flush()
                buf.append(piece)
        flush()
    flush()
    return [p for p in parts if p.strip()]


def _norm_title(t: str) -> str:
    t = re.sub(r"[إأآ]", "ا", str(t or "")).replace("ة", "ه")
    return re.sub(r"\W+", "", t).lower()


def _join(target: dict, proc: dict) -> None:
    """Add a procedure's continuation (from a later part) to the same procedure; repeated steps are dropped."""
    def sig(st):
        return (str(st.get("kind")), re.sub(r"\s+", " ", str(st.get("name") or "")).strip(),
                str(st.get("actor") or "").strip(), re.sub(r"\W+", "", str(st.get("source") or ""))[:80])
    have = {sig(st): st["id"] for st in target["steps"]}
    alias = {}
    for st in proc["steps"]:
        if sig(st) in have:
            alias[st["id"]] = have[sig(st)]
    used = {x for x in target["main"]} | {x for st in target["steps"] for b in st.get("branches") or []
                                          for x in b.get("steps") or []}
    for st in proc["steps"]:
        if st["id"] in alias:
            continue
        st["branches"] = [dict(b, steps=[alias.get(x, x) for x in b.get("steps") or []
                                         if alias.get(x, x) not in used]) for b in st.get("branches") or []]
        target["steps"].append(st)
    target["main"] += [alias.get(x, x) for x in proc["main"] if alias.get(x, x) not in used and x not in alias]
    known = {(r.get("text") or "").strip() for r in target["rules"]}
    target["rules"] += [dict(r, applies_to=alias.get(r.get("applies_to"), r.get("applies_to")))
                        for r in proc["rules"] if (r.get("text") or "").strip() not in known]
    if not target.get("start_event") and proc.get("start_event"):
        target["start_event"] = proc["start_event"]


def _merge(results: list[dict]) -> dict:
    """One answer from the answers for each part (a procedure cut between two parts is joined again)."""
    out = {"document_title": "", "language": "", "procedures": [], "not_modelled": []}
    usage = {"input_tokens": 0, "output_tokens": 0, "cost_usd": 0.0, "cached": True, "request_ids": []}
    seen_nm = set()
    for i, r in enumerate(results, 1):
        out["document_title"] = out["document_title"] or str(r.get("document_title") or "")
        out["language"] = out["language"] or str(r.get("language") or "")
        for k, proc in enumerate(r.get("procedures") or []):
            if not isinstance(proc, dict):
                continue
            pre = f"p{i}_"
            ren = {str(st.get("id")): pre + str(st.get("id")) for st in proc.get("steps") or [] if isinstance(st, dict)}

            def rid(x):
                return ren.get(str(x), pre + str(x))
            steps = []
            for st in proc.get("steps") or []:
                if not isinstance(st, dict):
                    continue
                st = dict(st, id=rid(st.get("id")))
                st["branches"] = [dict(b, steps=[rid(x) for x in b.get("steps") or []])
                                  for b in st.get("branches") or [] if isinstance(b, dict)]
                steps.append(st)
            proc = dict(proc, steps=steps, main=[rid(x) for x in proc.get("main") or []],
                        rules=[dict(r_, applies_to=rid(r_["applies_to"]) if r_.get("applies_to") else "")
                               for r_ in proc.get("rules") or [] if isinstance(r_, dict)])
            title = re.sub(r"\s*[(（]?(?:continued|تابع|تتمة)[)）]?\s*$", "", str(proc.get("title") or "")).strip()
            last = out["procedures"][-1] if out["procedures"] else None
            same = next((q for q in out["procedures"] if title and _norm_title(q["title"]) == _norm_title(title)), None)
            if same is None and k == 0 and last is not None and not title:
                same = last                         # an untitled continuation at the start of a part
            if same is not None:
                _join(same, proc)
            else:
                proc["title"] = title
                out["procedures"].append(proc)
        for nm in r.get("not_modelled") or []:
            t = str((nm or {}).get("title") or "") if isinstance(nm, dict) else ""
            if t and t not in seen_nm:
                seen_nm.add(t)
                out["not_modelled"].append(nm)
        ai = r.get("_ai") or {}
        usage["input_tokens"] += int(ai.get("input_tokens") or 0)
        usage["output_tokens"] += int(ai.get("output_tokens") or 0)
        if ai.get("cost_usd") is None:
            usage["cost_usd"] = None
        elif usage["cost_usd"] is not None:
            usage["cost_usd"] = round(usage["cost_usd"] + float(ai.get("cost_usd") or 0), 4)
        usage["cached"] = usage["cached"] and bool(ai.get("cached"))
        if ai.get("request_id"):
            usage["request_ids"].append(ai["request_id"])
        for k in ("provider", "provider_label", "model", "prompt_version"):
            usage.setdefault(k, ai.get(k))
    usage["parts"] = len(results)
    out["_ai"] = usage
    return out


def read_document(text: str, lang: str | None = None, *, provider: str | None = None, model: str | None = None,
                  key: str | None = None, progress=None) -> tuple[dict, str]:
    """Let the chosen AI read the whole document (in parts if the provider takes only small requests).
    Returns (merged answer, language)."""
    from . import ai_reader
    from .ai_reader import TooLarge
    say = progress or (lambda m: None)
    _, paras, lang = document_text(text, lang)
    conf = ai_reader.resolve(provider, model, key)
    limit = max(1500, int(conf["max_chars"]))
    parts = split_parts(paras, limit)
    if not parts:
        raise ai_reader.AIError("The document has no text to read.", "Choose a file with a process description.")
    if len(parts) > 1:
        say(f"The document is sent to {conf['label']} in {len(parts)} parts (up to {limit:,} characters each).")
    results, queue, n = [], [(p, limit) for p in parts], 0
    prev_title = ""
    while queue:
        part, lim = queue.pop(0)
        n += 1
        note = ""
        if len(parts) > 1 or n > 1:
            note = ("This is one part of a longer document; earlier and later parts are read separately. "
                    "Model only the procedures (or the part of a procedure) in this part. ")
            if prev_title:
                note += (f"The previous part ended inside or after the procedure titled «{prev_title}». If this part "
                         f"continues that procedure, use exactly that title for it.")
        try:
            r = ai_reader.read_with_ai(part, conf=conf, progress=say, note=note,
                                       part=f"part {n} of {n + len(queue)}" if (len(parts) > 1 or queue) else "")
        except TooLarge:
            if lim <= 1500:
                raise
            lim = max(1500, min(lim, len(part)) // 2)
            smaller = split_parts([type("P", (), {"kind": "text", "text": x})() for x in part.split("\n")], lim)
            say(f"That part was too large for {conf['label']}; sending it in {len(smaller)} smaller parts.")
            queue = [(x, lim) for x in smaller] + queue
            n -= 1
            continue
        results.append(r)
        procs = [p for p in r.get("procedures") or [] if isinstance(p, dict) and p.get("title")]
        if procs:
            prev_title = str(procs[-1]["title"])
    return _merge(results), lang
