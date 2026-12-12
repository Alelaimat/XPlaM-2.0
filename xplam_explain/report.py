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
"""Write the explainable process model out as HTML, Markdown, JSON and GraphML."""
from __future__ import annotations

import html
import json
import os

import networkx as nx

from .about import credit_line, generator
from .engine import STAGE_LABELS, Explainer

STRAT_LABELS = {"goal": "Why (goal)", "condition": "When (conditions)", "future": "What next (future)"}


def to_dict(ex: Explainer, cases: dict) -> dict:
    G = ex.execution_graph()
    return {
        "title": ex.cfg["output"]["title"],
        "model_source": getattr(ex, "model_source", ""),
        "decisions": {g: {k: v for k, v in d.items()} for g, d in getattr(ex, "decisions", {}).items()},
        "start": ex.graph.start,
        "end": ex.graph.end,
        "activities": [
            {
                "activity": i.name,
                "stage": i.stage,
                "strategies": i.strategies,
                "explanation": i.text,
                "all_explanations": i.explanations,
                "goals": i.goals,
                "effects": i.effects,
                "conditions": [{"id": c.id, "text": c.text, "source": c.source,
                                "support": round(i.condition_support.get(c.id, 0.0), 3)} for c in i.conditions],
                "runs": i.runs,
                "next": [{"activity": s.activity, "choice": s.choice, "parallel": s.parallel,
                          "provides": [c.text for c in i.provides.get(s.activity, [])]}
                         for s in ex.graph.successors.get(i.name, [])],
            }
            for i in ex.acts.values()
        ],
        "graph": nx.node_link_data(G, edges="edges"),
        "cases": cases,
        "condition_violations": ex.condition_violations(),
        "warnings": ex.warnings,
    }


def write_markdown(ex: Explainer, cases: dict, path: str):
    L = [f"# {ex.cfg['output']['title']}", ""]
    for i in ex.acts.values():
        L += [f"## {i.name}", f"*{STAGE_LABELS[i.stage]}*", "", i.text, ""]
        if ex.cfg["show_other_strategies"]:
            others = [(s, t) for s, t in i.explanations.items() if t and s not in i.strategies]
            if others:
                L += ["More:"] + [f"- **{STRAT_LABELS[s]}:** {t}" for s, t in others] + [""]
    if cases:
        L += ["# Case walkthroughs", ""]
        for cid, steps in cases.items():
            L += [f"## Case {cid}", ""]
            for n, st in enumerate(steps, 1):
                L.append(f"{n}. " + " ".join(st["sentences"]))
                for w in st["warnings"]:
                    L.append(f"   - ⚠ {w}")
            L.append("")
    if ex.warnings:
        L += ["# Notes", ""] + [f"- {w}" for w in ex.warnings]
    L += ["", "---", f"*{credit_line()}*"]
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(L))


def write_graphml(ex: Explainer, path: str):
    G = ex.execution_graph()
    for _, d in G.nodes(data=True):
        for k, v in list(d.items()):
            if v is None:
                d[k] = ""
    nx.write_graphml(G, path)


BPMN_JS = "https://cdn.jsdelivr.net/npm/bpmn-js@18.33.1/dist"

UI = {
    "en": {"stage": STAGE_LABELS, "strat": STRAT_LABELS, "other": "Other explanations", "runs": "{n} runs in the log",
           "decision": "Decision", "after": " after ", "gateway": "Gateway",
           "sub": "Click a task in the BPMN diagram to see, in plain language, why it is done. You can also click a gateway to see how the decision is made.",
           "checked": "explanations checked against the event log", "from_text": "explanations taken from the text",
           "ann": "Show conditions (✓) and goals (◎) for every task", "fit": "Fit to screen", "tasks": "Tasks:",
           "empty_b": "Click a task to see why it is done.",
           "empty": "Select a task or a gateway in the diagram, or a task in the list. Its explanation will appear here.",
           "trace": "How the text was read", "trace_p": "Each sentence of the text and what was extracted from it. Use it to check the model and to improve the wording of the text.",
           "sentence": "Sentence", "reading": "Extracted", "notes": "Notes", "source": "From sentence {n}: “{s}”",
           "rules": "Rules", "rules_p": "Sentences that state a rule (a permission, a requirement, a definition) rather than a step. "
           "Each is linked to the step it is about, when one could be found.", "rule": "Rule", "rule_task": "Applies to"},
    "ar": {"stage": {"initiation": "البداية", "execution_core": "التنفيذ", "decision_point": "نقطة قرار", "closure": "الإغلاق"},
           "strat": {"goal": "لماذا (الهدف)", "condition": "متى (الشروط)", "future": "ماذا بعد (المستقبل)"},
           "other": "تفسيرات أخرى", "runs": "{n} مرة في السجل", "decision": "قرار", "after": " بعد ", "gateway": "بوابة",
           "sub": "انقر على أي مهمة في مخطط BPMN لترى بلغة واضحة سبب تنفيذها. ويمكنك النقر على البوابة لمعرفة كيف يُتخذ القرار.",
           "checked": "التفسيرات مُتحقق منها من سجل الأحداث", "from_text": "التفسيرات مأخوذة من النص",
           "ann": "إظهار الشروط (✓) والأهداف (◎) لكل المهام", "fit": "ملاءمة الشاشة", "tasks": "المهام:",
           "empty_b": "انقر على مهمة لترى سبب تنفيذها.",
           "empty": "اختر مهمة أو بوابة من المخطط، أو مهمة من القائمة، وسيظهر تفسيرها هنا.",
           "trace": "كيف تمت قراءة النص", "trace_p": "كل جملة في النص وما تم استخراجه منها. استخدمه لمراجعة النموذج ولتحسين صياغة النص.",
           "sentence": "الجملة", "reading": "ما تم استخراجه", "notes": "ملاحظات", "source": "من الجملة {n}: «{s}»",
           "rules": "القواعد", "rules_p": "جمل تنص على قاعدة (جواز أو اشتراط أو تعريف) وليست خطوة. ربطت كل قاعدة بالخطوة التي تخصها إن وُجدت.",
           "rule": "القاعدة", "rule_task": "تنطبق على"},
}


def _short(t: str, k: int = 44) -> str:
    return t if len(t) <= k else t[:k - 1].rsplit(" ", 1)[0] + "…"


def write_html(ex: Explainer, cases: dict, path: str):
    e = html.escape
    lang = getattr(ex, "lang", "en")
    T = UI[lang]
    rtl = lang == "ar"
    cards, chips, overlay = [], [], {}
    for i in ex.acts.values():
        more = ""
        if ex.cfg["show_other_strategies"]:
            others = [(s, t) for s, t in i.explanations.items() if t and s not in i.strategies]
            if others:
                more = f"<details><summary>{T['other']}</summary><ul>" + "".join(
                    f"<li><b>{e(T['strat'][s])}:</b> {e(t)}</li>" for s, t in others) + "</ul></details>"
        tags = "".join(f'<span class="tag {s}">{e(T["strat"][s])}</span>' for s in i.strategies)
        src = ""
        if getattr(i, "source", ""):
            src = f'<p class="srcline">{e(T["source"].format(n=i.sentence, s=i.source))}</p>'
        runs = f'<span class="runs">{e(T["runs"].format(n=i.runs))}</span>' if i.runs else ""
        chips.append(f'<button class="chip" data-act="{e(i.name)}" title="{e(T['stage'][i.stage])}">'
                     f'<i class="dot {i.stage}"></i>{e(i.name)}</button>')
        cards.append(f"""
<article class="card" data-act="{e(i.name)}" hidden>
  <header><h3>{e(i.name)}</h3><span class="stage {i.stage}">{e(T['stage'][i.stage])}</span></header>
  <p class="expl">{e(i.text)}</p>
  <div class="tags">{tags}{runs}</div>
  {src}{more}
</article>""")
        goal = i.goals[0] if i.goals else (i.effects[0] if i.effects else "")
        overlay[i.name] = {"when": [_short(c.text) for c in i.conditions], "goal": _short(goal) if goal else ""}
    for gid, dec in getattr(ex, "decisions", {}).items():
        cards.append(f"""
<article class="card" data-act="{e(gid)}" hidden>
  <header><h3>{T['decision']}{(T['after'] + e(' / '.join(dec['after']))) if dec['after'] else ''}</h3><span class="stage decision_point">{T['gateway']}</span></header>
  <p class="expl">{e(dec['text'])}</p>
</article>""")
    case_html = ""
    if cases:
        blocks = []
        for cid, steps in cases.items():
            items = []
            for st in steps:
                warn = "".join(f'<div class="warn">⚠ {e(w)}</div>' for w in st["warnings"])
                items.append(f"<li><b>{e(st['activity'])}</b> — {e(' '.join(st['sentences']))}{warn}</li>")
            blocks.append(f"<details class='case'><summary>Case {e(str(cid))}"
                          f"{' ⚠' if any(s['warnings'] for s in steps) else ''}</summary><ol>{''.join(items)}</ol></details>")
        case_html = "<section><h2>What happened in individual cases</h2>" + "".join(blocks) + "</section>"
    viol = ex.condition_violations()
    viol_html = ""
    if viol:
        rows = "".join(f"<tr><td>{e(v['activity'])}</td><td>{v['without_conditions']}</td><td>{v['runs']}</td></tr>" for v in viol)
        viol_html = ("<section><h2>When the conditions did not hold</h2><p>Times a task ran although its "
                     "enabling conditions were not all true. These are worth a closer look.</p><table><tr><th>Task</th>"
                     f"<th>Runs without its conditions</th><th>All runs</th></tr>{rows}</table></section>")
    notes = ""
    if ex.warnings:
        notes = f"<section><h2>{T['notes']}</h2><ul>" + "".join(f"<li>{e(w)}</li>" for w in ex.warnings) + "</ul></section>"
    rules_html = ""
    if getattr(ex, "rule_rows", None):
        rr = "".join(f"<tr><td class='num'>{n}</td><td>{e(t)}</td><td>{e(task) if task else '—'}</td></tr>"
                     for n, t, task in ex.rule_rows)
        rules_html = (f"<section><h2>{T['rules']}</h2><p>{T['rules_p']}</p><table class='trace'><tr><th>#</th>"
                      f"<th>{T['rule']}</th><th>{T['rule_task']}</th></tr>{rr}</table></section>")
    trace_html = ""
    if getattr(ex, "trace", None):
        rows = "".join(f"<tr><td class='num'>{r.n}</td><td>{e(r.sentence)}</td><td>{e(r.reading)}</td></tr>" for r in ex.trace)
        trace_html = (f"<section><h2>{T['trace']}</h2><p>{T['trace_p']}</p><table class='trace'><tr><th>#</th>"
                      f"<th>{T['sentence']}</th><th>{T['reading']}</th></tr>{rows}</table></section>")
    title = e(ex.cfg["output"]["title"])
    source = e(getattr(ex, "model_source", ""))
    data = json.dumps({"xml": getattr(ex, "bpmn_xml", ""), "overlay": overlay}).replace("</", "<\\/")
    doc = f"""<!DOCTYPE html>
<html lang="{lang}" dir="{'rtl' if rtl else 'ltr'}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<link rel="stylesheet" href="{BPMN_JS}/assets/diagram-js.css">
<link rel="stylesheet" href="{BPMN_JS}/assets/bpmn-js.css">
<script src="{BPMN_JS}/bpmn-navigated-viewer.production.min.js"></script>
<style>
:root{{--ink:#1d2330;--muted:#5d6675;--line:#e3e6ec;--bg:#fafaf8;--act:#2f6fde;--cond:#2e7d43;--goal:#b0174f}}
*{{box-sizing:border-box}}body{{margin:0;font:16px/1.55 system-ui,-apple-system,Segoe UI,sans-serif;color:var(--ink);background:var(--bg)}}
main{{max-width:1320px;margin:0 auto;padding:32px 20px 64px}}h1{{font-size:28px;margin:0 0 4px}}
.sub{{color:var(--muted);margin:0 0 6px}}.src{{color:var(--muted);font-size:14px;margin:0 0 18px}}h2{{font-size:20px;margin:36px 0 12px}}
.bar{{display:flex;gap:18px;align-items:center;margin:0 0 8px;flex-wrap:wrap}}
.toggle{{display:inline-flex;gap:6px;align-items:center;font-size:14px;color:var(--muted);cursor:pointer}}
.bar button{{border:1px solid var(--line);background:#fff;border-radius:6px;padding:3px 10px;font:inherit;font-size:13px;cursor:pointer;color:var(--muted)}}
.work{{display:grid;grid-template-columns:minmax(0,1fr) 340px;gap:18px;align-items:start}}
@media (max-width:1000px){{.work{{grid-template-columns:1fr}}}}
#canvas{{height:520px;background:#fff;border:1px solid var(--line);border-radius:10px;overflow:hidden}}
#panel{{position:sticky;top:16px;min-height:520px;background:#fff;border:1px solid var(--line);border-radius:10px}}
#panel .empty{{padding:28px 22px;color:var(--muted)}}#panel .empty b{{display:block;color:var(--ink);font-size:17px;margin-bottom:6px}}
.tasks{{display:flex;flex-wrap:wrap;gap:6px;margin:12px 0 0;align-items:center}}.tasks>span{{color:var(--muted);font-size:14px;margin-right:4px}}
.chip{{border:1px solid var(--line);background:#fff;border-radius:999px;padding:4px 11px;cursor:pointer;font:inherit;font-size:14px;color:var(--ink)}}
.chip:hover{{border-color:#b9c0cc}}.chip.on{{background:var(--ink);color:#fff;border-color:var(--ink)}}
.dot{{display:inline-block;width:8px;height:8px;border-radius:50%;margin-inline-end:6px;background:#9aa3b2;vertical-align:1px}}
.dot.initiation{{background:#c2185b}}.dot.decision_point{{background:#d39a00}}.dot.closure{{background:#3c9a4e}}
.card{{padding:20px 22px}}.card[hidden]{{display:none}}
.card header{{display:flex;justify-content:space-between;align-items:baseline;gap:8px}}.card h3{{margin:0;font-size:19px}}
.expl{{margin:12px 0 14px;font-size:17px;line-height:1.6}}
.stage{{font-size:12px;padding:2px 8px;border-radius:999px;background:#eef1f6;color:var(--muted);white-space:nowrap}}
.stage.initiation{{background:#fde8f0;color:#9c1450}}.stage.decision_point{{background:#fff3d6;color:#8a5a00}}.stage.closure{{background:#e7f4ea;color:#26703a}}
.tags{{display:flex;gap:6px;flex-wrap:wrap;align-items:center}}.tag{{font-size:12px;border-radius:4px;padding:1px 7px;background:#f1f3f7}}
.tag.goal{{color:var(--goal)}}.tag.condition{{color:var(--cond)}}.tag.future{{color:var(--act)}}.runs{{font-size:12px;color:var(--muted);margin-left:auto}}
details{{margin-top:10px;font-size:14.5px;color:var(--muted)}}details ul{{padding-left:18px;margin:6px 0}}summary{{cursor:pointer}}
.case{{background:#fff;border:1px solid var(--line);border-radius:8px;padding:10px 14px;color:var(--ink)}}.case ol{{margin:8px 0}}
.warn{{color:#a33;font-size:14px;margin:2px 0 6px}}
table{{border-collapse:collapse;background:#fff}}td,th{{border:1px solid var(--line);padding:6px 12px;text-align:left}}
/* BPMN canvas */
.djs-element.bpmn-click{{cursor:pointer}}
.djs-element.bpmn-click:hover .djs-visual > rect,.djs-element.bpmn-click:hover .djs-visual > polygon{{stroke:#2f6fde !important}}
.djs-element.is-picked .djs-visual > rect{{fill:#e8f0fe !important;stroke:#2f6fde !important;stroke-width:3px !important}}
.djs-element.is-picked .djs-visual > polygon{{fill:#fff3d6 !important;stroke:#d39a00 !important;stroke-width:3px !important}}
.ov{{font:11px/1.3 system-ui,sans-serif;width:150px;pointer-events:none}}
.ov.when{{color:var(--cond);transform:translateY(-100%)}}.ov.goal{{color:var(--goal)}}
.ov span{{display:block;background:rgba(255,255,255,.92);padding:1px 3px;border-radius:3px}}
.fallback{{padding:24px;color:var(--muted)}}
.srcline{{font-size:13.5px;color:var(--muted);margin:10px 0 0;font-style:italic}}
table.trace{{width:100%;font-size:14.5px}}table.trace td{{vertical-align:top}}table.trace td.num{{color:var(--muted);width:32px}}
[dir=rtl] body,[dir=rtl] .card,[dir=rtl] td,[dir=rtl] th{{text-align:right}}[dir=rtl] .runs{{margin-left:0;margin-right:auto}}
[dir=rtl] body{{font-family:"Segoe UI","Tahoma","Noto Naskh Arabic","Noto Sans Arabic",system-ui,sans-serif}}
#canvas{{direction:ltr}}#canvas *:focus,#canvas:focus{{outline:none !important}}[dir=rtl] .ov{{direction:rtl;text-align:right}}
</style></head><body><main>
<h1>{title}</h1>
<p class="sub">{T['sub']}</p>
<p class="src">{source} · {T['from_text'] if getattr(ex, 'trace', None) else T['checked']}</p>
<div class="bar">
  <label class="toggle"><input type="checkbox" id="ann"> {T['ann']}</label>
  <button id="fit">{T['fit']}</button>
</div>
<div class="work">
  <div>
    <div id="canvas"></div>
    <div class="tasks"><span>{T['tasks']}</span>{''.join(chips)}</div>
  </div>
  <aside id="panel" aria-live="polite">
    <div class="empty"><b>{T['empty_b']}</b>{T['empty']}</div>
    {''.join(cards)}
  </aside>
</div>
{viol_html}{case_html}{rules_html}{trace_html}{notes}
</main>
<script>
const DATA={data};
let viewer=null, current=null, byName={{}};
function show(key){{
  const card=[...document.querySelectorAll('#panel .card')].find(c=>c.dataset.act===key);
  if(!card) return;
  document.querySelector('#panel .empty').hidden=true;
  document.querySelectorAll('#panel .card').forEach(c=>c.hidden=(c!==card));
  document.querySelectorAll('.chip').forEach(c=>c.classList.toggle('on',c.dataset.act===key));
  if(viewer){{
    const canvas=viewer.get('canvas');
    if(current) canvas.removeMarker(current,'is-picked');
    current=byName[key]||key;
    try{{ canvas.addMarker(current,'is-picked'); }}catch(e){{ current=null; }}
    annotations();
  }}
  if(window.innerWidth<=1000) document.getElementById('panel').scrollIntoView({{behavior:'smooth',block:'start'}});
}}
document.querySelectorAll('.chip').forEach(c=>c.onclick=()=>show(c.dataset.act));
const cardKeys=new Set([...document.querySelectorAll('#panel .card')].map(c=>c.dataset.act));
let ovIds=[], showAll=false;
function annotations(){{
  if(!viewer) return;
  const overlays=viewer.get('overlays'), reg=viewer.get('elementRegistry');
  ovIds.forEach(id=>overlays.remove(id)); ovIds=[];
  reg.filter(el=>/Task$/.test(el.type) && (showAll || el.id===current)).forEach(el=>{{
    const o=DATA.overlay[(el.businessObject.name||'').trim()]; if(!o) return;
    const w=el.width;
    if(o.when.length) ovIds.push(overlays.add(el.id,{{position:{{top:-4,left:(w-150)/2}},scale:true,
      html:'<div class="ov when">'+o.when.map(t=>'<span>✓ '+t.replace(/</g,'&lt;')+'</span>').join('')+'</div>'}}));
    if(o.goal) ovIds.push(overlays.add(el.id,{{position:{{top:el.height+4,left:(w-150)/2}},scale:true,
      html:'<div class="ov goal"><span>◎ '+o.goal.replace(/</g,'&lt;')+'</span></div>'}}));
  }});
}}
(async()=>{{
  try{{
    viewer=new BpmnJS({{container:'#canvas'}});
    await viewer.importXML(DATA.xml);
    const canvas=viewer.get('canvas'), reg=viewer.get('elementRegistry');
    canvas.zoom('fit-viewport','auto');
    reg.forEach(el=>{{
      const bo=el.businessObject||{{}}, nm=(bo.name||'').trim();
      if(/Task$/.test(el.type) && cardKeys.has(nm)){{ byName[nm]=el.id; canvas.addMarker(el.id,'bpmn-click'); }}
      if(/Gateway$/.test(el.type) && cardKeys.has(el.id)) canvas.addMarker(el.id,'bpmn-click');
    }});
    viewer.get('eventBus').on('element.click',ev=>{{
      const el=ev.element, nm=((el.businessObject||{{}}).name||'').trim();
      if(/Task$/.test(el.type) && cardKeys.has(nm)) show(nm);
      else if(/Gateway$/.test(el.type) && cardKeys.has(el.id)) show(el.id);
    }});
    document.getElementById('ann').onchange=e=>{{showAll=e.target.checked; annotations();}};
    document.getElementById('fit').onclick=()=>canvas.zoom('fit-viewport','auto');
  }}catch(err){{
    document.getElementById('canvas').innerHTML='<div class="fallback">The BPMN diagram needs an internet connection to load its viewer. You can still pick tasks from the list below, or open <b>explainable_process.bpmn</b> in any BPMN tool.</div>';
  }}
}})();
</script>
<footer dir="ltr" style="text-align:center;color:#8a94a6;font-size:12px;padding:10px 0 14px">{html.escape(credit_line())}</footer>
</body></html>"""
    with open(path, "w", encoding="utf-8") as f:
        f.write(doc)


def write_all(ex: Explainer, cases: dict) -> list[str]:
    from .errors import OutputError, ensure_output_dir
    out = ex.cfg["output"]
    ensure_output_dir(out["dir"])
    try:
        return _write_all(ex, cases, out)
    except PermissionError as e:
        raise OutputError(f"A result file could not be written (it may be open in another program):\n{e.filename}",
                          "Close the file (e.g. in your browser or editor) and run again.", e.filename) from e
    except OSError as e:
        raise OutputError(f"The results could not be written: {e.strerror or e}\n{getattr(e, 'filename', '')}",
                          "Check that the drive has free space and is still connected.") from e


def _write_all(ex: Explainer, cases: dict, out: dict) -> list[str]:
    written = []
    fmts = out["formats"]
    if "html" in fmts:
        p = os.path.join(out["dir"], "explainable_process.html"); write_html(ex, cases, p); written.append(p)
    if "bpmn" in fmts and getattr(ex, "bpmn_xml", None):
        p = os.path.join(out["dir"], "explainable_process.bpmn")
        with open(p, "w", encoding="utf-8") as f:
            f.write(ex.bpmn_xml)
        written.append(p)
    if "md" in fmts:
        p = os.path.join(out["dir"], "explainable_process.md"); write_markdown(ex, cases, p); written.append(p)
    if "json" in fmts:
        p = os.path.join(out["dir"], "explainable_process.json")
        with open(p, "w", encoding="utf-8") as f:
            json.dump({**to_dict(ex, cases), "generator": generator()}, f, indent=2, default=str)
        written.append(p)
    if "graphml" in fmts:
        p = os.path.join(out["dir"], "explainable_execution_graph.graphml"); write_graphml(ex, p); written.append(p)
    return written
