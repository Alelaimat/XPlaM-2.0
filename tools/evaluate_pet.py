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
"""Evaluate the text extractor against the PET dataset (Bellan et al., 2022).

PET is MIT-licensed and published at https://huggingface.co/datasets/patriziobellan/PET .
Download the token-classification file (e.g. `PETv1.1-entities.json` / `test.json`) and run:

    python tools/evaluate_pet.py path/to/pet.json

The script accepts JSON (a list of records) or JSON Lines. Each record needs `tokens` and
`ner_tags` (or `ner-tags`), and optionally `document name` and `sentence-IDs`. Records are
grouped into documents, each document's text is rebuilt, the extractor is run on it, and the
result is compared with the gold annotation:

  * Activities - each gold B-Activity verb is matched with an extracted task whose first word
    has the same lemma (one-to-one, per document). Precision, recall and F1.
  * Gateways   - PET tags every gateway cue word ("If", "Otherwise", "Meanwhile"...), so the number of
                 gold XOR / AND markers is compared with the number of extracted XOR / AND branches
                 that came from a cue in the text (mean absolute error per document).
  * Conditions - share of gold Condition Specifications that the extractor read as a decision.

Tags may be integer ids (in the PET tag order) or strings like "B-Activity".
"""
from __future__ import annotations

import json
import os
import sys
from collections import Counter, defaultdict

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from xplam_explain.text2bpmn import And, Xor, en_lemma, explain_text  # noqa: E402


def branch_counts(blocks):
    x = a = 0
    for b in blocks:
        if isinstance(b, Xor):
            x += sum(1 for br in b.branches if br[2])
            for br in b.branches:
                bx, ba = branch_counts(br[2])
                x, a = x + bx, a + ba
        elif isinstance(b, And):
            a += len(b.branches) - 1
            for br in b.branches:
                bx, ba = branch_counts(br)
                x, a = x + bx, a + ba
    return x, a

PET_TAGS = ["O", "B-Actor", "I-Actor", "B-Activity", "I-Activity", "B-Activity Data", "I-Activity Data",
            "B-Further Specification", "I-Further Specification", "B-XOR Gateway", "I-XOR Gateway",
            "B-Condition Specification", "I-Condition Specification", "B-AND Gateway", "I-AND Gateway"]


def load(path):
    with open(path, encoding="utf-8") as f:
        raw = f.read().strip()
    if raw.startswith("["):
        recs = json.loads(raw)
    elif raw.startswith("{") and "\n{" not in raw[:2000] and '"data"' in raw[:200]:
        recs = json.loads(raw)["data"]
    else:
        recs = [json.loads(line) for line in raw.splitlines() if line.strip()]
    docs = defaultdict(list)
    for i, r in enumerate(recs):
        tags = r.get("ner_tags", r.get("ner-tags", []))
        tags = [PET_TAGS[t] if isinstance(t, int) else t for t in tags]
        docs[r.get("document name", f"doc{i}")].append((r["tokens"], tags))
    return docs


def gold_counts(sents):
    acts, xor, and_, cond = [], 0, 0, 0
    for toks, tags in sents:
        for tok, tag in zip(toks, tags):
            if tag == "B-Activity":
                acts.append(en_lemma(tok) or tok.lower())
            elif tag == "B-XOR Gateway":
                xor += 1
            elif tag == "B-AND Gateway":
                and_ += 1
            elif tag == "B-Condition Specification":
                cond += 1
    return acts, xor, and_, cond


def detok(tokens):
    text = " ".join(tokens)
    for p in (" .", " ,", " ;", " :", " ?", " !", " 's", " )"):
        text = text.replace(p, p.strip())
    return text.replace("( ", "(")


def main(path):
    docs = load(path)
    tp = fp = fn = 0
    xor_err = and_err = 0
    rows = []
    for name, sents in docs.items():
        gold_acts, gx, ga, gc = gold_counts(sents)
        text = "\n".join(detok(t) for t, _ in sents)
        m = explain_text(text, lang="en")
        pred = [(en_lemma(i.name.split()[0]) or i.name.split()[0].lower()) for i in m.acts.values()]
        g, p = Counter(gold_acts), Counter(pred)
        match = sum((g & p).values())
        tp, fp, fn = tp + match, fp + sum(p.values()) - match, fn + sum(g.values()) - match
        px, pa = branch_counts(m.extractor.main)
        xor_err += abs(px - gx)
        and_err += abs(pa - ga)
        rows.append((name, len(gold_acts), len(pred), match, gx, px, ga, pa))
    prec = tp / (tp + fp) if tp + fp else 0
    rec = tp / (tp + fn) if tp + fn else 0
    f1 = 2 * prec * rec / (prec + rec) if prec + rec else 0
    print(f"{'document':<28}{'gold act':>9}{'pred':>6}{'match':>7}{'xor g/p':>9}{'and g/p':>9}")
    for r in rows:
        print(f"{r[0][:27]:<28}{r[1]:>9}{r[2]:>6}{r[3]:>7}{r[4]:>5}/{r[5]:<3}{r[6]:>5}/{r[7]:<3}")
    n = len(docs) or 1
    print(f"\nActivities: precision {prec:.2f}, recall {rec:.2f}, F1 {f1:.2f}  ({len(docs)} documents)")
    print(f"Gateways:   mean absolute error per document — XOR {xor_err / n:.2f}, AND {and_err / n:.2f}")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main(sys.argv[1])
