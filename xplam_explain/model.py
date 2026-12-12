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
"""Load a process model and reduce it to an activity-level control-flow graph.

Any supported model (BPMN, PNML, PTML) is converted to a Petri net, then silent
transitions are skipped so that every activity knows which activities can follow
it, and whether that is a plain sequence, an exclusive choice (XOR) or a
parallel split (AND).
"""
from __future__ import annotations

import os
from collections import deque
from dataclasses import dataclass, field

import pm4py


@dataclass
class Successor:
    activity: str
    choice: bool = False      # reached through an exclusive (XOR) split
    parallel: bool = False    # reached through a parallel (AND) split


@dataclass
class ActivityGraph:
    activities: list[str]
    successors: dict[str, list[Successor]]
    start: list[str]
    end: list[str]
    predecessors: dict[str, list[str]] = field(default_factory=dict)

    def __post_init__(self):
        if not self.predecessors:
            preds = {a: [] for a in self.activities}
            for a, succ in self.successors.items():
                for s in succ:
                    preds.setdefault(s.activity, []).append(a)
            self.predecessors = preds

    def is_split(self, activity: str) -> bool:
        return any(s.choice for s in self.successors.get(activity, []))

    def ordered(self) -> list[str]:
        """Activities in breadth-first order from the start (for readable reports)."""
        seen, out, q = set(), [], deque(self.start)
        while q:
            a = q.popleft()
            if a in seen:
                continue
            seen.add(a)
            out.append(a)
            q.extend(s.activity for s in self.successors.get(a, []))
        out += [a for a in self.activities if a not in seen]
        return out


def load_petri_net(path: str):
    ext = os.path.splitext(path)[1].lower()
    if ext == ".bpmn":
        bpmn = pm4py.read_bpmn(path)
        return pm4py.convert_to_petri_net(bpmn)
    if ext == ".pnml":
        return pm4py.read_pnml(path)
    if ext == ".ptml":
        tree = pm4py.read_ptml(path)
        return pm4py.convert_to_petri_net(tree)
    raise ValueError(f"Unsupported model format '{ext}'. Use .bpmn, .pnml or .ptml")


def discover_petri_net(df, miner: str = "inductive"):
    if miner == "alpha":
        return pm4py.discover_petri_net_alpha(df)
    if miner == "heuristics":
        return pm4py.discover_petri_net_heuristics(df)
    return pm4py.discover_petri_net_inductive(df)


def _walk(places, initial_parallel=False):
    """From a set of places, find the visible transitions reachable via silent ones."""
    found: dict[str, Successor] = {}
    stack = [(p, False, initial_parallel) for p in places]
    seen = set()
    while stack:
        place, choice, parallel = stack.pop()
        if id(place) in seen:
            continue
        seen.add(id(place))
        branching = len(place.out_arcs) > 1
        for arc in place.out_arcs:
            t = arc.target
            c = choice or branching
            if t.label:
                prev = found.get(t.label)
                if prev is None:
                    found[t.label] = Successor(t.label, c, parallel)
                else:
                    prev.choice |= c
                    prev.parallel |= parallel
            else:
                p2 = parallel or len(t.out_arcs) > 1
                for a2 in t.out_arcs:
                    stack.append((a2.target, c, p2))
    return list(found.values())


def _reaches_end(t, final_places) -> bool:
    stack, seen = [a.target for a in t.out_arcs], set()
    while stack:
        p = stack.pop()
        if id(p) in seen:
            continue
        seen.add(id(p))
        if p in final_places:
            return True
        for arc in p.out_arcs:
            if not arc.target.label:
                stack.extend(a.target for a in arc.target.out_arcs)
    return False


def petri_net_to_graph(net, im, fm) -> ActivityGraph:
    from .errors import ModelError
    visible = [t for t in net.transitions if t.label]
    if not visible:
        raise ModelError("The process model has no named tasks, so there is nothing to explain.",
                         "Give the tasks names in your model, or check that the right file was chosen.")
    activities = sorted({t.label for t in visible})
    successors: dict[str, list[Successor]] = {a: [] for a in activities}
    for t in visible:
        parallel = len(t.out_arcs) > 1
        for s in _walk([a.target for a in t.out_arcs], parallel):
            existing = next((x for x in successors[t.label] if x.activity == s.activity), None)
            if existing:
                existing.choice |= s.choice
                existing.parallel |= s.parallel
            else:
                successors[t.label].append(s)
    start = [s.activity for s in _walk(list(im.keys()))]
    final_places = set(fm.keys())
    end = sorted({t.label for t in visible if _reaches_end(t, final_places)})
    return ActivityGraph(activities, successors, start, end)
