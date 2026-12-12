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
"""Build the Explainable Execution Graph and turn it into plain-language explanations.

Terminology follows "Context Matters: Evaluating Explainability in Business
Process Execution":
  * goal-based      -> activity --serves--> goal         (why was it done?)
  * condition-based -> condition --enables--> activity   (what had to hold?)
  * future-enabled  -> activity --provides--> condition --enables--> next activity
                       (what does it make possible next?)
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

import networkx as nx
import pandas as pd

from .config import STAGES
from .log import ACT, CASE, TS
from .model import ActivityGraph

STAGE_LABELS = {
    "initiation": "Initiation",
    "execution_core": "Execution core",
    "decision_point": "Decision point",
    "closure": "Closure",
}

# Sentence patterns. {activity}, {goal}, {conditions}, {next}, {needs} ... are filled in.
TEMPLATES = {
    "present": {
        "goal": "{activity} is done to {goal}.",
        "goal_effects": "{activity} is done so that {effects}.",
        "condition": "{activity} is done because {conditions}.",
        "condition_combined": "It can start because {conditions}.",
        "condition_none": "{activity} has no special preconditions; it starts the process.",
        "future": "{activity} is done because {reasons}.",
        "future_combined": "It matters for what comes next: {reasons}.",
        "needs_clause": "{next} needs {needs}",
        "once_clause": "{next} can only start once {needs}",
        "future_plain": "After {activity}, the process moves on to {next}.",
        "future_combined_plain": "Next, the process moves on to {next}.",
        "future_end": "{activity} is the last step; the process ends here.",
        "future_later": "Later, this leads to {later}.",
        "branch_share": "{next} ({pct}% of cases)",
        "evidence": " (this held in {pct}% of the {total} times it ran)",
    },
    "past": {
        "goal": "{activity} was done to {goal}.",
        "goal_effects": "{activity} was done so that {effects}.",
        "condition": "{activity} was done because {conditions}.",
        "condition_combined": "It could start because {conditions}.",
        "condition_none": "{activity} had no special preconditions; it started the process.",
        "future": "{activity} was done because {reasons}.",
        "future_combined": "It mattered for what came next: {reasons}.",
        "needs_clause": "{next} needed {needs}",
        "once_clause": "{next} could only start once {needs}",
        "future_plain": "After {activity}, the case moved on to {next}.",
        "future_combined_plain": "Next, the case moved on to {next}.",
        "future_end": "{activity} was the last step; the case ended here.",
        "future_later": "Later, this led to {later}.",
        "branch_share": "{next} ({pct}% of cases)",
        "evidence": " (this held in {pct}% of the {total} times it ran)",
    },
}


def join_words(items: list[str], word: str = "and") -> str:
    items = [i for i in items if i]
    if not items:
        return ""
    if len(items) == 1:
        return items[0]
    return ", ".join(items[:-1]) + f" {word} " + items[-1]


ABSENT = {"false", "none", "unknown", "no", "0", "", "nan", "n/a"}


def _is_bool(v) -> bool:
    import numpy as np
    return isinstance(v, (bool, np.bool_))


def _fmt_value(v) -> str:
    if _is_bool(v):
        return "true" if bool(v) else "false"
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v)


def _absent(v) -> bool:
    return (_is_bool(v) and not bool(v)) or str(v).strip().lower() in ABSENT


_PAST = [(r"\bhas been\b", "had been"), (r"\bhave been\b", "had been"), (r"\bis\b", "was"),
         (r"\bare\b", "were"), (r"\bexists\b", "existed"), (r"\bexist\b", "existed"),
         (r"\bhas\b", "had"), (r"\bhave\b", "had"), (r"\bcan\b", "could"), (r"\bneeds\b", "needed")]


def to_past(text: str) -> str:
    """Light-touch tense shift for user-written phrases ('has been logged' -> 'had been logged')."""
    for pat, rep in _PAST:
        text = re.sub(pat, rep, text)
    return text


def state_phrase(name: str, v, verb: str = "is") -> str:
    """'ticket status' + 'logged' -> 'the ticket status is logged'; booleans -> 'escalated is true'."""
    if _is_bool(v):
        return f"{name} {verb} {_fmt_value(v)}"
    if name.endswith("s") and not name.endswith("ss") and not name.endswith("us"):
        verb = {"is": "are", "becomes": "become"}.get(verb, verb)
    return f"the {name} {verb} {_fmt_value(v)}"


@dataclass
class Condition:
    id: str
    text: str                      # "the root cause has been identified"
    needs: str | None = None       # "an identified root cause" (used in "T2 needs ...")
    check: str | None = None       # pandas expression over the state, e.g. root_cause == 'identified'
    attr: str | None = None        # for mined conditions: attribute == value
    value: object = None
    source: str = "config"         # config | mined
    not_text: str | None = None    # "the root cause has not been identified" (used in warnings)

    def mask(self, state: pd.DataFrame) -> pd.Series:
        if self.check:
            try:
                res = state.eval(self.check, engine="python")
                return pd.Series(res, index=state.index).fillna(False).astype(bool)
            except Exception as exc:  # noqa: BLE001
                raise ValueError(f"Condition '{self.id}' check '{self.check}' failed: {exc}") from exc
        if self.attr is not None and self.attr in state.columns:
            return (state[self.attr] == self.value).fillna(False)
        return pd.Series(False, index=state.index)


@dataclass
class ActivityInfo:
    name: str
    stage: str
    strategies: list[str]
    goals: list[str] = field(default_factory=list)
    effects: list[str] = field(default_factory=list)
    conditions: list[Condition] = field(default_factory=list)
    condition_support: dict = field(default_factory=dict)   # cond id -> rate before activity
    joint_support: float | None = None
    runs: int = 0
    provides: dict = field(default_factory=dict)            # successor -> [Condition]
    explanations: dict = field(default_factory=dict)        # strategy -> sentence
    text: str = ""                                          # the selected explanation


class Explainer:
    def __init__(self, cfg: dict, graph: ActivityGraph, events: pd.DataFrame,
                 before: pd.DataFrame, after: pd.DataFrame, state_attrs: list[str]):
        self.cfg, self.graph, self.events = cfg, graph, events
        self.before, self.after, self.state_attrs = before, after, state_attrs
        self.t = {**TEMPLATES[cfg["tense"]], **cfg.get("templates", {})}
        self.names = cfg.get("attribute_names", {})
        self.conditions = {cid: Condition(cid, c.get("text", cid.replace("_", " ")), c.get("needs"),
                                          c.get("check"), not_text=c.get("not_text"))
                           for cid, c in (cfg.get("conditions") or {}).items()}
        self.acts: dict[str, ActivityInfo] = {}
        self.warnings: list[str] = []
        self.branch_share = self._branch_shares()
        self._next_act = events.groupby(CASE)[ACT].shift(-1)

    # ------------------------------------------------------------------ helpers
    def _name(self, attr: str) -> str:
        return self.names.get(attr, attr.replace("_", " "))

    def _rows(self, activity: str):
        return self.events.index[self.events[ACT] == activity]

    def _branch_shares(self) -> dict:
        ev = self.events
        nxt = ev.groupby(CASE)[ACT].shift(-1)
        df = pd.DataFrame({"a": ev[ACT], "b": nxt}).dropna()
        counts = df.groupby(["a", "b"]).size()
        totals = df.groupby("a").size()
        return {(a, b): c / totals[a] for (a, b), c in counts.items()}

    # ------------------------------------------------------------------ stages
    def detect_stage(self, a: str) -> str:
        if a in self.cfg["stages"]:
            return self.cfg["stages"][a]
        if a in self.graph.start:
            return "initiation"
        if a in self.graph.end and not self.graph.successors.get(a):
            return "closure"
        if self.graph.is_split(a):
            return "decision_point"
        if a in self.graph.end:
            return "closure"
        return "execution_core"

    # ------------------------------------------------------------------ mining
    def _mine_conditions(self, a: str) -> list[Condition]:
        rows = self._rows(a)
        if len(rows) == 0:
            return []
        b_all = self.before
        out = []
        for attr in self.state_attrs:
            try:
                col = b_all.loc[rows, attr].dropna()
                if col.map(lambda v: isinstance(v, (list, dict, set))).any():
                    continue          # values that cannot be compared are not conditions
            except Exception:  # noqa: BLE001
                continue
            if len(col) < 0.5 * len(rows):
                continue
            top = col.value_counts(normalize=True)
            value, share = top.index[0], top.iloc[0]
            support = (b_all.loc[rows, attr] == value).mean()
            elsewhere = b_all.drop(index=rows)[attr]
            base = (elsewhere == value).mean() if len(elsewhere) else 0.0
            if support >= self.cfg["min_support"] and support - base >= self.cfg["min_lift"]:
                text = state_phrase(self._name(attr), value)
                c = Condition(f"{attr}={value}", text, None, None, attr, value, "mined")
                score = support - base
                fresh = any(self._changed_by(p, attr, value, a) for p in self.graph.predecessors.get(a, []))
                if fresh:
                    score += 0.5          # just produced by the step before: most explanatory
                elif _absent(value):
                    score -= 0.5          # a long-standing "x is false" explains little
                out.append((score, fresh or not _absent(value), c))
        out.sort(key=lambda x: -x[0])
        if any(keep for _, keep, _ in out):
            out = [x for x in out if x[1]]
        return [c for _, _, c in out]

    def _changed_by(self, a: str, attr: str, value, followed_by: str | None = None) -> bool:
        """Did activity `a` set attr=value (in the runs where `followed_by` came next)?"""
        rows = self._rows(a)
        if followed_by is not None:
            rows = rows[self._next_act.loc[rows].values == followed_by]
        if len(rows) == 0:
            return False
        b, af = self.before.loc[rows, attr], self.after.loc[rows, attr]
        changed = (af == value) & (b != value)
        if _absent(value) and a in self.graph.start:
            changed &= b.notna()      # initialising "x = false" when the case opens is not a change
        return bool(changed.mean() >= 0.5)

    def _mine_effects(self, a: str) -> list[str]:
        rows = self._rows(a)
        if len(rows) == 0:
            return []
        effects = []
        for attr in self.state_attrs:
            b, af = self.before.loc[rows, attr], self.after.loc[rows, attr]
            changed = (af.notna()) & ((b != af) | b.isna())
            if changed.mean() >= self.cfg["min_support"]:
                value = af[changed].mode().iloc[0]
                if _absent(value):
                    continue
                real = bool(b.notna().mean() >= 0.5)
                effects.append((0 if real else 1, state_phrase(self._name(attr), value, "becomes")))
        effects.sort(key=lambda x: x[0])
        return [e for _, e in effects]

    def _provided(self, a: str, cond: Condition) -> bool:
        rows = self._rows(a)
        if len(rows) == 0:
            return False
        after_true = cond.mask(self.after.loc[rows]).mean()
        before_true = cond.mask(self.before.loc[rows]).mean()
        return after_true >= self.cfg["min_support"] and before_true <= 0.5

    # ------------------------------------------------------------------ build
    def build(self):
        acfg = self.cfg.get("activities") or {}
        log_acts = set(self.events[ACT].unique())
        for a in self.graph.ordered():
            if a not in log_acts:
                self.warnings.append(f"'{a}' is in the model but never appears in the log.")
        for a in sorted(log_acts - set(self.graph.activities)):
            self.warnings.append(f"'{a}' appears in the log but not in the model; it is ignored.")

        pos = self.events.groupby(CASE).cumcount()
        mean_pos = pos.groupby(self.events[ACT]).mean().to_dict()
        order = sorted(self.graph.ordered(), key=lambda x: mean_pos.get(x, 1e9))
        for a in order:
            spec = acfg.get(a, {}) or {}
            stage = self.detect_stage(a)
            info = ActivityInfo(a, stage, spec.get("strategies") or self.cfg["strategies"].get(stage, []))
            info.runs = int((self.events[ACT] == a).sum())
            g = spec.get("goal")
            info.goals = [g] if isinstance(g, str) else list(g or [])
            if self.cfg["infer"]["goals"]:
                info.effects = self._mine_effects(a)
            # conditions
            conds = []
            for cid in spec.get("conditions", []) or []:
                if cid not in self.conditions:
                    self.conditions[cid] = Condition(cid, cid.replace("_", " "))
                    self.warnings.append(f"Condition '{cid}' of '{a}' has no definition; using its id as text.")
                conds.append(self.conditions[cid])
            if not conds and self.cfg["infer"]["conditions"]:
                conds = self._mine_conditions(a)
            rows = self._rows(a)
            if len(rows):
                joint = pd.Series(True, index=rows)
                for c in conds:
                    try:
                        m = c.mask(self.before.loc[rows])
                    except ValueError as e:
                        self.warnings.append(str(e))
                        m = pd.Series(False, index=rows)
                    info.condition_support[c.id] = float(m.mean())
                    joint &= m
                info.joint_support = float(joint.mean()) if conds else None
            info.conditions = conds[: self.cfg["max_conditions"]]
            self.acts[a] = info

        # what each activity provides for the activities after it
        for a, info in self.acts.items():
            explicit = (acfg.get(a, {}) or {}).get("provides") or []
            for s in self.graph.successors.get(a, []):
                nxt = self.acts.get(s.activity)
                if not nxt:
                    continue
                provided = []
                for c in nxt.conditions:
                    if c.id in explicit:
                        provided.append(c)
                    elif self.cfg["infer"]["provides"]:
                        try:
                            if self._provided(a, c):
                                provided.append(c)
                        except ValueError:
                            pass
                info.provides[s.activity] = provided

        for info in self.acts.values():
            info.explanations = {
                "goal": self.goal_text(info),
                "condition": self.condition_text(info),
                "future": self.future_text(info),
            }
            info.text = self.compose(info)
        return self

    # ------------------------------------------------------------------ text
    def _evidence(self, info: ActivityInfo) -> str:
        if not self.cfg["evidence"] or info.joint_support is None or not info.runs:
            return ""
        return self.t["evidence"].format(pct=round(100 * info.joint_support), total=info.runs)

    def goal_text(self, info: ActivityInfo, combined: bool = False) -> str | None:
        if info.goals:
            return self.t["goal"].format(activity=info.name, goal=join_words(info.goals))
        if info.effects:
            return self.t["goal_effects"].format(activity=info.name, effects=join_words(info.effects[:2]))
        return None

    def condition_text(self, info: ActivityInfo, combined: bool = False) -> str | None:
        if not info.conditions:
            if info.stage == "initiation":
                return None if combined else self.t["condition_none"].format(activity=info.name)
            return None
        conds = join_words([c.text for c in info.conditions])
        if self.cfg["tense"] == "past":
            conds = to_past(conds)
        key = "condition_combined" if combined else "condition"
        sentence = self.t[key].format(activity=info.name, conditions=conds)
        return sentence[:-1] + self._evidence(info) + "." if sentence.endswith(".") else sentence

    def _need_phrase(self, conds: list[Condition]):
        if all(c.needs for c in conds):
            return "needs", join_words([c.needs for c in conds])
        return "once", join_words([c.text for c in conds])

    def _clause(self, nexts: list[str], conds: list[Condition], t: dict, choice: bool) -> str:
        if len(nexts) > 1:
            names = ("either " + join_words(nexts, "or")) if choice else join_words(nexts)
        else:
            names = nexts[0]
        kind, phrase = self._need_phrase(conds)
        return t["needs_clause" if kind == "needs" else "once_clause"].format(next=names, needs=phrase)

    def future_text(self, info: ActivityInfo, combined: bool = False) -> str | None:
        succ = self.graph.successors.get(info.name, [])
        if not succ:
            return None if combined else self.t["future_end"].format(activity=info.name)
        groups: dict[tuple, list[str]] = {}
        conds_of: dict[tuple, list[Condition]] = {}
        for s in succ:
            provided = info.provides.get(s.activity, [])
            if provided:
                key = tuple(c.id for c in provided)
                groups.setdefault(key, []).append(s.activity)
                conds_of[key] = provided
        sentences = []
        if groups:
            choice = any(s.choice for s in succ) and len(succ) > 1
            clauses = [self._clause(nexts, conds_of[k], self.t, choice) for k, nexts in groups.items()]
            reasons = join_words(clauses, "or" if choice else "and")
            key = "future_combined" if combined else "future"
            sentences.append(self.t[key].format(activity=info.name, reasons=reasons))
            uncovered = [s for s in succ if not info.provides.get(s.activity)]
            if uncovered and not choice:
                sentences.append(self.t["future_combined_plain"].format(
                    next=self._next_names(info.name, uncovered)))
        else:
            names = self._next_names(info.name, succ)
            key = "future_combined_plain" if combined else "future_plain"
            sentences.append(self.t[key].format(activity=info.name, next=names))
        later = self._later(info.name)
        if later:
            sentences.append(self.t["future_later"].format(later=join_words(later)))
        return " ".join(sentences)

    def _next_names(self, a: str, succ) -> str:
        choice = any(s.choice for s in succ) and len(succ) > 1
        if choice:
            labels = []
            for s in succ:
                share = self.branch_share.get((a, s.activity))
                labels.append(self.t["branch_share"].format(next=s.activity, pct=round(100 * share))
                              if share is not None else s.activity)
            return "either " + join_words(labels, "or")
        parallel = any(s.parallel for s in succ) and len(succ) > 1
        return join_words([s.activity for s in succ], "and, in parallel," if parallel else "and")

    def _later(self, a: str) -> list[str]:
        depth = int(self.cfg["future_depth"])
        if depth <= 1:
            return []
        frontier, seen, later = [a], {a}, []
        first = {s.activity for s in self.graph.successors.get(a, [])}
        seen |= first
        frontier = list(first)
        for _ in range(depth - 1):
            nxt = []
            for x in frontier:
                for s in self.graph.successors.get(x, []):
                    if s.activity not in seen:
                        seen.add(s.activity)
                        later.append(s.activity)
                        nxt.append(s.activity)
            frontier = nxt
        return later

    def compose(self, info: ActivityInfo) -> str:
        strategies = info.strategies or ["condition"]
        if not self.cfg["combine"] or len(strategies) == 1:
            parts = [info.explanations.get(s) for s in strategies]
            parts = [p for p in parts if p]
            if not parts:  # fall back to whatever we can say
                parts = [p for p in info.explanations.values() if p][:1]
            return " ".join(parts) if self.cfg["combine"] else "\n".join(parts)
        # Combined paragraph: first strategy as the lead sentence, others as follow-ups.
        # A future explanation with no "because" is weak, so it moves to the end.
        if strategies[0] == "future" and not any(info.provides.values()):
            strategies = strategies[1:] + ["future"]
        lead = None
        sentences = []
        for s in strategies:
            if lead is None:
                lead = info.explanations.get(s)
                if lead:
                    sentences.append(lead)
                continue
            fn = {"goal": self.goal_text, "condition": self.condition_text, "future": self.future_text}[s]
            follow = fn(info, combined=True)
            if follow and s == "goal":
                follow = "Its purpose is to " + (join_words(info.goals) if info.goals else join_words(info.effects[:2])) + "."
            if follow:
                sentences.append(follow)
        if not sentences:
            sentences = [p for p in info.explanations.values() if p][:1]
        return " ".join(sentences)

    # ------------------------------------------------------------------ graph
    def execution_graph(self) -> nx.DiGraph:
        G = nx.DiGraph()
        for a, info in self.acts.items():
            G.add_node(a, type="activity", stage=info.stage, runs=info.runs, explanation=info.text,
                       goal_explanation=info.explanations["goal"] or "",
                       condition_explanation=info.explanations["condition"] or "",
                       future_explanation=info.explanations["future"] or "")
            for g in info.goals or info.effects[:2]:
                gid = f"goal: {g}"
                G.add_node(gid, type="goal", label=g)
                G.add_edge(a, gid, label="serves")
            for c in info.conditions:
                cid = f"condition: {c.text}"
                G.add_node(cid, type="condition", label=c.text, source=c.source)
                G.add_edge(cid, a, label="enables", support=info.condition_support.get(c.id, 0.0))
        for a, info in self.acts.items():
            for s in self.graph.successors.get(a, []):
                if s.activity not in self.acts:
                    continue
                kind = "xor" if s.choice else ("and" if s.parallel else "seq")
                G.add_edge(a, s.activity, label="next", gateway=kind,
                           share=float(self.branch_share.get((a, s.activity), 0.0)))
                for c in info.provides.get(s.activity, []):
                    G.add_edge(a, f"condition: {c.text}", label="provides")
        return G

    # ------------------------------------------------------------------ cases
    def explain_case(self, case_id: str) -> list[dict]:
        ev = self.events[self.events[CASE] == str(case_id)]
        if ev.empty:
            raise ValueError(f"Case '{case_id}' is not in the log.")
        past = {**TEMPLATES["past"], **self.cfg.get("templates", {})}
        steps, prev = [], None
        rows = list(ev.index)
        for i, idx in enumerate(rows):
            a = ev.at[idx, ACT]
            info = self.acts.get(a)
            step = {"activity": a, "time": str(ev.at[idx, TS]), "sentences": [], "warnings": []}
            if info is None:
                step["warnings"].append(f"{a} is not part of the model.")
                steps.append(step)
                prev = a
                continue
            st = self.before.loc[[idx]]
            held, failed = [], []
            for c in info.conditions:
                try:
                    (held if bool(c.mask(st).iloc[0]) else failed).append(c)
                except ValueError:
                    pass
            nxt = ev.at[rows[i + 1], ACT] if i + 1 < len(rows) else None
            goal = join_words(info.goals) if info.goals else join_words(info.effects[:2])
            for s in info.strategies or ["condition"]:
                lead = not step["sentences"]
                if s == "goal" and goal:
                    step["sentences"].append(
                        (past["goal"] if info.goals else past["goal_effects"]).format(activity=a, goal=goal, effects=goal)
                        if lead else f"Its purpose was to {goal}." if info.goals else f"As a result, {to_past(goal)}.")
                elif s == "condition" and held:
                    conds = to_past(join_words([c.text for c in held]))
                    step["sentences"].append(past["condition" if lead else "condition_combined"]
                                             .format(activity=a, conditions=conds))
                elif s == "future":
                    if nxt is None:
                        if lead:
                            step["sentences"].append(past["future_end"].format(activity=a))
                        continue
                    provided = info.provides.get(nxt, [])
                    if provided and nxt in {x.activity for x in self.graph.successors.get(a, [])}:
                        reasons = self._clause([nxt], provided, past, False)
                        step["sentences"].append(past["future" if lead else "future_combined"]
                                                 .format(activity=a, reasons=reasons))
                    else:
                        deferred = past["future_combined_plain"].format(activity=a, next=nxt)
                        step.setdefault("_deferred", []).append(deferred)
            deferred = step.pop("_deferred", [])
            if deferred and not step["sentences"]:
                step["sentences"].append(past["future_plain"].format(activity=a, next=nxt))
            else:
                step["sentences"].extend(deferred)
            if not step["sentences"]:
                step["sentences"].append(f"{a} was carried out.")
            if failed:
                neg = [c.not_text or f"it was not the case that {c.text}" for c in failed]
                step["warnings"].append(f"{a} was done although {join_words(neg)}.")
            allowed = {s.activity for s in self.graph.successors.get(prev, [])} if prev else set(self.graph.start)
            if prev is not None and a not in allowed:
                step["warnings"].append(f"{a} came right after {prev}, which the process model does not allow.")
            elif prev is None and a not in self.graph.start:
                step["warnings"].append(f"The case started with {a}, but the model starts with {join_words(self.graph.start, 'or')}.")
            steps.append(step)
            prev = a
        if prev and prev not in self.graph.end:
            steps[-1]["warnings"].append(f"The case stopped after {prev} without reaching the end of the process.")
        return steps

    def condition_violations(self) -> list[dict]:
        out = []
        for a, info in self.acts.items():
            if info.joint_support is not None and info.runs:
                missing = round(info.runs * (1 - info.joint_support))
                if missing:
                    out.append({"activity": a, "runs": info.runs, "without_conditions": missing})
        return out
