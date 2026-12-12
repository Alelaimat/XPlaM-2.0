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
"""User configuration: defaults plus whatever the user puts in their YAML file."""
from __future__ import annotations

import copy
import os

import yaml

from .errors import ConfigError, check_input_file

STAGES = ["initiation", "execution_core", "decision_point", "closure"]
STRATEGIES = ["goal", "condition", "future"]

DEFAULTS = {
    "model": None,                  # .bpmn / .pnml / .ptml ; if empty the model is discovered
    "discover_model_with": "inductive",   # inductive | alpha | heuristics | ilp (used when no model is given)
    "noise_threshold": 0.2,         # Inductive Miner: 0 keeps every path, higher hides rare behaviour
    "dependency_threshold": 0.5,    # Heuristics Miner
    "layout": "keep",               # keep = use the drawing in your BPMN file; auto = re-layout it
    "branch_labels": True,          # label exclusive-gateway branches with their condition and share
    "log": None,                    # .xes or .csv
    "state_log": None,              # optional state-transition log (.csv, long format)
    "columns": {"case": "case_id", "activity": "activity", "timestamp": "timestamp"},
    "state_columns": {"case": "case_id", "timestamp": "timestamp",
                      "attribute": "attribute", "value": "value"},
    "state_attributes": None,       # None = every non-core log column
    "ignore_columns": [],

    # Which explanation(s) each stage of the process gets. Defaults follow the
    # "Context Matters" study: goals at the start, conditions elsewhere, and the
    # future added where the process branches.
    "strategies": {
        "initiation": ["goal"],
        "execution_core": ["condition"],
        "decision_point": ["condition", "future"],
        "closure": ["condition"],
    },
    "combine": True,                # one flowing paragraph instead of separate lines
    "show_other_strategies": True,  # list the unselected explanations under "More"
    "evidence": True,               # add "(true in 97% of 540 runs)"
    "future_depth": 1,              # how many steps ahead future explanations look
    "tense": "present",             # present (how the process works) | past (what happened)
    "max_conditions": 3,            # cap on conditions mentioned per activity
    "min_support": 0.8,             # how consistently a pattern must hold to be mined
    "min_lift": 0.2,                # how much more often than elsewhere it must hold
    "infer": {"conditions": True, "goals": True, "provides": True},

    "stages": {},                   # activity -> stage, overrides automatic detection
    "activities": {},               # activity -> {goal, conditions, provides, strategies}
    "conditions": {},               # id -> {text, needs, check}
    "attribute_names": {},          # log column -> readable name, e.g. root_cause: root cause

    "templates": {},                # override any sentence pattern (see explain.TEMPLATES)
    "cases": [],                    # case ids to narrate step by step
    "output": {"dir": "output", "formats": ["html", "bpmn", "md", "json", "graphml"],
               "title": "Explainable process"},
}


def _merge(base: dict, extra: dict) -> dict:
    out = copy.deepcopy(base)
    for k, v in (extra or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict) and k not in ("activities", "conditions", "stages"):
            out[k] = _merge(out[k], v)
        else:
            out[k] = v
    return out


def load_config(path: str | None, overrides: dict | None = None) -> dict:
    user = {}
    base_dir = os.getcwd()
    if path:
        path = check_input_file(path, "configuration", (".yaml", ".yml"), max_mb=10)
        try:
            with open(path, encoding="utf-8-sig") as f:
                user = yaml.safe_load(f)
        except UnicodeDecodeError as e:
            raise ConfigError(f"The configuration is not saved as UTF-8 text:\n{path}",
                              "Save it as UTF-8 (Notepad: File > Save as > Encoding: UTF-8).", path) from e
        except yaml.YAMLError as e:
            mark = getattr(e, "problem_mark", None)
            at = f" at line {mark.line + 1}, column {mark.column + 1}" if mark else ""
            problem = getattr(e, "problem", None) or str(e)
            raise ConfigError(f"The configuration is not valid YAML{at}: {problem}\n{path}",
                              "Check the indentation (use spaces, not tabs) and that each 'key: value' has a "
                              "space after the colon. Text with ':' or '#' must be in quotes.", path) from e
        if user is None:
            user = {}
        if not isinstance(user, dict):
            raise ConfigError(f"The configuration must be a list of 'key: value' settings, but it is a "
                              f"{type(user).__name__}:\n{path}", "See examples/incident/config.yaml for the layout.", path)
        base_dir = os.path.dirname(os.path.abspath(path))
    for key, value in (user or {}).items():
        if key in ("activities", "conditions", "stages", "templates", "attribute_names", "columns",
                   "state_columns", "strategies", "infer", "output") and value is not None and not isinstance(value, dict):
            raise ConfigError(f"'{key}' must be a group of 'name: value' settings, not a {type(value).__name__}.",
                              f"Write it as:\n{key}:\n  name: value", path)
    cfg = _merge(DEFAULTS, {k: v for k, v in (user or {}).items() if v is not None})
    cfg = _merge(cfg, overrides or {})
    _validate(cfg, path)
    for key in ("model", "log", "state_log"):
        if cfg.get(key):
            if not isinstance(cfg[key], str):
                raise ConfigError(f"'{key}' must be a file path, not {cfg[key]!r}.", "", path)
            cfg[key] = os.path.expanduser(cfg[key])
            if not os.path.isabs(cfg[key]):
                cfg[key] = os.path.join(base_dir, cfg[key])
    if cfg["output"].get("title") in (None, "", "Explainable process"):
        stem = os.path.splitext(os.path.basename(cfg["log"]))[0].replace("_", " ")
        cfg["output"]["title"] = f"{stem} — explained"
    out_dir = str(cfg["output"].get("dir") or "output")
    cfg["output"]["dir"] = out_dir if os.path.isabs(out_dir) else os.path.join(base_dir, out_dir)
    return cfg


def _num(cfg, key, lo, hi, integer=False, path=None):
    v = cfg.get(key)
    try:
        v = int(v) if integer else float(v)
    except (TypeError, ValueError):
        raise ConfigError(f"'{key}' must be a {'whole number' if integer else 'number'}, not {cfg.get(key)!r}.",
                          f"Use a value between {lo} and {hi}.", path) from None
    if not lo <= v <= hi:
        raise ConfigError(f"'{key}' must be between {lo} and {hi}, not {v}.", "", path)
    cfg[key] = v


def _validate(cfg: dict, path=None):
    if not cfg.get("log"):
        raise ConfigError("No event log was given.", "Add a line 'log: your_log.csv' to the configuration, "
                          "or choose an event log as input.", path)
    if not isinstance(cfg.get("strategies"), dict):
        raise ConfigError("'strategies' must list the explanation types per stage.", "", path)
    for stage, strats in cfg["strategies"].items():
        if stage not in STAGES:
            raise ConfigError(f"Unknown stage '{stage}' under 'strategies'.", f"Use one of: {', '.join(STAGES)}.", path)
        if isinstance(strats, str):
            strats = cfg["strategies"][stage] = [x.strip() for x in strats.replace("+", ",").split(",") if x.strip()]
        if not isinstance(strats, list):
            raise ConfigError(f"The strategies for '{stage}' must be a list like [goal, condition].", "", path)
        bad = [x for x in strats if x not in STRATEGIES]
        if bad:
            raise ConfigError(f"Unknown explanation type {', '.join(map(str, bad))} for stage '{stage}'.",
                              f"Use: {', '.join(STRATEGIES)}.", path)
    for act, stage in (cfg.get("stages") or {}).items():
        if stage not in STAGES:
            raise ConfigError(f"Stage '{stage}' for '{act}' is not valid.", f"Use one of: {', '.join(STAGES)}.", path)
    for act, spec in (cfg.get("activities") or {}).items():
        if spec is None:
            cfg["activities"][act] = {}
            continue
        if not isinstance(spec, dict):
            raise ConfigError(f"The settings for activity '{act}' must be 'key: value' lines (goal, conditions…).", "", path)
        conds = spec.get("conditions")
        if conds is not None and not isinstance(conds, list):
            if isinstance(conds, str):
                spec["conditions"] = [c.strip() for c in conds.split(",") if c.strip()]
            else:
                raise ConfigError(f"'conditions' of '{act}' must be a list like [cond_a, cond_b].", "", path)
        strats = spec.get("strategies")
        if strats is not None:
            bad = [x for x in (strats if isinstance(strats, list) else [strats]) if x not in STRATEGIES]
            if bad:
                raise ConfigError(f"Unknown explanation type {bad} for activity '{act}'.", f"Use: {', '.join(STRATEGIES)}.", path)
    for cid, c in (cfg.get("conditions") or {}).items():
        if c is None:
            cfg["conditions"][cid] = {}
        elif isinstance(c, str):
            cfg["conditions"][cid] = {"text": c}
        elif not isinstance(c, dict):
            raise ConfigError(f"Condition '{cid}' must have 'text' and optionally 'check'.", "", path)
    if cfg.get("tense") not in ("present", "past"):
        raise ConfigError(f"'tense' must be 'present' or 'past', not {cfg.get('tense')!r}.", "", path)
    if cfg.get("layout", "keep") not in ("keep", "auto"):
        raise ConfigError(f"'layout' must be 'keep' or 'auto', not {cfg.get('layout')!r}.", "", path)
    miner = str(cfg.get("discover_model_with") or "inductive").lower()
    if miner not in ("inductive", "alpha", "heuristics", "ilp"):
        raise ConfigError(f"Unknown discovery algorithm {miner!r}.", "Use inductive, heuristics, alpha or ilp.", path)
    cfg["discover_model_with"] = miner
    _num(cfg, "min_support", 0.01, 1, path=path)
    _num(cfg, "min_lift", 0, 1, path=path)
    _num(cfg, "noise_threshold", 0, 1, path=path)
    _num(cfg, "dependency_threshold", 0, 1, path=path)
    _num(cfg, "future_depth", 1, 20, integer=True, path=path)
    _num(cfg, "max_conditions", 1, 20, integer=True, path=path)
    for key in ("columns", "state_columns"):
        cols = cfg.get(key)
        if not isinstance(cols, dict) or not all(isinstance(v, str) for v in cols.values()):
            raise ConfigError(f"'{key}' must map case/activity/timestamp to column names.", "", path)
    fmts = cfg["output"].get("formats") or []
    bad = [f for f in fmts if f not in ("html", "bpmn", "md", "json", "graphml")]
    if bad:
        raise ConfigError(f"Unknown output format(s): {', '.join(map(str, bad))}.", "Use html, bpmn, md, json, graphml.", path)
    if not isinstance(cfg.get("cases") or [], list):
        cfg["cases"] = [c.strip() for c in str(cfg["cases"]).split(",") if c.strip()]
