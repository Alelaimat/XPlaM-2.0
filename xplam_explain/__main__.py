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
"""Command line:  python -m xplam_explain config.yaml [--case ID] [--tense past] ..."""
from __future__ import annotations

import argparse
import os
import sys

from . import run


def main(argv=None):
    p = argparse.ArgumentParser(prog="xplam_explain",
                                description="Turn a process model + event log into a human-readable explainable process.")
    p.add_argument("config", nargs="?", help="YAML configuration file (optional if you give --log)")
    p.add_argument("--log", help="Event log (.xes or .csv); with only a log, the model is discovered")
    p.add_argument("--text", help="A process description (.txt, .md, .docx or .pdf, English or Arabic): "
                                  "extract an explainable BPMN model from it")
    p.add_argument("--lang", choices=["auto", "en", "ar"], default="auto", help="Language of --text (default: auto)")
    p.add_argument("--split", choices=["auto", "one"], default="auto",
                   help="--text: one model per procedure (auto) or one model for the whole text")
    p.add_argument("--no-simplify", action="store_true", help="--text: keep the model exactly as extracted")
    p.add_argument("--reader", choices=["auto", "ai", "rules"], default="auto",
                   help="--text: who reads the text: ai (see --ai-provider), rules (offline), or auto "
                        "(AI if one is set up, else rules; default)")
    p.add_argument("--ai-provider", choices=["anthropic", "gemini", "groq", "openrouter", "mistral", "ollama",
                                             "lmstudio", "openai", "custom"],
                   help="--text with the AI reader: which AI reads the text (default: as saved in the app's Settings, "
                        "else anthropic). Keys: ANTHROPIC_API_KEY, GEMINI_API_KEY, GROQ_API_KEY, OPENROUTER_API_KEY, "
                        "MISTRAL_API_KEY, OPENAI_API_KEY, or a key saved in Settings")
    p.add_argument("--ai-model", help="--text with the AI reader: model name, e.g. claude-sonnet-5-5, gemini-3.8-flash, "
                                      "openai/gpt-oss-120b, openrouter/free")
    p.add_argument("--model", help="Process model (.bpmn, .pnml or .ptml)")
    p.add_argument("--miner", choices=["inductive", "alpha", "heuristics", "ilp"],
                   help="Process-mining algorithm used when no model is given (default: inductive)")
    p.add_argument("--noise", type=float, help="Inductive Miner noise threshold, 0-1 (default 0.2)")
    p.add_argument("--case", action="append", default=[], help="Also narrate this case id step by step (repeatable)")
    p.add_argument("--tense", choices=["present", "past"], help="Override the tense of the explanations")
    p.add_argument("--out", help="Output folder (overrides output.dir)")
    p.add_argument("--quiet", action="store_true", help="Do not print explanations to the console")
    p.add_argument("--debug", action="store_true", help="Show the full technical details when something fails")
    a = p.parse_args(argv)
    _safe_console()
    try:
        _main(p, a)
    except KeyboardInterrupt:
        print("\nStopped.", file=sys.stderr)
        sys.exit(130)
    except Exception as e:  # noqa: BLE001 - always end with a readable message
        from .errors import XPlaMError, friendly
        title, msg, hint = friendly(e)
        print(f"\nError — {title}\n{msg}", file=sys.stderr)
        if hint:
            print(f"Hint: {hint}", file=sys.stderr)
        if a.debug:
            import traceback
            traceback.print_exc()
        elif not isinstance(e, XPlaMError):
            print("Run again with --debug to see the technical details.", file=sys.stderr)
        sys.exit(2 if isinstance(e, XPlaMError) else 1)


def _safe_console():
    """Windows consoles may not be able to print Arabic: never fail because of that."""
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(errors="replace")
        except (AttributeError, ValueError):
            pass


def _main(p, a):
    if a.out is not None and not a.out.strip():
        p.error("--out needs a folder name")
    if a.noise is not None and not 0 <= a.noise <= 1:
        p.error("--noise must be between 0 and 1")
    if a.text:
        from .text2bpmn import explain_document, read_text_file, write_document_outputs
        doc = explain_document(read_text_file(a.text), {"simplify": not a.no_simplify},
                               None if a.lang == "auto" else a.lang, a.split, reader=a.reader, ai_model=a.ai_model,
                               ai_provider=a.ai_provider,
                               progress=None if a.quiet else (lambda m: print(m, file=sys.stderr)))
        for n in doc.notes:
            print(n)
        out = os.path.abspath(a.out or "output")
        written = write_document_outputs(doc, out)
        for m in doc.models:
            print(f"\n══ {m.title} — {m.model_source}")
            for w in m.warnings:
                print(f"Note: {w}", file=sys.stderr)
            if not a.quiet:
                for info in m.acts.values():
                    print(f"■ {info.name}  [{info.stage.replace('_', ' ')}]\n  {info.text}")
        for t, k, r in doc.skipped:
            print(f"Not modelled (no procedure): {t}" + (f" — {r}" if k is None and r else ""))
        print("\nWritten:\n  " + "\n  ".join(p for p, _ in written))
        return
    if not a.config and not a.log:
        p.error("give a config file, or at least --log or --text")
    overrides = {}
    if a.log:
        overrides["log"] = os.path.abspath(a.log)
    if a.model:
        overrides["model"] = os.path.abspath(a.model)
    if a.miner:
        overrides["discover_model_with"] = a.miner
        if not a.model and a.config:
            overrides["model"] = None
    if a.noise is not None:
        overrides["noise_threshold"] = a.noise
    if a.tense:
        overrides["tense"] = a.tense
    if a.out:
        overrides["output"] = {"dir": os.path.abspath(a.out)}
    ex, cases, written = run(a.config, overrides, extra_cases=a.case)
    print(f"Model: {ex.model_source}")
    if not a.quiet:
        for info in ex.acts.values():
            print(f"\n■ {info.name}  [{info.stage.replace('_', ' ')}]")
            print("  " + info.text)
        for cid, steps in cases.items():
            print(f"\n── Case {cid} ──")
            for n, s in enumerate(steps, 1):
                print(f" {n}. " + " ".join(s["sentences"]))
                for w in s["warnings"]:
                    print(f"    ⚠ {w}")
        for w in ex.warnings:
            print(f"Note: {w}", file=sys.stderr)
    print("\nWritten:\n  " + "\n  ".join(written))


if __name__ == "__main__":
    main()
