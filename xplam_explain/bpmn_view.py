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
"""BPMN side of the tool.

* `obtain_model` turns whatever the user gave (BPMN, PNML, PTML, or only an
  event log, in which case a process-mining algorithm discovers the model) into
  a Petri net (for the explanation semantics) plus a BPMN diagram (for display).
* `Diagram` is a light structure (nodes + sequence flows) read either from a
  pm4py BPMN object or from the user's own BPMN XML.
* `auto_layout` places the diagram left-to-right (no Graphviz needed).
* `to_bpmn_xml` / `enrich_bpmn_xml` write a standard BPMN 2.0 file in which each
  task carries its explanation as <documentation> and each branch out of an
  exclusive gateway is labelled with the condition that leads there.
"""
from __future__ import annotations

import os
import re
from collections import defaultdict
from dataclasses import dataclass, field
from xml.sax.saxutils import escape, quoteattr

import pm4py
from lxml import etree

from .errors import ModelError, check_input_file

BPMN_NS = "http://www.omg.org/spec/BPMN/20100524/MODEL"
MINERS = {
    "inductive": "Inductive Miner",
    "alpha": "Alpha Miner",
    "heuristics": "Heuristics Miner",
    "ilp": "ILP Miner",
}

SIZE = {"task": (110, 80), "xor": (50, 50), "and": (50, 50), "or": (50, 50),
        "start": (36, 36), "end": (36, 36), "event": (36, 36), "dummy": (0, 0)}


# ─────────────────────────────────────────────────────────────── model sources
def _check_xml(path: str, what: str, root_names: tuple) -> bytes:
    with open(path, "rb") as f:
        xml = f.read()
    try:
        root = etree.fromstring(xml, etree.XMLParser(huge_tree=True))
    except etree.XMLSyntaxError as e:
        line = f" (line {e.lineno})" if getattr(e, "lineno", None) else ""
        raise ModelError(f"The {what} file is not valid XML{line}: {e.msg if hasattr(e, 'msg') else e}\n{path}",
                         "The file may be damaged or cut off. Re-export it from your modelling tool.", path) from e
    tag = etree.QName(root.tag).localname
    if tag not in root_names:
        raise ModelError(f"This file is XML but not a {what} (its root element is <{tag}>):\n{path}",
                         f"Choose a {what} file.", path)
    return xml


def obtain_model(cfg: dict, events):
    """Return (net, im, fm, bpmn_obj, user_bpmn_xml_or_None, description)."""
    path = cfg.get("model")
    if path:
        path = check_input_file(path, "process model", (".bpmn", ".pnml", ".ptml", ".xml"), max_mb=200)
        ext = os.path.splitext(path)[1].lower()
        name = os.path.basename(path)
        if ext == ".xml":
            try:
                tag = etree.QName(etree.parse(path).getroot().tag).localname
            except etree.XMLSyntaxError as e:
                raise ModelError(f"The process model is not valid XML:\n{path}", "Re-export it from your modelling tool.", path) from e
            ext = {"definitions": ".bpmn", "pnml": ".pnml", "ptml": ".ptml"}.get(tag, ext)
        try:
            if ext == ".bpmn":
                xml = _check_xml(path, "BPMN model", ("definitions",))
                bpmn = pm4py.read_bpmn(path)
                if not any(True for _ in bpmn.get_nodes()):
                    raise ModelError(f"The BPMN file contains no process elements:\n{path}",
                                     "Make sure the diagram has tasks connected by sequence flows.", path)
                net, im, fm = pm4py.convert_to_petri_net(bpmn)
                return net, im, fm, bpmn, xml, f"Process model from {name} (BPMN)"
            if ext == ".pnml":
                _check_xml(path, "Petri net (PNML)", ("pnml",))
                net, im, fm = pm4py.read_pnml(path)
                if not im:
                    raise ModelError(f"The Petri net has no initial marking (no token in the start place):\n{path}",
                                     "Add a token to the start place in your modelling tool.", path)
                return net, im, fm, pm4py.convert_to_bpmn(net, im, fm), None, f"Process model from {name} (Petri net)"
            if ext == ".ptml":
                _check_xml(path, "process tree (PTML)", ("ptml",))
                tree = pm4py.read_ptml(path)
                net, im, fm = pm4py.convert_to_petri_net(tree)
                return net, im, fm, pm4py.convert_to_bpmn(tree), None, f"Process model from {name} (process tree)"
        except (ModelError, MemoryError):
            raise
        except Exception as e:  # noqa: BLE001 - pm4py raises many kinds
            raise ModelError(f"The process model could not be used:\n{path}\n({e.__class__.__name__}: {str(e)[:200]})",
                             "The model may use BPMN elements that are not supported (pools, sub-processes, events "
                             "with timers…). Simplify it, export it as PNML, or leave the model out to discover one.",
                             path) from e
        raise ModelError(f"Unsupported model format '{ext}':\n{path}", "Use .bpmn, .pnml or .ptml.", path)

    if events is None or len(events) == 0:
        raise ModelError("A process model cannot be discovered from an empty event log.", "Choose a log with events.")
    miner = (cfg.get("discover_model_with") or "inductive").lower()
    if miner not in MINERS:
        raise ModelError(f"Unknown discovery algorithm '{miner}'.", f"Use one of: {', '.join(MINERS)}.")
    noise = float(cfg.get("noise_threshold", 0.2))
    try:
        net, im, fm, bpmn, detail = _discover(events, miner, noise, float(cfg.get("dependency_threshold", 0.5)))
    except MemoryError:
        raise
    except Exception as e:  # noqa: BLE001
        if miner == "inductive":
            raise ModelError(f"The process model could not be discovered from the log ({e.__class__.__name__}: {str(e)[:200]}).",
                             "Check that the log has several cases with the same activity names.") from e
        # the other miners are less robust: fall back to the Inductive Miner, and say so
        net, im, fm, bpmn, detail = _discover(events, "inductive", noise, 0.5)
        detail += f"; the {MINERS[miner]} failed ({e.__class__.__name__}), so the Inductive Miner was used"
        miner = "inductive"
    desc = f"Discovered from the event log with the {MINERS[miner]}" + (f" ({detail})" if detail else "")
    return net, im, fm, bpmn, None, desc


def _discover(events, miner, noise, thr):
    if miner == "inductive":
        tree = pm4py.discover_process_tree_inductive(events, noise_threshold=noise)
        net, im, fm = pm4py.convert_to_petri_net(tree)
        return net, im, fm, pm4py.convert_to_bpmn(tree), f"noise threshold {noise:g}"
    if miner == "alpha":
        net, im, fm = pm4py.discover_petri_net_alpha(events)
        return net, im, fm, pm4py.convert_to_bpmn(net, im, fm), ""
    if miner == "heuristics":
        net, im, fm = pm4py.discover_petri_net_heuristics(events, dependency_threshold=thr)
        return net, im, fm, pm4py.convert_to_bpmn(net, im, fm), f"dependency threshold {thr:g}"
    net, im, fm = pm4py.discover_petri_net_ilp(events)
    return net, im, fm, pm4py.convert_to_bpmn(net, im, fm), ""


def has_layout(xml: bytes) -> bool:
    try:
        root = etree.fromstring(xml)
    except etree.XMLSyntaxError:
        return False
    shapes = root.xpath("//*[local-name()='BPMNShape']/*[local-name()='Bounds']")
    nodes = len(_flow_node_elements(root))
    spots = {(b.get("x"), b.get("y")) for b in shapes}
    return nodes > 0 and len(shapes) >= nodes and len(spots) >= 0.8 * len(shapes)   # not all piled up


# ─────────────────────────────────────────────────────────────── diagram
@dataclass
class Node:
    id: str
    kind: str          # task | xor | and | or | start | end | event
    name: str = ""
    direction: str = ""


@dataclass
class Diagram:
    nodes: dict[str, Node] = field(default_factory=dict)
    flows: list[tuple[str, str, str]] = field(default_factory=list)   # (flow id, source, target)
    flow_names: dict[str, str] = field(default_factory=dict)

    def out(self, n):
        return [f for f in self.flows if f[1] == n]

    def inc(self, n):
        return [f for f in self.flows if f[2] == n]


def diagram_from_pm4py(bpmn) -> Diagram:
    from pm4py.objects.bpmn.obj import BPMN
    d, ids = Diagram(), {}
    for i, n in enumerate(bpmn.get_nodes()):
        if isinstance(n, BPMN.Task):
            kind = "task"
        elif isinstance(n, BPMN.ExclusiveGateway):
            kind = "xor"
        elif isinstance(n, BPMN.ParallelGateway):
            kind = "and"
        elif isinstance(n, BPMN.InclusiveGateway):
            kind = "or"
        elif isinstance(n, BPMN.StartEvent):
            kind = "start"
        elif isinstance(n, BPMN.EndEvent):
            kind = "end"
        else:
            kind = "event"
        nid = f"{kind.capitalize()}_{i}"
        ids[id(n)] = nid
        d.nodes[nid] = Node(nid, kind, n.get_name() if kind == "task" else "")
    for j, f in enumerate(bpmn.get_flows()):
        d.flows.append((f"Flow_{j}", ids[id(f.get_source())], ids[id(f.get_target())]))
    _merge_silent(d)
    for n in d.nodes.values():
        if n.kind in ("xor", "and", "or"):
            n.direction = "Diverging" if len(d.out(n.id)) > 1 else "Converging"
    return d


def _merge_silent(d: Diagram):
    """Drop pass-through gateways (one in, one out) that conversions sometimes leave behind."""
    changed = True
    while changed:
        changed = False
        for nid, n in list(d.nodes.items()):
            if n.kind in ("xor", "and", "or"):
                i, o = d.inc(nid), d.out(nid)
                if len(i) == 1 and len(o) == 1:
                    src, tgt = i[0][1], o[0][2]
                    d.flows = [f for f in d.flows if f not in (i[0], o[0])] + [(i[0][0], src, tgt)]
                    del d.nodes[nid]
                    changed = True


def _local(tag) -> str:
    return etree.QName(tag).localname if isinstance(tag, str) else ""


def _flow_node_elements(root):
    out = []
    for el in root.iter():
        ln = _local(el.tag)
        if (ln.endswith("Task") or ln in ("task", "subProcess", "callActivity") or ln.endswith("Gateway")
                or ln.endswith("Event")) and el.get("id") and ln not in ("boundaryEvent",):
            out.append(el)
    return out


def diagram_from_xml(xml: bytes) -> Diagram:
    try:
        root = etree.fromstring(xml, etree.XMLParser(huge_tree=True))
    except etree.XMLSyntaxError as e:
        raise ModelError(f"The BPMN file is not valid XML: {e}", "Re-export it from your modelling tool.") from e
    d = Diagram()
    for el in _flow_node_elements(root):
        ln = _local(el.tag)
        kind = ("task" if (ln.endswith("Task") or ln in ("task", "subProcess", "callActivity")) else
                "xor" if ln == "exclusiveGateway" else "and" if ln == "parallelGateway" else
                "or" if ln == "inclusiveGateway" else "start" if ln == "startEvent" else
                "end" if ln == "endEvent" else "event")
        d.nodes[el.get("id")] = Node(el.get("id"), kind, (el.get("name") or "").strip())
    for el in root.iter():
        if _local(el.tag) == "sequenceFlow" and el.get("sourceRef") in d.nodes and el.get("targetRef") in d.nodes:
            d.flows.append((el.get("id") or f"Flow_{len(d.flows)}", el.get("sourceRef"), el.get("targetRef")))
    for n in d.nodes.values():
        if n.kind in ("xor", "and", "or"):
            n.direction = "Diverging" if len(d.out(n.id)) > 1 else "Converging"
    return d


# ─────────────────────────────────────────────────────────────── branch labels
def first_tasks(d: Diagram, nid: str, seen=None) -> list[str]:
    seen = seen or set()
    if nid in seen:
        return []
    seen.add(nid)
    n = d.nodes.get(nid)
    if n is None:
        return []
    if n.kind == "task":
        return [nid]
    out = []
    for _, _, t in d.out(nid):
        out += first_tasks(d, t, seen)
    return out


def branch_runs(d: Diagram, nid: str, ex, seen=None) -> int:
    """How many times a branch was entered: tasks count their runs, exclusive/inclusive
    gateways add up their alternatives, parallel gateways count once (the busiest path)."""
    seen = seen or set()
    if nid in seen:
        return 0
    seen.add(nid)
    n = d.nodes.get(nid)
    if n is None:
        return 0
    if n.kind == "task":
        return ex.acts[n.name].runs if n.name in ex.acts else 0
    vals = [branch_runs(d, t, ex, set(seen)) for _, _, t in d.out(nid)]
    if not vals:
        return 0
    return max(vals) if n.kind == "and" else sum(vals)


def label_branches(d: Diagram, ex) -> dict[str, dict]:
    """For every diverging exclusive/inclusive gateway, label its outgoing flows with the
    condition that distinguishes that branch, plus how often the branch was taken."""
    decisions = {}
    for gid, g in d.nodes.items():
        if g.kind not in ("xor", "or") or len(d.out(gid)) < 2:
            continue
        branches = []
        for fid, _, tgt in d.out(gid):
            tasks = [d.nodes[t].name for t in first_tasks(d, tgt)]
            branches.append((fid, tgt, tasks))
        cond_sets = []
        for _, _, tasks in branches:
            ids = set()
            for t in tasks:
                info = ex.acts.get(t)
                if info:
                    ids |= {c.id for c in info.conditions}
            cond_sets.append(ids)
        common = set.intersection(*cond_sets) if cond_sets else set()
        runs = [branch_runs(d, tgt, ex) for _, tgt, _ in branches]
        total = sum(runs) or 1
        items = []
        for (fid, tgt, tasks), ids, r in zip(branches, cond_sets, runs):
            texts = []
            for t in tasks:
                info = ex.acts.get(t)
                if info:
                    texts += [c.text for c in info.conditions if c.id in ids - common and c.text not in texts]
            cond = texts[0] if texts else ""
            pct = round(100 * r / total)
            name = (f"{cond} ({pct}%)" if cond else f"{pct}%") if ex.cfg.get("branch_labels", True) else ""
            if name:
                d.flow_names[fid] = name
            items.append({"flow": fid, "to": tasks, "condition": cond, "pct": pct})
        before = [d.nodes[s].name for _, s, _ in d.inc(gid) if d.nodes.get(s) and d.nodes[s].kind == "task"]
        decisions[gid] = {"after": before, "branches": items, "kind": g.kind}
    return decisions


def decision_text(dec: dict) -> str:
    parts = []
    for b in dec["branches"]:
        who = " and ".join(b["to"]) or "the end of the process"
        when = f" when {b['condition']}" if b["condition"] else ""
        parts.append(f"{who}{when} ({b['pct']}% of cases)")
    after = f"After {' / '.join(dec['after'])}, the" if dec["after"] else "The"
    joiner = "one or more of" if dec["kind"] == "or" else "one of"
    return f"{after} process takes {joiner} these paths: " + "; ".join(parts) + "."


# ─────────────────────────────────────────────────────────────── layout
def auto_layout(d: Diagram):
    """Layered left-to-right layout. Returns (bounds, waypoints) keyed by node / flow id."""
    succ, pred = defaultdict(list), defaultdict(list)
    for fid, s, t in d.flows:
        succ[s].append((fid, t))
        pred[t].append((fid, s))
    starts = [n for n in d.nodes if not pred[n]] or list(d.nodes)[:1]
    starts.sort(key=lambda n: 0 if d.nodes[n].kind == "start" else 1)

    # 1. back edges via DFS
    back, state = set(), {}

    def dfs(u):
        state[u] = 1
        for fid, v in succ[u]:
            if state.get(v) == 1:
                back.add(fid)
            elif v not in state:
                dfs(v)
        state[u] = 2

    import sys
    sys.setrecursionlimit(max(10000, sys.getrecursionlimit()))
    for s in starts + list(d.nodes):
        if s not in state:
            dfs(s)
    fwd = [(fid, s, t) for fid, s, t in d.flows if fid not in back]

    # 2. ranks = longest path
    indeg = defaultdict(int)
    for _, _, t in fwd:
        indeg[t] += 1
    rank = {n: 0 for n in d.nodes}
    queue = [n for n in d.nodes if indeg[n] == 0]
    order = []
    while queue:
        u = queue.pop(0)
        order.append(u)
        for fid, s, t in fwd:
            if s == u:
                rank[t] = max(rank[t], rank[u] + 1)
                indeg[t] -= 1
                if indeg[t] == 0:
                    queue.append(t)
    ends = [n for n in d.nodes if d.nodes[n].kind == "end"]
    if ends:
        last = max(rank.values())
        for e in ends:
            rank[e] = last

    # 3. dummy nodes for long edges
    kinds = {n: d.nodes[n].kind for n in d.nodes}
    chains, edges = {}, []
    for fid, s, t in fwd:
        chain = [s]
        for r in range(rank[s] + 1, rank[t]):
            dn = f"__d_{fid}_{r}"
            kinds[dn], rank[dn] = "dummy", r
            chain.append(dn)
        chain.append(t)
        chains[fid] = chain
        edges += list(zip(chain, chain[1:]))
    layers = defaultdict(list)
    for n in kinds:
        layers[rank[n]].append(n)
    up, down = defaultdict(list), defaultdict(list)
    for a, b in edges:
        down[a].append(b)
        up[b].append(a)

    # 4. ordering (barycentre sweeps), seeded by DFS order
    seed = {n: i for i, n in enumerate(order)}
    for r in layers:
        layers[r].sort(key=lambda n: seed.get(n, 1e6))
    pos = {n: i for r in layers for i, n in enumerate(layers[r])}
    R = sorted(layers)
    for _ in range(6):
        for rs, nb in ((R[1:], up), (R[-2::-1], down)):
            for r in rs:
                def bc(n):
                    ns = nb[n]
                    return sum(pos[x] for x in ns) / len(ns) if ns else pos[n]
                layers[r].sort(key=bc)
                for i, n in enumerate(layers[r]):
                    pos[n] = i

    # 5. coordinates: x by column, y by priority straightening
    colw = {r: max([SIZE[kinds[n]][0] for n in layers[r]] + [30]) for r in R}
    x, cx = {}, 60
    for r in R:
        for n in layers[r]:
            x[n] = cx + colw[r] / 2
        cx += colw[r] + 75
    GAP = 135
    y = {n: 100 + pos[n] * GAP for n in kinds}
    for r in R:  # centre each layer
        k = len(layers[r])
        for i, n in enumerate(layers[r]):
            y[n] = 260 + (i - (k - 1) / 2) * GAP
    for _ in range(8):
        for r in R[1:] + R[-2::-1]:
            want = {}
            for n in layers[r]:
                nbrs = up[n] + down[n]
                if kinds[n] == "dummy" and up[n]:
                    want[n] = y[up[n][0]]      # long flows run straight, then bend once at the end
                elif nbrs:
                    ys = sorted(y[m] for m in nbrs)
                    want[n] = ys[len(ys) // 2] if len(ys) % 2 else (ys[len(ys) // 2 - 1] + ys[len(ys) // 2]) / 2
                else:
                    want[n] = y[n]
            # place in order, keep min gap, then shift to minimise displacement
            seq = layers[r]
            ys = []
            for i, n in enumerate(seq):
                v = want[n]
                if i and v < ys[-1] + GAP:
                    v = ys[-1] + GAP
                ys.append(v)
            shift = sum(want[n] - v for n, v in zip(seq, ys)) / len(seq)
            for n, v in zip(seq, ys):
                y[n] = v + shift
    top = min(y[n] - SIZE[kinds[n]][1] / 2 for n in kinds)
    for n in y:
        y[n] += 80 - top

    bounds = {}
    for n in d.nodes:
        w, h = SIZE[kinds[n]]
        bounds[n] = (x[n] - w / 2, y[n] - h / 2, w, h)

    # 6. orthogonal waypoints
    def side_points(n, toward_y, outgoing):
        w, h = SIZE[kinds[n]]
        if kinds[n] in ("xor", "and", "or") and abs(toward_y - y[n]) > 1:
            return (x[n], y[n] + (h / 2 if toward_y > y[n] else -h / 2)), True
        return ((x[n] + w / 2) if outgoing else (x[n] - w / 2), y[n]), False

    way = {}
    for fid, chain in chains.items():
        s, t = chain[0], chain[-1]
        nxt, prv = chain[1], chain[-2]
        p0, vert0 = side_points(s, y[nxt], True)
        p1, vert1 = side_points(t, y[prv], False)
        pts = [p0]
        cur = p0
        inner = chain[1:-1]
        for dn in inner:
            if abs(y[dn] - cur[1]) > 1:
                if vert0 and cur == p0:
                    pts.append((cur[0], y[dn]))
                else:
                    mx = (cur[0] + x[dn]) / 2
                    pts += [(mx, cur[1]), (mx, y[dn])]
                cur = (pts[-1][0], y[dn])
            vert0 = False
        if abs(p1[1] - cur[1]) > 1 or vert1:
            if vert1:
                pts.append((p1[0], cur[1]))
            elif vert0 and cur == p0:
                pts.append((cur[0], p1[1]))
            else:
                mx = (cur[0] + p1[0]) / 2 if not inner else max(cur[0], p1[0] - 30)
                pts += [(mx, cur[1]), (mx, p1[1])]
        pts.append(p1)
        way[fid] = _simplify(pts)
    bottom = max(b[1] + b[3] for b in bounds.values())
    for k, (fid, s, t) in enumerate([f for f in d.flows if f[0] in back]):
        sx, sy, sw, sh = bounds[s]
        tx, ty, tw, th = bounds[t]
        lane = bottom + 40 + 18 * k
        way[fid] = [(sx + sw / 2, sy + sh), (sx + sw / 2, lane), (tx + tw / 2, lane), (tx + tw / 2, ty + th)]
    return bounds, way


def _simplify(pts):
    out = []
    for p in pts:
        p = (round(p[0], 1), round(p[1], 1))
        if out and p == out[-1]:
            continue
        if len(out) >= 2 and ((out[-2][0] == out[-1][0] == p[0]) or (out[-2][1] == out[-1][1] == p[1])):
            out[-1] = p
            continue
        out.append(p)
    return out


# ─────────────────────────────────────────────────────────────── XML
TAG = {"task": "task", "xor": "exclusiveGateway", "and": "parallelGateway", "or": "inclusiveGateway",
       "start": "startEvent", "end": "endEvent", "event": "intermediateThrowEvent"}


def to_bpmn_xml(d: Diagram, docs: dict[str, str], title: str) -> str:
    bounds, way = auto_layout(d)
    from .about import COPYRIGHT, NAME, VERSION
    L = ['<?xml version="1.0" encoding="UTF-8"?>',
         f'<!-- Generated by {NAME} ({COPYRIGHT}) -->',
         '<bpmn:definitions xmlns:bpmn="http://www.omg.org/spec/BPMN/20100524/MODEL" '
         'xmlns:bpmndi="http://www.omg.org/spec/BPMN/20100524/DI" xmlns:dc="http://www.omg.org/spec/DD/20100524/DC" '
         'xmlns:di="http://www.omg.org/spec/DD/20100524/DI" id="Definitions_1" '
         'targetNamespace="http://xplam.org/explainable" exporter="XPlaM 2.0" exporterVersion="' + VERSION + '">',
         f'  <bpmn:process id="Process_1" name={quoteattr(title)} isExecutable="false">']
    for n in d.nodes.values():
        attrs = f'id="{n.id}"' + (f" name={quoteattr(n.name)}" if n.name else "")
        if n.direction:
            attrs += f' gatewayDirection="{n.direction}"'
        L.append(f"    <bpmn:{TAG[n.kind]} {attrs}>")
        if n.kind == "task" and docs.get(n.name):
            L.append(f"      <bpmn:documentation>{escape(docs[n.name])}</bpmn:documentation>")
        for fid, _, _ in d.inc(n.id):
            L.append(f"      <bpmn:incoming>{fid}</bpmn:incoming>")
        for fid, _, _ in d.out(n.id):
            L.append(f"      <bpmn:outgoing>{fid}</bpmn:outgoing>")
        L.append(f"    </bpmn:{TAG[n.kind]}>")
    for fid, s, t in d.flows:
        nm = d.flow_names.get(fid)
        L.append(f'    <bpmn:sequenceFlow id="{fid}" sourceRef="{s}" targetRef="{t}"'
                 + (f" name={quoteattr(nm)}" if nm else "") + " />")
    L += ["  </bpmn:process>", '  <bpmndi:BPMNDiagram id="Diagram_1">',
          '    <bpmndi:BPMNPlane id="Plane_1" bpmnElement="Process_1">']
    for nid, (bx, by, bw, bh) in bounds.items():
        marker = ' isMarkerVisible="true"' if d.nodes[nid].kind == "xor" else ""
        L.append(f'      <bpmndi:BPMNShape id="{nid}_di" bpmnElement="{nid}"{marker}>'
                 f'<dc:Bounds x="{bx:.0f}" y="{by:.0f}" width="{bw:.0f}" height="{bh:.0f}" /></bpmndi:BPMNShape>')
    for fid, pts in way.items():
        wp = "".join(f'<di:waypoint x="{px:.0f}" y="{py:.0f}" />' for px, py in pts)
        label = ""
        if fid in d.flow_names and len(pts) >= 2:
            # put the label along the last horizontal stretch, just above the line
            (ax, ay), (bx2, by2) = pts[-2], pts[-1]
            lx = min(ax, bx2) + 4 if ay == by2 else ax + 6
            ly = (ay if ay == by2 else (ay + by2) / 2) - 30
            label = (f'<bpmndi:BPMNLabel><dc:Bounds x="{lx:.0f}" y="{ly:.0f}" width="{max(60, abs(bx2 - ax) - 8):.0f}" '
                     f'height="27" /></bpmndi:BPMNLabel>')
        L.append(f'      <bpmndi:BPMNEdge id="{fid}_di" bpmnElement="{fid}">{wp}{label}</bpmndi:BPMNEdge>')
    L += ["    </bpmndi:BPMNPlane>", "  </bpmndi:BPMNDiagram>", "</bpmn:definitions>"]
    return "\n".join(L)


def enrich_bpmn_xml(xml: bytes, d: Diagram, docs: dict[str, str]) -> str:
    """Keep the user's own BPMN (and its drawing); add explanations and branch labels."""
    root = etree.fromstring(xml)
    for el in _flow_node_elements(root):
        name = (el.get("name") or "").strip()
        if d.nodes.get(el.get("id")) and d.nodes[el.get("id")].kind == "task" and docs.get(name):
            for old in [c for c in el if _local(c.tag) == "documentation"]:
                el.remove(old)
            doc = etree.Element(f"{{{BPMN_NS}}}documentation")
            doc.text = docs[name]
            el.insert(0, doc)
    for el in root.iter():
        if _local(el.tag) == "sequenceFlow" and not el.get("name") and el.get("id") in d.flow_names:
            el.set("name", d.flow_names[el.get("id")])
    return etree.tostring(root, xml_declaration=True, encoding="UTF-8").decode("utf-8")


def safe_filename(text: str) -> str:
    return re.sub(r"[^\w\- ]+", "", text).strip() or "process"
