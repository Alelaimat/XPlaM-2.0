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
"""XPlaM-Explain: generate an explainable process model from a process model and its event log.

Based on Definitions 1-5 of "Context Matters: Evaluating Explainability in
Business Process Execution" (goal-based, condition-based and future-enabled
explanations over an Explainable Execution Graph).
"""
from __future__ import annotations

__author__ = "Ahmad Alelaimat"
__copyright__ = "© 2026 Ahmad Alelaimat"

from .config import load_config
from .errors import ConfigError, ModelError, OutputError, XPlaMError, describe, friendly  # noqa: F401
from .engine import Explainer
from .log import ACT, build_states, load_event_log, load_state_log
from . import bpmn_view as bv
from .model import petri_net_to_graph
from .report import write_all

__version__ = "2.0.0"


def build(config_path: str | None = None, overrides: dict | None = None) -> Explainer:
    cfg = load_config(config_path, overrides)
    events = load_event_log(cfg["log"], cfg["columns"])
    net, im, fm, bpmn, user_xml, source = bv.obtain_model(cfg, events)
    graph = petri_net_to_graph(net, im, fm)

    log_acts = set(events[ACT].unique())
    shared = log_acts & set(graph.activities)
    if not shared:
        ex_model = ", ".join(sorted(graph.activities)[:5])
        ex_log = ", ".join(sorted(log_acts)[:5])
        raise ModelError("The process model and the event log have no task names in common, so the log cannot "
                         f"explain the model.\nModel tasks: {ex_model} …\nLog activities: {ex_log} …",
                         "Use the same names in both (spelling and capitals matter), choose the model that belongs "
                         "to this log, or leave the model out to discover it from the log.")

    state_log = load_state_log(cfg["state_log"], cfg["state_columns"]) if cfg.get("state_log") else None
    try:
        before, after, attrs = build_states(events, cfg["state_attributes"], state_log, cfg["ignore_columns"])
    except KeyError as e:
        raise ConfigError(f"The state attribute {e} listed in 'state_attributes' is not a column of the event log.",
                          "Remove it from 'state_attributes', or check its spelling.") from e
    ex = Explainer(cfg, graph, events, before, after, attrs).build()
    ex.warnings = list(events.attrs.get("warnings", [])) + ex.warnings
    if not attrs:
        ex.warnings.append("The event log has no state columns, so conditions and goals could only be taken from "
                           "the configuration. Add columns describing the case's state to get mined explanations.")
    ex.model_source = source
    # BPMN view: the user's own drawing when it has one, otherwise an automatic layout
    docs = {name: info.text for name, info in ex.acts.items()}
    try:
        diagram = bv.diagram_from_xml(user_xml) if user_xml else bv.diagram_from_pm4py(bpmn)
        ex.diagram = diagram
        ex.decisions = bv.label_branches(diagram, ex)
        for dec in ex.decisions.values():
            dec["text"] = bv.decision_text(dec)
        if user_xml and bv.has_layout(user_xml) and cfg.get("layout", "keep") != "auto":
            ex.bpmn_xml, ex.layout_source = bv.enrich_bpmn_xml(user_xml, diagram, docs), "your diagram"
        else:
            ex.bpmn_xml, ex.layout_source = bv.to_bpmn_xml(diagram, docs, cfg["output"]["title"]), "automatic layout"
    except Exception as e:  # noqa: BLE001 - the explanations are still useful without the drawing
        ex.decisions, ex.bpmn_xml, ex.layout_source = {}, "", "none"
        try:
            ex.diagram = bv.diagram_from_pm4py(bpmn)
            ex.bpmn_xml = bv.to_bpmn_xml(ex.diagram, docs, cfg["output"]["title"])
            ex.layout_source = "automatic layout"
            ex.warnings.append(f"Your BPMN drawing could not be reused ({e.__class__.__name__}); "
                               "the diagram was laid out automatically instead.")
        except Exception as e2:  # noqa: BLE001
            ex.warnings.append(f"The BPMN diagram could not be drawn ({e2.__class__.__name__}: {e2}). "
                               "The explanations are still complete.")
    return ex


def run(config_path: str | None = None, overrides: dict | None = None, extra_cases=()):
    ex = build(config_path, overrides)
    cases = {}
    for c in list(ex.cfg.get("cases") or []) + list(extra_cases):
        try:
            cases[str(c)] = ex.explain_case(str(c))
        except ValueError:
            ex.warnings.append(f"Case '{c}' is not in the event log, so it was not narrated.")
    written = write_all(ex, cases)
    return ex, cases, written
