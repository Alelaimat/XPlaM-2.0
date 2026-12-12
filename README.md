# XPlaM 2.0

**Explainable process models from event logs and process documents.**

![Version](https://img.shields.io/badge/version-2.0.0-1f3a5f)
![Platform](https://img.shields.io/badge/platform-Windows%2010%2F11-1f3a5f)
![Python](https://img.shields.io/badge/python-3.10%2B-1f3a5f)
![Licence](https://img.shields.io/badge/licence-AGPL--3.0--or--later-1f3a5f)

XPlaM 2.0 turns operational data and written procedures into BPMN 2.0 process models in which every activity carries a machine-generated, human-readable explanation. Each explanation states **why** an activity is performed (its goal), **what must hold** before it can run (its conditions), and **what it enables** downstream (the next activity it makes possible).

XPlaM 2.0 ships as a Windows desktop application and a command-line interface (CLI) that share the same processing engine.

**Documentation:** the full user and technical manual, with screenshots, is in [docs/XPlaM-2.0-Documentation.pdf](docs/XPlaM-2.0-Documentation.pdf).

---

## Contents

- [Key capabilities](#key-capabilities)
- [System requirements](#system-requirements)
- [Installation](#installation)
- [Quick start](#quick-start)
- [Desktop application](#desktop-application)
- [Explanation model](#explanation-model)
- [Text to Explainable BPMN](#text-to-explainable-bpmn)
- [Command-line reference](#command-line-reference)
- [Supported inputs](#supported-inputs)
- [Outputs](#outputs)
- [Configuration reference](#configuration-reference)
- [Case diagnostics](#case-diagnostics)
- [Error handling](#error-handling)
- [Data, privacy and file locations](#data-privacy-and-file-locations)
- [Evaluation](#evaluation)
- [Example project](#example-project)
- [Project structure](#project-structure)
- [Citation](#citation)
- [Licence](#licence)

---

## Key capabilities

| Capability | Description |
|---|---|
| **Explainable process execution** | Builds an explainable process model from an event log, with an optional reference model, configuration and state-transition log. |
| **Process discovery** | Discovers BPMN models and Petri nets from event logs using the Inductive, Heuristics, Alpha or ILP Miner, with fitness reporting. |
| **Automatic knowledge mining** | Mines activity goals, preconditions and enabling relations directly from the process state recorded in the log. |
| **Document-to-model extraction** | Converts procedures written in English or Arabic (`.txt`, `.md`, `.docx`, `.pdf`) into explainable BPMN models, one per procedure. |
| **AI or rule-based reading** | Uses a configurable large language model (cloud or local) or a fully offline rule-based reader. Every AI-extracted step is verified against the source text. |
| **Interactive BPMN viewer** | Offline, clickable diagrams: select a task or gateway to read its explanation. |
| **Standards-based export** | BPMN 2.0, HTML, Markdown, JSON and GraphML. Explanations are embedded as BPMN `<documentation>` and open in Camunda Modeler, Signavio, Bizagi and bpmn.io. |
| **Case diagnostics** | Step-by-step case narratives with detection of precondition violations and control-flow deviations. |
| **Bilingual output** | Reports follow the language of the source document, with full right-to-left rendering for Arabic. |

---

## System requirements

| Component | Requirement |
|---|---|
| Operating system | Windows 10 or Windows 11 (64-bit) |
| Python | 3.10 or later (not required for the stand-alone build) |
| Network | Required for first-time installation and for cloud AI providers only. All other features run offline. |
| Optional | Ollama or LM Studio for fully local AI document reading |

---

## Installation

### Option A: Desktop application (from source)

1. Download the source code from https://github.com/Alelaimat/XPlaM-2.0 (**Code → Download ZIP**), or the latest release from https://github.com/Alelaimat/XPlaM-2.0/releases.
2. Install [Python 3.10 or later](https://www.python.org/downloads/windows/). During setup, select **Add python.exe to PATH**.
3. Extract the XPlaM package to a folder of your choice.
4. Double-click `Start XPlaM.bat`.

On first launch, the script creates an isolated virtual environment in `.venv\` and installs all dependencies. Subsequent launches start immediately.

### Option B: Stand-alone executable

Run `Build XPlaM.exe.bat`. The build produces `dist\XPlaM\XPlaM.exe`, which runs on any supported Windows PC without a Python installation. Distribute the complete `dist\XPlaM\` folder, not the executable alone.

### Option C: Command-line interface

```bash
pip install -e .
```

This installs two entry points:

| Command | Purpose |
|---|---|
| `xplam` | Launches the desktop application |
| `xplam-explain` | Runs the CLI (equivalent to `python -m xplam_explain`) |

---

## Quick start

**Desktop**

1. Start XPlaM and drag an event log (`.csv` or `.xes`) onto the **Workspace**.
2. Open **Actions**, select **Explaining Process Execution**, and click **Run**.
3. Open the generated report in **View** and click any task to read its explanation.

**Command line**

```bash
# Explain the bundled example
python -m xplam_explain examples/incident/config.yaml

# Explain a log without a model (the model is discovered automatically)
python -m xplam_explain --log my_log.csv

# Build explainable BPMN models from a procedure document
python -m xplam_explain --text procedure.pdf
```

---

## Desktop application

The interface is organised into three views.

| View | Function |
|---|---|
| **Workspace** | Manages resources: event logs, models, configurations, documents and reports. Add files with **Upload** or by drag and drop. Per-resource actions: view, run, rename, export, open containing folder, remove from workspace (the file is kept), and delete from disk. All actions are also available from the context menu. |
| **Actions** | Selects and runs a processing action. Panels: **Input**, **Actions** (with parameters), **Output** (shows the expected result before the run) and **Action information**. |
| **View** | Displays a resource. BPMN models and reports open in the interactive viewer; event logs open as tables; configurations and text files open in an editor with line numbers. Arabic text is rendered right-to-left. |

### Actions

| Action | Input | Output |
|---|---|---|
| **Explaining Process Execution** | Event log; optional model, configuration and state log | Explainable BPMN, HTML report, Markdown, JSON, GraphML |
| **Process Discovery** | Event log | BPMN model, Petri net, fitness metrics |
| **Configuration Template** | Event log | Editable YAML configuration pre-filled with mined goals and conditions |
| **Text to Explainable BPMN** | `.txt`, `.md`, `.docx` or `.pdf` (English or Arabic) | One explainable BPMN model per procedure, report, Markdown, JSON, procedure index |

Actions run in a separate worker process. The interface remains responsive during long runs, and a running action can be cancelled at any time with **Stop**.

### Application behaviour

- Output files are written to `Documents\XPlaM\Outputs`.
- The workspace starts empty in each session. To persist it, enable **Keep my resources in the workspace between sessions** in **Settings**.
- The interface uses a fixed light theme, independent of the Windows colour mode.

---

## Explanation model

XPlaM generates three complementary explanation types for each activity.

| Type | Question answered | Example |
|---|---|---|
| `goal` | Why is this activity performed? | *Log Ticket is done to register the incident so that it can be handled.* |
| `condition` | What must hold before it runs? | *Escalate Ticket is done because the issue has been confirmed as real and no known fix is available (this held in 100% of 388 executions).* |
| `future` | What does it enable? | *Isolate Cause is done because Apply Fix needs an identified root cause.* |

A future explanation follows the path *activity → condition → next activity*: an activity is justified by the downstream activity it unlocks, in the form **"T1 is done because T2 needs X"**, where X is the condition T1 produces.

### Process stages

Each activity is assigned to a stage, and each stage receives a default set of explanation types.

| Stage | Assigned to (default) | Default explanation types |
|---|---|---|
| `initiation` | Start activities | goal |
| `execution_core` | All other activities | condition |
| `decision_point` | Activities directly before an exclusive (XOR) split | condition, future |
| `closure` | End activities | condition |

Stage assignments and explanation types can be overridden globally or per activity in the configuration.

---

## Text to Explainable BPMN

This action converts written procedures, regulations and manuals into explainable BPMN models.

### Readers

| Reader | Description |
|---|---|
| `ai` | A large language model reads the document and returns its procedures as structured JSON. |
| `rules` | A deterministic, offline rule-based extractor. Every model element is traceable to its source sentence. |
| `auto` (default) | Uses the AI reader when a provider is configured, and falls back to the rule-based reader if the provider is unavailable. |

The reader used is recorded in every report.

### Extraction integrity

The language model is used for **reading only**. XPlaM:

1. requires every extracted step to quote its source sentence;
2. verifies each quotation against the document and flags any step it cannot locate;
3. validates the procedure structure; and
4. constructs the BPMN model and all explanations itself.

### Supported AI providers

Configure the provider in **Settings**: select the provider, enter the API key (not required for local models), choose a model (**List models** shows the available ones), then click **Test** and **Save**.

| Provider | Pricing | Notes |
|---|---|---|
| Anthropic | Paid, approx. a few US cents per document | Highest accuracy on Arabic regulatory text |
| Google Gemini (default) | Free tier available | Key from aistudio.google.com/apikey; low request-per-minute limits |
| Groq | Free tier available | Very low latency; small token limits (documents are split automatically) |
| OpenRouter (`openrouter/free`) | Free models available | Approx. 50 free requests per day without credits |
| Mistral | Free Experiment plan | Requests may be used for model training |
| Ollama / LM Studio | Free, runs locally | Fully offline and private; output quality depends on the local model and hardware |
| OpenAI or any OpenAI-compatible API | As charged by the provider | Specify endpoint, key and model |

**CLI configuration:** pass `--ai-provider` and `--ai-model`, and set the key in the matching environment variable: `ANTHROPIC_API_KEY`, `GEMINI_API_KEY`, `GROQ_API_KEY`, `OPENROUTER_API_KEY`, `MISTRAL_API_KEY` or `OPENAI_API_KEY`.

```bash
set GEMINI_API_KEY=your-key
python -m xplam_explain --text policy.pdf --reader ai --ai-provider gemini --ai-model gemini-3.8-flash
```

### Free-tier optimisation

- Header tables, legislation lists and form templates are excluded from requests.
- Long documents are split at procedure headings into chunks no larger than the configured **Characters per request**. If a provider rejects a request as too large, the chunk size is reduced automatically.
- Procedures that span two chunks are merged after extraction.
- Rate-limit responses are handled with automatic wait and retry.
- If a model does not support strict JSON output, XPlaM falls back to plain JSON and applies the same validation.

### Rule-based extraction patterns

| Text pattern (English / Arabic) | Model element |
|---|---|
| Action sentence: "the clerk **checks** the application" / «**يقوم** الموظف **بمراجعة** الطلب», «**يتم** إرسال…» | Task, with the actor recorded |
| **if … / otherwise …**, "if no …", "unless" / **إذا … / وإلا**، «في حال»، «إذا لم» | Exclusive gateway, with each branch labelled by its condition |
| **at the same time**, meanwhile, while / **في نفس الوقت**، بالتوازي، بينما | Parallel gateway |
| **in order to**, so that, to ensure, "to + verb" / **من أجل**، لكي، بهدف، لضمان، للتأكد | Task goal |
| **once**, after, when, as soon as / **بمجرد**، بعد، عند | Task condition |
| "the process starts when …" / «تبدأ العملية عندما …» | Start event |
| "the process ends" / «وتنتهي العملية» | End event |

### Long and structured documents

- **Structural elements:** headings, article numbers (Article / المادة), list markers, table cells and definitions are recognised and never converted into tasks.
- **Rules versus steps:** normative sentences such as "may / is entitled / is considered" or «يجوز… / يشترط… / يكون… / يعتبر…» are classified as rules. Each rule is attached to the step it governs and listed in the report's **Rules** section.
- **Multi-procedure documents:** each headed procedure becomes a separate model, listed in `procedures_index.html`. Sections that contain only definitions or rules are indexed but not modelled. Disable splitting with `--split one`.
- **Procedure manuals:** documents in procedure-card format (a titled procedure followed by a header table with procedure number, issue date, legislation, execution steps, responsibility and related forms) are recognised. Header tables, legislation lists, related-forms lists and forms appendices are excluded from the model.
- **Model simplification** (enabled by default): shortened task names, duplicate-step removal, elimination of empty decision paths, and flattening of single-path blocks. Disable with `--no-simplify`.

### PDF handling

- Lines broken mid-sentence by PDF layout are rejoined before reading.
- Words merged by PDF text extraction (for example «يقوممجلس») are separated.
- Form codes such as `SGS-06-02-F001` are excluded from task names.
- Scanned PDFs without a text layer require OCR before processing.

### Authoring guidelines

For best extraction quality, source documents should use one step per sentence, name the responsible actor, introduce decisions with "If" and alternatives with "Otherwise", and state the purpose of each step ("in order to …").

---

## Command-line reference

```text
python -m xplam_explain [CONFIG] [OPTIONS]
```

### General

| Option | Description |
|---|---|
| `CONFIG` | YAML configuration file. Optional when `--log` or `--text` is given. |
| `--out DIR` | Output folder (overrides `output.dir`). |
| `--tense {present,past}` | Tense of generated explanations. |
| `--case ID` | Produce a step-by-step narrative for this case. Repeatable. |
| `--quiet` | Suppress console output of explanations. |
| `--debug` | Show full technical details on failure. |

### Event log mode

| Option | Description |
|---|---|
| `--log FILE` | Event log (`.xes` or `.csv`). Without a model, the model is discovered. |
| `--model FILE` | Process model (`.bpmn`, `.pnml` or `.ptml`). |
| `--miner {inductive,heuristics,alpha,ilp}` | Discovery algorithm when no model is given. Default: `inductive`. |
| `--noise VALUE` | Inductive Miner noise threshold, 0–1. Default: `0.2`. Higher values hide infrequent paths. |

### Text mode

| Option | Description |
|---|---|
| `--text FILE` | Process document (`.txt`, `.md`, `.docx` or `.pdf`). |
| `--lang {auto,en,ar}` | Document language. Default: `auto`. |
| `--reader {auto,ai,rules}` | Reader selection. Default: `auto`. |
| `--ai-provider NAME` | `anthropic`, `gemini`, `groq`, `openrouter`, `mistral`, `ollama`, `lmstudio`, `openai` or `custom`. Default: as saved in Settings. |
| `--ai-model NAME` | Model identifier, for example `gemini-3.8-flash` or `openrouter/free`. |
| `--split {auto,one}` | One model per procedure (`auto`) or one model for the whole document. |
| `--no-simplify` | Keep the model exactly as extracted. |

### Examples

```bash
python -m xplam_explain examples/incident/config.yaml --case C0088
python -m xplam_explain examples/incident/config.yaml --tense past --out out_past
python -m xplam_explain --log my_log.xes --miner heuristics
python -m xplam_explain --log my_log.csv --noise 0.4
python -m xplam_explain --text procedure.docx --lang ar --reader rules
```

### Exit codes

| Code | Meaning |
|---|---|
| `0` | Success |
| `1` | Unexpected error (re-run with `--debug` for details) |
| `2` | Invalid input; the message includes the cause and a suggested fix |

---

## Supported inputs

| Input | Formats | Notes |
|---|---|---|
| Event log | `.xes`, `.csv` | Encoding and delimiter (comma, semicolon, tab) are detected automatically. Common column names such as "Case ID", "Activity" and "Complete Timestamp" are recognised. Additional columns are interpreted as the process state after each event. |
| Process model | `.bpmn`, `.pnml`, `.ptml` | Existing BPMN diagram layout is preserved; set `layout: auto` to re-layout. Models without layout are arranged automatically (no Graphviz required). |
| State-transition log | `.csv` | Columns `case_id, timestamp, attribute, value`. Merged by timestamp to reconstruct the state before each event. |
| Configuration | `.yaml` | See [Configuration reference](#configuration-reference). |
| Process document | `.txt`, `.md`, `.docx`, `.pdf` | English or Arabic. Text files in UTF-8, UTF-16 or Windows-1256. |

If no model is supplied, one is discovered from the log (`discover_model_with: inductive | heuristics | alpha | ilp`), tunable with `noise_threshold` (Inductive Miner) or `dependency_threshold` (Heuristics Miner).

---

## Outputs

| File | Content |
|---|---|
| `explainable_process.html` | Interactive report: BPMN diagram with labelled gateway branches and branch frequencies; click a task or gateway for its explanation. Includes condition violations and case narratives. |
| `explainable_process.bpmn` | BPMN 2.0 model. Each task carries its explanation as `<documentation>`; each branch carries its condition. |
| `explainable_process.md` | Explanations as Markdown, suitable for training material and documentation. |
| `explainable_process.json` | Complete machine-readable output: all three explanation types per activity and the full graph. |
| `explainable_execution_graph.graphml` | Explainable execution graph G = (V, E, λ) for Gephi, yEd or NetworkX. |
| `procedures_index.html` | Text mode only: index of the procedures found in the document. |
| `document.json` | Text mode only: extraction metadata (provider, model, prompt version, token usage, cost, request IDs). |

---

## Configuration reference

Only `log` is required. Any setting that is not specified is mined from the log:

- **Conditions:** state values that consistently hold immediately before an activity. Values produced by the preceding activity are ranked first.
- **Goals:** state changes that an activity reliably causes.
- **Enabling relations:** recorded when an activity makes the next activity's condition true.

| Key | Description |
|---|---|
| `log` | Path to the event log (required). |
| `model` | Path to the process model. Omit to discover one. |
| `discover_model_with` | `inductive`, `heuristics`, `alpha` or `ilp`. |
| `strategies` | Explanation types per stage (`initiation`, `execution_core`, `decision_point`, `closure`). |
| `stages` | Manual stage assignment, overriding automatic detection. |
| `activities.<name>.goal` | Goal text for an activity. |
| `activities.<name>.conditions` | Conditions for an activity. |
| `activities.<name>.strategies` | Explanation types for one activity, overriding its stage. |
| `conditions.<id>.text` | Wording used after "because". |
| `conditions.<id>.needs` | Wording used after "T2 needs …". |
| `conditions.<id>.not_text` | Wording used in violation warnings. |
| `conditions.<id>.check` | Expression over state columns, e.g. `root_cause == 'identified'` or `ticket_status in ['resolved','delegated']`. |
| `combine` | Combine an activity's explanations into one paragraph, or list them separately. |
| `evidence` | Show or hide support statistics, e.g. "(this held in 97% of 612 executions)". |
| `future_depth` | Number of steps ahead considered by future explanations. |
| `tense` | `present` or `past`. |
| `max_conditions` | Maximum number of conditions per explanation. |
| `min_support`, `min_lift` | Thresholds for condition and goal mining. |
| `templates` | Custom sentence templates, e.g. `needs_clause: "{next} requires {needs}"`. |
| `layout` | `auto` to re-layout a model that already has a diagram. |
| `cases` | Case IDs to narrate. |
| `output.dir` | Output folder. |

A fully commented configuration is provided in `examples/incident/config.yaml`.

---

## Case diagnostics

For each case listed under `cases` or passed with `--case`, XPlaM produces a step-by-step narrative in the past tense and flags two classes of fault:

| Fault class | Example |
|---|---|
| **Precondition violation** | *Apply Fix was done although the root cause had not been identified yet.* |
| **Control-flow deviation** | *Apply Fix came right after Verify Issue, which the process model does not allow.* |

---

## Error handling

Every error message states what happened and how to resolve it. Technical details are shown only on request (`--debug` on the CLI).

| Area | Behaviour |
|---|---|
| Input files | Checked before processing for existence, readability, content and supported type. |
| Event logs | Events with a missing case, activity or timestamp are skipped and counted in the report. If no timestamp can be parsed, the message shows a sample value. |
| Configuration | YAML syntax errors report line and column. Invalid settings report the setting name and the allowed values. |
| Process models | Separate diagnostics for malformed XML, wrong file type, models without named tasks, and task names that do not match the log. If a non-default discovery algorithm fails, XPlaM falls back to the Inductive Miner and records this in the report. |
| Documents | Corrupt `.docx` files are reported. Unreadable sentences are skipped and logged in the extraction trace. |
| Outputs | Write access is verified before processing. Files locked by another program are reported by name. Writes are atomic: a failed save never leaves a partial file. |
| Desktop application | Actions run in an isolated process, so crashes, out-of-memory conditions and cancellation do not affect the main window. Unexpected errors are shown in a dialog. A corrupt workspace list is set aside and the application starts with an empty workspace; user files are never modified. |

---

## Data, privacy and file locations

| Location | Content |
|---|---|
| `Documents\XPlaM\Outputs` | Action outputs |
| `%LOCALAPPDATA%\XPlaM\settings.json` | Settings, including API keys (stored locally only) |
| `%LOCALAPPDATA%\XPlaM\workspace.json` | Saved workspace (only when persistence is enabled) |
| `%LOCALAPPDATA%\XPlaM\ai_cache` | Cached AI readings |
| `%LOCALAPPDATA%\XPlaM\xplam.log` | Application log |

**Privacy:** cloud AI providers receive the text of the documents they process. For confidential material, use a local model (Ollama or LM Studio) or the rule-based reader. Event-log processing never leaves the local machine.

**Reproducibility:** each AI reading is cached, so re-processing a document returns the identical result without a new request. Provider, model, prompt version, token usage, cost and request IDs are recorded in `document.json`.

---

## Evaluation

`tools/evaluate_pet.py` benchmarks the English rule-based extractor against the PET dataset (Bellan et al., 2022; MIT licence; Hugging Face: `patriziobellan/PET`). It reports activity precision, recall and F1, and gateway error. No comparable annotated Arabic dataset is currently available; the Arabic extraction rules were developed and validated on curated examples and real institutional procedure documents.

---

## Example project

`examples/incident/` contains an IT incident-management process:

| File | Content |
|---|---|
| `make_example.py` | Generates the BPMN and PNML models and a 1,000-case event log (CSV and XES), of which approx. 4% of cases contain deliberate faults. |
| `config.yaml` | Fully commented configuration. |
| `incident_model.bpmn`, `incident_model.pnml` | Reference process models. |
| `incident_log.csv`, `incident_log.xes` | Event log with process-state columns. |

`examples/text/` contains sample procedure descriptions in English and Arabic.

---

## Project structure

```text
XPlaM/
├── xplam_app/            Desktop application (PySide6): views, actions, settings, workspace
├── xplam_explain/        Processing engine and CLI: log and model loading, mining,
│                         explanation generation, text extraction, AI reader, reports
├── tools/                Evaluation scripts
├── docs/                 User and technical documentation (PDF)
├── examples/             Example logs, models, configurations and documents
├── licenses/             Full licence texts of third-party components
├── Start XPlaM.bat       Launch the desktop application from source
├── Build XPlaM.exe.bat   Build the stand-alone Windows executable
├── pyproject.toml        Package metadata
├── CITATION.cff          Software citation metadata
├── REFERENCES.bib        BibTeX entries for the underlying publications
├── THIRD_PARTY_NOTICES.md
└── LICENSE
```

---

## Citation

If you use XPlaM 2.0 in research, please cite the following publications. BibTeX entries are provided in `REFERENCES.bib` and in the application (**About ⓘ → Copy BibTeX**). Software citation metadata is provided in `CITATION.cff`.

1. Alelaimat, A., Ghose, A. and Dam, H.K. (2023). *XPlaM: A toolkit for automating the acquisition of BDI agent-based Digital Twins of organizations.* Computers in Industry, 145, 103805. Elsevier.
2. Alelaimat, A., Ghose, A. and Dam, H.K. (2023). *Mining and validating belief-based agent explanations.* International Workshop on Explainable, Transparent Autonomous Agents and Multi-Agent Systems (EXTRAAMAS), pp. 3–17. Springer.
3. Alelaimat, A., Hussein, F. and Aljaafreh, A. (2025). *Explainable Execution of Socio-Technical Processes.* 2025 IEEE International Conference on E-Business Engineering (ICEBE), pp. 138–143. IEEE.

---

## Licence

Copyright © 2026 Ahmad Alelaimat.

Source code: https://github.com/Alelaimat/XPlaM-2.0

XPlaM 2.0 is free software: you can redistribute it and/or modify it under the terms of the [GNU Affero General Public License v3.0 or later](LICENSE) (AGPL-3.0-or-later).

XPlaM 2.0 is distributed WITHOUT ANY WARRANTY; without even the implied warranty of MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the `LICENSE` file for details.

XPlaM 2.0 includes third-party components under their own licences, including pm4py (AGPL-3.0), PySide6/Qt (LGPL-3.0) and bpmn-js (bpmn.io licence). See `THIRD_PARTY_NOTICES.md` for the complete list.
