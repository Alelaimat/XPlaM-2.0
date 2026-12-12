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
"""XPlaM plugins (the 'Actions' view). Each plugin declares its inputs, parameters
and what it produces; `run` returns the files it wrote."""
from __future__ import annotations

import os
import re
import warnings
from dataclasses import dataclass, field
from datetime import datetime
from typing import Callable

warnings.filterwarnings("ignore")
os.environ["MPLBACKEND"] = "Agg"
os.environ["TQDM_DISABLE"] = "1"

DEFAULT = "Default"
STRATEGY_CHOICES = [DEFAULT, "goal", "condition", "future", "goal + condition", "condition + future",
                    "goal + future", "goal + condition + future"]
MINER_CHOICES = ["Inductive Miner", "Heuristics Miner", "Alpha Miner", "ILP Miner"]
MINER_KEYS = {"Inductive Miner": "inductive", "Heuristics Miner": "heuristics",
              "Alpha Miner": "alpha", "ILP Miner": "ilp"}


@dataclass
class Slot:
    key: str
    label: str
    kinds: tuple
    required: bool = True
    hint: str = ""


@dataclass
class Param:
    key: str
    label: str
    kind: str                 # choice | float | int | bool
    default: object
    choices: list = field(default_factory=list)
    minimum: float = 0
    maximum: float = 1
    step: float = 0.05
    help: str = ""


@dataclass
class Plugin:
    name: str
    summary: str
    info: str
    reference: str
    inputs: list[Slot]
    params: list[Param]
    outputs: str
    run: Callable
    expected: str = ""          # one short line shown in the Output panel before running


def _refs(*keys) -> str:
    from xplam_explain.about import REF
    return "; ".join(REF[k]["text"] for k in keys)


def _run_folder(base: str, name: str) -> str:
    from xplam_explain.errors import ensure_output_dir
    safe = re.sub(r"[^\w\- ]+", "", name).strip()[:80] or "run"
    path = os.path.join(base, f"{safe} {datetime.now():%Y-%m-%d %H%M%S}")
    n = 1
    while os.path.exists(path):              # two runs in the same second
        n += 1
        path = os.path.join(base, f"{safe} {datetime.now():%Y-%m-%d %H%M%S} ({n})")
    return ensure_output_dir(path)


# ─────────────────────────────────────────────── 1. explaining process execution
def run_explain(inputs: dict, params: dict, out_base: str, progress) -> list[tuple[str, str]]:
    from xplam_explain import run as xrun

    log = inputs["log"]
    base_name = os.path.splitext(os.path.basename(log))[0]
    out = _run_folder(out_base, f"{base_name} explained")
    ov: dict = {"log": log, "output": {"dir": out, "formats": ["html", "bpmn", "md", "json", "graphml"]}}
    if inputs.get("model"):
        ov["model"] = inputs["model"]
    elif not inputs.get("config"):
        ov["model"] = None
    if inputs.get("state_log"):
        ov["state_log"] = inputs["state_log"]
    if not inputs.get("model"):
        ov["discover_model_with"] = MINER_KEYS[params["miner"]]
        ov["noise_threshold"] = float(params["noise"])
    strategies = {}
    for stage in ("initiation", "execution_core", "decision_point", "closure"):
        v = params.get(stage, DEFAULT)
        if v != DEFAULT:
            strategies[stage] = [s.strip() for s in v.split("+")]
    if strategies:
        ov["strategies"] = strategies
    if params.get("tense", DEFAULT) != DEFAULT:
        ov["tense"] = params["tense"]
    ov["combine"] = bool(params.get("combine", True))
    ov["evidence"] = bool(params.get("evidence", True))
    ov["future_depth"] = int(params.get("future_depth", 1))
    ov["min_support"] = float(params.get("min_support", 0.8))
    if params.get("cases"):
        ov["cases"] = [c.strip() for c in str(params["cases"]).split(",") if c.strip()]

    progress("Reading the event log and the process model…")
    cfg_path = inputs.get("config")
    if cfg_path:
        # keep the configuration's own strategies unless the user changed them here
        import yaml
        with open(cfg_path, encoding="utf-8") as f:
            user_cfg = yaml.safe_load(f) or {}
        if "strategies" in user_cfg and strategies:
            ov["strategies"] = {**user_cfg["strategies"], **strategies}
        if "title" in (user_cfg.get("output") or {}):
            ov["output"]["title"] = user_cfg["output"]["title"]
    progress("Mining goals, conditions and what each task makes possible…")
    ex, cases, written = xrun(cfg_path, ov)
    progress(f"{ex.model_source}. Explained {len(ex.acts)} tasks.")
    for w in ex.warnings:
        progress("Note: " + w)
    names = {
        "explainable_process.html": f"{base_name} (Explainable process report)",
        "explainable_process.bpmn": f"{base_name} (Explainable BPMN)",
        "explainable_process.md": f"{base_name} (Explanations)",
        "explainable_process.json": f"{base_name} (Explanations data)",
        "explainable_execution_graph.graphml": f"{base_name} (Explainable execution graph)",
    }
    return [(p, names.get(os.path.basename(p), os.path.basename(p))) for p in written]


# ─────────────────────────────────────────────── 2. process discovery
def run_discover(inputs: dict, params: dict, out_base: str, progress) -> list[tuple[str, str]]:
    import pm4py
    from xplam_explain import bpmn_view as bv
    from xplam_explain.log import load_event_log

    log = inputs["log"]
    base_name = os.path.splitext(os.path.basename(log))[0]
    progress("Reading the event log…")
    events = load_event_log(log)
    for w in events.attrs.get("warnings", []):
        progress("Note: " + w)
    miner = MINER_KEYS[params["miner"]]
    progress(f"Discovering the process model with the {params['miner']}…")
    net, im, fm, bpmn, _, source = bv.obtain_model(
        {"model": None, "discover_model_with": miner, "noise_threshold": float(params["noise"])}, events)
    d = bv.diagram_from_pm4py(bpmn)
    out = _run_folder(out_base, f"{base_name} discovered")
    bpmn_path = os.path.join(out, f"{base_name} ({params['miner']}).bpmn")
    with open(bpmn_path, "w", encoding="utf-8") as f:
        f.write(bv.to_bpmn_xml(d, {}, f"{base_name} — discovered"))
    pnml_path = os.path.join(out, f"{base_name} ({params['miner']}).pnml")
    try:
        pm4py.write_pnml(net, im, fm, pnml_path)
    except Exception as e:  # noqa: BLE001
        progress(f"Note: the Petri net could not be written ({e.__class__.__name__}); the BPMN model is still available.")
        pnml_path = None
    try:
        fitness = pm4py.fitness_token_based_replay(events, net, im, fm)
        progress(f"{source}. Log fitness: {100 * fitness.get('log_fitness', 0):.1f}% "
                 f"({fitness.get('perc_fit_traces', 0):.0f}% of cases fit perfectly).")
    except Exception:  # noqa: BLE001
        progress(source + ".")
    tasks = sum(1 for n in d.nodes.values() if n.kind == "task")
    progress(f"The model has {tasks} tasks and {sum(1 for n in d.nodes.values() if n.kind in ('xor', 'and', 'or'))} gateways.")
    out_files = [(bpmn_path, f"{base_name} (BPMN, {params['miner']})")]
    if pnml_path:
        out_files.append((pnml_path, f"{base_name} (Petri net, {params['miner']})"))
    return out_files


# ─────────────────────────────────────────────── 3. configuration template
def _yaml_str(s: str) -> str:
    return '"' + str(s).replace("\\", "\\\\").replace('"', '\\"') + '"'


def run_template(inputs: dict, params: dict, out_base: str, progress) -> list[tuple[str, str]]:
    from xplam_explain import build

    log = inputs["log"]
    base_name = os.path.splitext(os.path.basename(log))[0]
    ov = {"log": log, "model": inputs.get("model") or None,
          "discover_model_with": MINER_KEYS[params["miner"]], "noise_threshold": float(params["noise"]),
          "min_support": float(params.get("min_support", 0.8))}
    if inputs.get("state_log"):
        ov["state_log"] = inputs["state_log"]
    progress("Mining goals and conditions from the log…")
    ex = build(None, ov)
    conds, L = {}, []
    L += [f"# XPlaM configuration for {base_name}",
          "# Generated from the event log. Edit the wording so it reads naturally for your users:",
          "#   goal:      why the task exists            -> 'X is done to <goal>.'",
          "#   text:      the condition after 'because'  -> 'X is done because <text>.'",
          "#   needs:     the condition after 'needs'    -> 'X is done because Y needs <needs>.'",
          "#   check:     a test over the log columns, evaluated just before the task", ""]
    L.append(f"log: {_yaml_str(log)}")
    if inputs.get("model"):
        L.append(f"model: {_yaml_str(inputs['model'])}")
    else:
        L.append(f"discover_model_with: {MINER_KEYS[params['miner']]}")
        L.append(f"noise_threshold: {float(params['noise']):g}")
    if inputs.get("state_log"):
        L.append(f"state_log: {_yaml_str(inputs['state_log'])}")
    L += ["", "strategies:"] + [f"  {k}: [{', '.join(v)}]" for k, v in ex.cfg["strategies"].items()]
    L += ["combine: true", "evidence: true", "tense: present", "", "stages:   # detected from the model; change if needed"]
    L += [f"  {_yaml_str(a)}: {i.stage}" for a, i in ex.acts.items()]
    L += ["", "activities:"]
    for a, i in ex.acts.items():
        L.append(f"  {_yaml_str(a)}:")
        goal = i.goals[0] if i.goals else ("make sure " + i.effects[0] if i.effects else "TODO: why is this done?")
        L.append(f"    goal: {_yaml_str(goal)}")
        ids = []
        for c in i.conditions:
            cid = re.sub(r"[^\w]+", "_", f"{c.attr}_{c.value}".lower()).strip("_") if c.attr else c.id
            v = c.value
            import numpy as np
            if isinstance(v, (bool, np.bool_)):
                check = f"{c.attr} == {bool(v)}"
            elif isinstance(v, (int, float)):
                check = f"{c.attr} == {v}"
            else:
                check = f"{c.attr} == {v!r}"
            conds.setdefault(cid, (c.text, check))
            ids.append(cid)
        if ids:
            L.append(f"    conditions: [{', '.join(ids)}]")
    L += ["", "conditions:"]
    for cid, (text, check) in conds.items():
        L += [f"  {cid}:", f"    text: {_yaml_str(text)}", f"    needs: {_yaml_str(text)}   # TODO: e.g. 'an identified root cause'",
              f"    check: {_yaml_str(check)}"]
    L += ["", "output:", f"  title: {_yaml_str(base_name + ' — explained')}"]
    out = _run_folder(out_base, f"{base_name} configuration")
    path = os.path.join(out, f"{base_name} configuration.yaml")
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(L) + "\n")
    progress(f"Wrote a configuration with {len(ex.acts)} tasks and {len(conds)} conditions. "
             "Open it in the View, edit the wording, then use it with 'Explaining Process Execution'.")
    return [(path, f"{base_name} (Configuration template)")]


# ─────────────────────────────────────────────── 4. text to explainable BPMN
LANG_CHOICES = ["Automatic", "English", "العربية (Arabic)"]


def run_text(inputs: dict, params: dict, out_base: str, progress) -> list[tuple[str, str]]:
    from xplam_explain.text2bpmn import explain_document, read_text_file, write_document_outputs

    path = inputs["text"]
    base_name = os.path.splitext(os.path.basename(path))[0]
    progress("Reading the text…")
    text = read_text_file(path)
    lang = {"English": "en", "العربية (Arabic)": "ar"}.get(params.get("language"), None)
    strategies = {}
    for stage in ("initiation", "execution_core", "decision_point", "closure"):
        v = params.get(stage, DEFAULT)
        if v != DEFAULT:
            strategies[stage] = [s.strip() for s in v.split("+")]
    cfg = {"combine": bool(params.get("combine", True)), "simplify": bool(params.get("simplify", True))}
    if strategies:
        base = {"initiation": ["goal"], "execution_core": ["condition"],
                "decision_point": ["condition", "future"], "closure": ["condition", "goal"]}
        cfg["strategies"] = {**base, **strategies}
    split = "one" if params.get("split") == SPLIT_CHOICES[1] else "auto"
    reader = READER_KEYS.get(params.get("reader"), "auto")
    ai_provider = PROVIDER_KEYS.get(params.get("ai_provider")) or None
    ai_model = str(params.get("ai_model") or "").strip() or None
    if reader == "rules":
        progress("Separating headings, rules, tables and definitions from the process steps…")
    doc = explain_document(text, cfg, lang, split, reader=reader, ai_model=ai_model, progress=progress,
                           ai_provider=ai_provider)
    for n in doc.notes:
        progress(n)
    if doc.single:
        m = doc.models[0]
        gws = sum(1 for n in m.diagram.nodes.values() if n.kind in ("xor", "and") and n.direction == "Diverging")
        progress(f"{m.model_source}: {len(m.acts)} tasks, {gws} gateways, {len(m.rule_rows)} rules, "
                 f"{sum(1 for i in m.acts.values() if i.goals)} goals.")
    else:
        progress(f"The document describes {len(doc.models)} procedures; one explainable model was made for each:")
        for m in doc.models:
            progress(f"  • {m.title}: {len(m.acts)} tasks, {len(m.rule_rows)} rules")
        if doc.skipped:
            progress(f"{len(doc.skipped)} section(s) hold only definitions or rules and were not modelled.")
    for m in doc.models:
        for w in m.warnings:
            progress("Note: " + w)
    out = _run_folder(out_base, f"{base_name} from text")
    return [(p, f"{base_name} – {label}") for p, label in write_document_outputs(doc, out)]


SPLIT_CHOICES = ["Automatic (one model per procedure)", "One model for the whole text"]
READER_CHOICES = ["Automatic (AI if one is set up)", "AI (provider chosen in Settings)", "Rule-based (offline)"]
READER_KEYS = dict(zip(READER_CHOICES, ("auto", "ai", "rules")))
PROVIDER_CHOICES = ["From Settings"]   # filled from the provider list below
try:
    from xplam_explain.ai_reader import PROVIDERS as _PROV
    PROVIDER_CHOICES += [v["label"] for v in _PROV.values()]
    PROVIDER_KEYS = {v["label"]: k for k, v in _PROV.items()}
except Exception:  # noqa: BLE001
    PROVIDER_KEYS = {}


MINER_PARAMS = [
    Param("miner", "Discovery algorithm (if no model)", "choice", "Inductive Miner", MINER_CHOICES,
          help="Used only when no process model is given: the model is discovered from the log."),
    Param("noise", "Noise threshold", "float", 0.2, minimum=0, maximum=1, step=0.05,
          help="Inductive Miner: 0 keeps every path; higher values hide rare behaviour."),
]

PLUGINS = [
    Plugin(
        name="Explaining Process Execution",
        summary="Explain every task of a process in plain language.",
        info=("Explaining Process Execution takes (1) an event log, and optionally (2) a process model, "
              "(3) a configuration and (4) a state-transition log, and generates an explainable process: a BPMN "
              "model whose tasks are explained by their goal (why), their enabling conditions (when) and what they "
              "make possible next (future), checked against the log. If no model is given, it is discovered with "
              "process mining."),
        reference=_refs("alelaimat2025explainable", "alelaimat2023mining") +
                  "; Context Matters: Evaluating Explainability in Business Process Execution.",
        inputs=[Slot("log", "Event log", ("Event log",)),
                Slot("model", "Process model", ("Process model",), False, "optional — discovered if empty"),
                Slot("config", "Configuration", ("Configuration",), False, "optional"),
                Slot("state_log", "State log", ("State log", "Event log"), False, "optional")],
        params=MINER_PARAMS + [
            Param("initiation", "Initiation tasks explain", "choice", DEFAULT, STRATEGY_CHOICES),
            Param("execution_core", "Execution-core tasks explain", "choice", DEFAULT, STRATEGY_CHOICES),
            Param("decision_point", "Decision-point tasks explain", "choice", DEFAULT, STRATEGY_CHOICES),
            Param("closure", "Closure tasks explain", "choice", DEFAULT, STRATEGY_CHOICES),
            Param("tense", "Tense", "choice", DEFAULT, [DEFAULT, "present", "past"]),
            Param("combine", "Combine explanations into one paragraph", "bool", True),
            Param("evidence", "Show evidence from the log (e.g. 97% of 612 runs)", "bool", True),
            Param("future_depth", "Look ahead (steps)", "int", 1, minimum=1, maximum=5, step=1),
            Param("min_support", "Mining support threshold", "float", 0.8, minimum=0.5, maximum=1, step=0.05,
                  help="How consistently a condition must hold before a task to be mined."),
            Param("cases", "Cases to narrate (comma-separated ids)", "text", ""),
        ],
        outputs="Explainable process report (.html), explainable BPMN (.bpmn), explanations (.md, .json), execution graph (.graphml)",
        run=run_explain,
        expected="An explainable BPMN model with a short explanation for every task.",
    ),
    Plugin(
        name="Process Discovery",
        summary="Discover a BPMN process model from an event log.",
        info=("Process Discovery takes an event log and discovers a process model with a process-mining algorithm "
              "(Inductive, Heuristics, Alpha or ILP Miner). It writes the model as BPMN with an automatic layout, and "
              "as a Petri net, and reports how well the model fits the log."),
        reference=_refs("alelaimat2023xplam") + "; W. van der Aalst, Process Mining: Data Science in Action, Springer, 2016.",
        inputs=[Slot("log", "Event log", ("Event log",))],
        params=MINER_PARAMS,
        outputs="BPMN model (.bpmn), Petri net (.pnml)",
        run=run_discover,
        expected="A process model (BPMN) discovered from the event log.",
    ),
    Plugin(
        name="Configuration Template",
        summary="Mine a ready-to-edit configuration from the log.",
        info=("Configuration Template mines, for every task, the conditions that hold before it and the effects it "
              "has, and writes them as a configuration file. Edit the wording (goals, conditions, 'needs' phrases) and "
              "use it as input (3) of Explaining Process Execution to get explanations in your own words."),
        reference=_refs("alelaimat2023mining"),
        inputs=[Slot("log", "Event log", ("Event log",)),
                Slot("model", "Process model", ("Process model",), False, "optional — discovered if empty"),
                Slot("state_log", "State log", ("State log", "Event log"), False, "optional")],
        params=MINER_PARAMS + [Param("min_support", "Mining support threshold", "float", 0.8,
                                     minimum=0.5, maximum=1, step=0.05)],
        outputs="Configuration (.yaml)",
        run=run_template,
        expected="An editable configuration file (.yaml) for the explanations.",
    ),
    Plugin(
        name="Text to Explainable BPMN",
        summary="Turn a process description (English or Arabic) into an explainable BPMN model.",
        info=("Text to Explainable BPMN reads a process description written in English or Arabic (.txt, .md, .docx or .pdf). "
              "With the AI reader, an AI reads the document (a free service such as Google Gemini, Groq or "
              "OpenRouter, a paid service, or a local model via Ollama or LM Studio; set it up in Settings ⚙) and XPlaM checks every "
              "step against the text before building the model; the rule-based reader works offline. The reader "
              "and extracts its tasks, actors, decisions (if / otherwise — إذا / وإلا), parallel steps (at the same time — "
              "في نفس الوقت), goals (in order to — من أجل) and conditions (once / after — بمجرد / بعد). It builds a BPMN "
              "model whose tasks are explained by their goal, their conditions and what they make possible next, in the "
              "language of the text, and shows how every sentence was read. Headings, numbering, tables and definitions are "
              "skipped; rule sentences (may / is required — يجوز / يشترط) are kept as rules of the step they concern; long "
              "documents are split into one model per procedure (procedure manuals with a header table per procedure are "
              "recognised, and their legislation and related-forms lists are skipped)."),
        reference=_refs("alelaimat2025explainable") + "; Bellan et al., PET: An Annotated Dataset for Process "
                  "Extraction from Natural Language Text, BPM Workshops 2022.",
        inputs=[Slot("text", "Process description", ("Text",), True, "a .txt, .md, .docx or .pdf file")],
        params=[Param("reader", "Reader", "choice", READER_CHOICES[0], READER_CHOICES,
                      help="AI: the provider chosen in Settings ⚙ reads the document (a free service such as Google "
                           "Gemini or Groq, a paid service, or a model on this PC); XPlaM checks every step against the text "
                           "and builds the model. Rule-based: works offline, best for short, clearly written texts. "
                           "Automatic uses the AI when one is set up and falls back to the rule-based reader if the "
                           "AI cannot be reached."),
                Param("ai_provider", "AI provider", "choice", PROVIDER_CHOICES[0], PROVIDER_CHOICES,
                      help="Which AI reads the text. Keys and models are set in Settings ⚙."),
                Param("ai_model", "AI model (empty: from Settings)", "text", "",
                      help="A model name of the chosen provider, e.g. gemini-3.8-flash or openai/gpt-oss-120b."),
                Param("language", "Language of the text", "choice", "Automatic", LANG_CHOICES),
                Param("initiation", "Initiation tasks explain", "choice", DEFAULT, STRATEGY_CHOICES),
                Param("execution_core", "Execution-core tasks explain", "choice", DEFAULT, STRATEGY_CHOICES),
                Param("decision_point", "Decision-point tasks explain", "choice", DEFAULT, STRATEGY_CHOICES),
                Param("closure", "Closure tasks explain", "choice", DEFAULT, STRATEGY_CHOICES),
                Param("split", "Long documents", "choice", SPLIT_CHOICES[0], SPLIT_CHOICES,
                      help="Regulations and manuals often describe several procedures under headings; "
                           "each one gets its own model."),
                Param("simplify", "Simplify the model", "bool", True,
                      help="Short task names, no repeated steps, no decisions without a step, rules kept as notes."),
                Param("combine", "Combine explanations into one paragraph", "bool", True)],
        outputs="Explainable process report (.html) and BPMN (.bpmn) per procedure, an index of procedures, "
                "explanations (.md) and extraction data (.json)",
        run=run_text,
        expected="An explainable BPMN model of each procedure in the text.",
    ),
]


# ─────────────────────────────────────────────── running a plugin in its own process
def child_main(index: int, inputs: dict, params: dict, out_dir: str, queue):
    """Entry point of the worker process: runs plugin `index` and reports through `queue`.
    Keeping pm4py out of the GUI process makes the app stable and lets the user stop a run."""
    import sys
    import traceback
    if sys.stdout is None or sys.stderr is None:      # windowed app (pythonw / .exe): no console
        devnull = open(os.devnull, "w")
        sys.stdout = sys.stdout or devnull
        sys.stderr = sys.stderr or devnull
    from xplam_explain.errors import XPlaMError, friendly
    try:
        files = PLUGINS[index].run(inputs, params, out_dir, lambda m: queue.put(("progress", str(m))))
        missing = [p for p, _ in files if not os.path.exists(p)]
        files = [(p, n) for p, n in files if os.path.exists(p)]
        if missing:
            queue.put(("progress", f"Note: {len(missing)} expected output file(s) were not created."))
        queue.put(("done", files))
    except BaseException as e:  # noqa: BLE001 - includes MemoryError and SystemExit from libraries
        title, msg, hint = friendly(e)
        details = "" if isinstance(e, XPlaMError) else traceback.format_exc()
        try:
            queue.put(("failed", (title, msg, hint, details)))
        except Exception:  # noqa: BLE001
            pass
