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
"""Generate the IT incident resolution example from the paper:
a BPMN model, a 1000-case event log (CSV + XES) whose columns record the state
after each event, and a separate state-transition log."""
import os
import random
from datetime import datetime, timedelta

import pandas as pd
import pm4py
from pm4py.objects.process_tree.utils.generic import parse as parse_tree

HERE = os.path.dirname(os.path.abspath(__file__))
random.seed(7)

tree = parse_tree("->( 'Log Ticket', 'Detect Issue', 'Verify Issue', "
                  "X( ->( 'Isolate Cause', 'Apply Fix' ), "
                  "->( 'Escalate Ticket', X( 'Forward Ticket', ->( 'Create Record', 'Link Record' ) ) ) ), "
                  "'Close Ticket' )")
bpmn_path = os.path.join(HERE, "incident_model.bpmn")
pm4py.write_bpmn(pm4py.convert_to_bpmn(tree), bpmn_path, auto_layout=False)
# keep only the process logic (no drawing), so XPlaM-Explain lays the diagram out itself
from lxml import etree
root = etree.parse(bpmn_path)
for d in root.xpath("//*[local-name()='BPMNDiagram']"):
    d.getparent().remove(d)
root.write(bpmn_path, xml_declaration=True, encoding="UTF-8")
net, im, fm = pm4py.convert_to_petri_net(tree)
pm4py.write_pnml(net, im, fm, os.path.join(HERE, "incident_model.pnml"))

rows = []
t0 = datetime(2026, 1, 5, 8, 0)
for case in range(1, 1001):
    t = t0 + timedelta(minutes=37 * case)
    s = {"ticket_status": None, "symptoms": None, "issue_verified": False, "known_fix": None,
         "root_cause": "unknown", "escalated": False, "staff_available": None, "problem_record": None}

    def ev(act, **changes):
        global t
        t += timedelta(minutes=random.randint(5, 90))
        s.update(changes)
        rows.append({"case_id": f"C{case:04d}", "activity": act, "timestamp": t.isoformat(),
                     "resource": random.choice(["Ana", "Omar", "Lina", "Sam"]), **s})

    noisy = random.random() < 0.04
    ev("Log Ticket", ticket_status="logged")
    ev("Detect Issue", symptoms="observed")
    ev("Verify Issue", issue_verified=True, known_fix=random.random() < 0.6)
    if s["known_fix"]:
        if noisy:   # fault: fix applied before the root cause was isolated
            ev("Apply Fix", ticket_status="resolved")
            ev("Isolate Cause", root_cause="identified")
        else:
            ev("Isolate Cause", root_cause="identified")
            ev("Apply Fix", ticket_status="resolved")
    else:
        ev("Escalate Ticket", escalated=True, staff_available=random.random() < 0.55)
        if s["staff_available"]:
            ev("Forward Ticket", ticket_status="delegated")
        else:
            ev("Create Record", problem_record="created")
            ev("Link Record", problem_record="linked", ticket_status="documented")
    ev("Close Ticket", ticket_status="closed")

df = pd.DataFrame(rows)
df.to_csv(os.path.join(HERE, "incident_log.csv"), index=False)
xes = pm4py.format_dataframe(df.copy(), case_id="case_id", activity_key="activity", timestamp_key="timestamp")
pm4py.write_xes(xes, os.path.join(HERE, "incident_log.xes"))
print(f"{df.case_id.nunique()} cases, {len(df)} events")
