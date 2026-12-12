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
"""AI reader: a language model reads a process description and returns its procedures as structured JSON.

The AI only *reads*. Everything it returns is checked here (every step must quote a sentence
that really is in the document, ids must be used once, decisions must have branches), and
the explainable model, the BPMN file and the explanations are then built by XPlaM itself,
exactly as for the rule-based reader. Results are cached, so a document is sent only once.

Providers: the Anthropic Messages API (JSON schema in `output_config.format`) and any
OpenAI-compatible chat-completions API (Google Gemini, Groq, OpenRouter, Mistral, OpenAI, and
local servers such as Ollama or LM Studio). For OpenAI-compatible APIs the exact schema is asked
for first (`response_format: json_schema`); if a provider or model does not accept it, XPlaM falls
back to JSON mode and then to plain instructions, and checks the answer itself either way.
"""
from __future__ import annotations

import hashlib
import json
import os
import random
import re
import time
import urllib.error
import urllib.request

from .errors import AIError

API_URL = os.environ.get("XPLAM_AI_URL", "https://api.anthropic.com/v1/messages")   # override for testing
API_VERSION = "2026-10-21"
DEFAULT_MODEL = "claude-sonnet-5-5"
MODELS = {
    "claude-sonnet-5-5": "Claude Sonnet 5.5 (recommended: fast and accurate)",
    "claude-opus-5-5": "Claude Opus 5.5 (most careful, about 2x the cost)",
    "claude-haiku-5-5": "Claude Haiku 5.5 (cheapest, for simple texts)",
}
# USD per million tokens (input, output), for the cost note in the report
PRICES = {"claude-sonnet-5-5": (2.0, 10.0), "claude-opus-5-5": (4.0, 20.0), "claude-haiku-5-5": (0.10, 0.50)}
PROMPT_VERSION = "2"
MAX_CHARS = 600_000

_STR = {"type": "string"}
SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["document_title", "language", "procedures", "not_modelled"],
    "properties": {
        "document_title": _STR,
        "language": {"type": "string", "enum": ["ar", "en"]},
        "procedures": {"type": "array", "items": {
            "type": "object", "additionalProperties": False,
            "required": ["title", "start_event", "steps", "main", "rules"],
            "properties": {
                "title": _STR,
                "start_event": _STR,
                "steps": {"type": "array", "items": {
                    "type": "object", "additionalProperties": False,
                    "required": ["id", "kind", "name", "actor", "goal", "condition", "source", "branches"],
                    "properties": {
                        "id": _STR,
                        "kind": {"type": "string", "enum": ["task", "decision", "parallel"]},
                        "name": _STR, "actor": _STR, "goal": _STR, "condition": _STR, "source": _STR,
                        "branches": {"type": "array", "items": {
                            "type": "object", "additionalProperties": False,
                            "required": ["condition", "steps", "ends_process"],
                            "properties": {"condition": _STR,
                                           "steps": {"type": "array", "items": _STR},
                                           "ends_process": {"type": "boolean"}}}},
                    }}},
                "main": {"type": "array", "items": _STR},
                "rules": {"type": "array", "items": {
                    "type": "object", "additionalProperties": False, "required": ["text", "applies_to"],
                    "properties": {"text": _STR, "applies_to": _STR}}},
            }}},
        "not_modelled": {"type": "array", "items": {
            "type": "object", "additionalProperties": False, "required": ["title", "reason"],
            "properties": {"title": _STR, "reason": _STR}}},
    },
}

SYSTEM = """You are a business-process analyst. You read a process description (a procedure, policy, \
manual or regulation, in Arabic or English) and return the procedures it describes as structured data \
for an explainable BPMN model. Follow these rules exactly.

PROCEDURES
- A document may describe several procedures (for example procedure cards titled «إجراء …» / "Procedure …"). \
Return one procedure per real procedure, in document order, with its title as written.
- Do not model introductions, definitions, objectives, scope, legislation lists, header tables (procedure \
number, issue date, number of pages, approval), "responsibility" lines, lists of related forms, or form \
templates. List such sections under not_modelled with a short reason.
- A text that describes a single process is one procedure.

STEPS
- A task is an action someone performs. Name it with a short label of at most 6 words, in the language of \
the document: in Arabic use a verbal noun phrase (e.g. «مراجعة الطلب», «إدخال قرار المجلس»), in English a \
verb–object phrase (e.g. "Review request"). No form codes, article numbers, screen paths or menu paths in \
names.
- actor: who performs the task. Use ONE consistent name per role within a procedure: if the text calls the \
same person «المشرف» and «المشرف المقترح» and «مشرف الطالب», pick one name and use it everywhere. Keep \
"or his deputy" style qualifiers out of the name. For a passive sentence with no performer, use the most \
likely role only if the text makes it clear; otherwise leave it empty.
- goal: the purpose of the task if the text states one, written as a purpose phrase with its marker \
(Arabic: «من أجل …» / «لـ…» / «بهدف …»; English: "in order to …" / "so that …"). Otherwise "".
- condition: what must hold before the task if the text states it, written as a clause with its marker \
(Arabic: «بعد …» / «عند …» / «في حال …»; English, without "because": e.g. "the payment has been \
received"). Otherwise "".
- source: copy the sentence (or the numbered item) of the document that this step comes from, exactly as \
written, without changing letters. For a decision, copy the sentence that states the alternatives.
- Do not invent steps. Merge two numbered items into one task only if they are clearly the same action. Keep \
two actions in one sentence as two tasks when different things are done (e.g. «طباعة القرار» and \
«التوقيع عليه» may stay one task if they are done together by the same person).

DECISIONS AND PARALLEL WORK
- Use kind "decision" when the text states alternatives: if/otherwise, approve/reject, accept/refuse \
(«موافقة أو رفض», «بالموافقة أو عدم الموافقة»). name = the question in a few words (e.g. «هل وافق المجلس؟»). \
Each branch has a condition (e.g. «الموافقة» / «عدم الموافقة»), the ids of its steps in order, and \
ends_process = true if the process stops on that branch. If later steps clearly happen only after \
approval (e.g. «يرسل قرار الموافقة …»), put them in the approval branch, and give the rejection branch no \
steps unless the text names some; set its ends_process = true only if nothing else is said to happen.
- Do not create a decision for an approval or recommendation that is only passed on to the next role \
without alternative paths in the text.
- Use kind "parallel" only when the text says steps happen at the same time or in any order.
- Decision and parallel steps have actor/goal/condition = "" unless stated; tasks have branches = [].

STRUCTURE
- Give every step a unique id (S1, S2, …). main lists the ids of the top-level steps in execution order. \
Every id must appear exactly once: either in main or in one branch.
- start_event: what triggers the procedure if the text says so (e.g. «رغبة الطالب في تعيين مشرف»); else "".

RULES
- Sentences that state permissions, eligibility, requirements, deadlines or definitions («يجوز», «يشترط», \
«يمكن لـ… أن», «يسمح», "may", "must have", "is entitled") are rules, not steps. Copy each rule text exactly \
and set applies_to to the id of the task it governs (usually the first task it constrains), or "" if it \
governs the whole procedure.

Write all names, actors, goals, conditions and questions in the language of the document."""


# --------------------------------------------------------------------------- providers
# kind "anthropic" uses the Anthropic Messages API; kind "openai" uses POST {base}/chat/completions.
PROVIDERS = {
    "anthropic": {"label": "Anthropic (paid, most accurate)", "kind": "anthropic",
                  "base": "https://api.anthropic.com/v1", "needs_key": True, "max_chars": 600_000,
                  "models": list(MODELS), "key_url": "https://platform.claude.com",
                  "note": "Paid per use (a few US cents per document). Best quality on Arabic regulations."},
    "gemini": {"label": "Google Gemini (free tier)", "kind": "openai",
               "base": "https://generativelanguage.googleapis.com/v1beta/openai", "needs_key": True,
               "max_chars": 200_000, "models": ["gemini-3.8-flash", "gemini-3.6-flash"],
               "key_url": "https://aistudio.google.com/apikey",
               "note": "Free API key from Google AI Studio, no card needed. Only a few requests per minute. "
                       "Check Google's terms on how free-tier data is used."},
    "groq": {"label": "Groq (free tier)", "kind": "openai", "base": "https://api.groq.com/openai/v1",
             "needs_key": True, "max_chars": 5_000, "models": ["openai/gpt-oss-120b", "openai/gpt-oss-20b"],
             "key_url": "https://console.groq.com/keys",
             "note": "Free, no card needed, very fast, but only a few thousand tokens per minute: long documents "
                     "are sent in small parts, with pauses between them."},
    "openrouter": {"label": "OpenRouter free models", "kind": "openai", "base": "https://openrouter.ai/api/v1",
                   "needs_key": True, "max_chars": 60_000, "models": ["openrouter/free"],
                   "key_url": "https://openrouter.ai/keys",
                   "note": "'openrouter/free' picks a free model for each request (results can vary between runs). "
                           "About 50 free requests per day without credits."},
    "mistral": {"label": "Mistral (free Experiment plan)", "kind": "openai", "base": "https://api.mistral.ai/v1",
                "needs_key": True, "max_chars": 60_000, "models": ["mistral-medium-latest", "mistral-large-latest"],
                "key_url": "https://console.mistral.ai",
                "note": "Free Experiment plan: requests may be used to train Mistral's models."},
    "ollama": {"label": "Ollama on this PC (free, private, offline)", "kind": "openai",
               "base": "http://localhost:11434/v1", "needs_key": False, "max_chars": 8_000, "models": [],
               "key_url": "https://ollama.com/download",
               "note": "Runs on your own PC: nothing leaves it. Install Ollama, run 'ollama pull <model>', and keep "
                       "it running. Needs a strong PC; small models give weaker results. Raise Ollama's context "
                       "length (OLLAMA_CONTEXT_LENGTH) for longer parts."},
    "lmstudio": {"label": "LM Studio on this PC (free, private, offline)", "kind": "openai",
                 "base": "http://localhost:1234/v1", "needs_key": False, "max_chars": 8_000, "models": [],
                 "key_url": "https://lmstudio.ai",
                 "note": "Runs on your own PC: nothing leaves it. Load a model and start the local server in LM Studio."},
    "openai": {"label": "OpenAI (paid)", "kind": "openai", "base": "https://api.openai.com/v1", "needs_key": True,
               "max_chars": 200_000, "models": [], "key_url": "https://platform.openai.com/api-keys",
               "note": "Paid per use. Use 'List models' to see the models of your account."},
    "custom": {"label": "Other OpenAI-compatible API", "kind": "openai", "base": "", "needs_key": False,
               "max_chars": 20_000, "models": [], "key_url": "",
               "note": "Any service with an OpenAI-compatible /chat/completions endpoint."},
}
DEFAULT_PROVIDER = "gemini"


def _appdata() -> str:
    base = os.environ.get("LOCALAPPDATA") or os.path.join(os.path.expanduser("~"), ".local", "share")
    return os.path.join(base, "XPlaM")


def settings_path() -> str:
    return os.path.join(_appdata(), "settings.json")


def load_settings() -> dict:
    try:
        with open(settings_path(), encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def save_settings(values: dict) -> None:
    data = load_settings()
    data.update(values)
    os.makedirs(_appdata(), exist_ok=True)
    tmp = settings_path() + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
    os.replace(tmp, settings_path())


def provider_settings(provider: str, s: dict | None = None) -> dict:
    """Saved key, model, address and part size of one provider (with the preset's defaults)."""
    s = load_settings() if s is None else s
    pre = PROVIDERS.get(provider) or PROVIDERS["custom"]
    saved = (s.get("providers") or {}).get(provider) or {}
    key = saved.get("key", "")
    if provider == "anthropic" and not key:
        key = s.get("anthropic_api_key", "")              # settings saved by the first version
    model = saved.get("model") or (s.get("ai_model") if provider == "anthropic" else "") or \
        (pre["models"][0] if pre["models"] else "")
    return {"key": key, "model": model, "base": saved.get("base") or pre["base"],
            "max_chars": int(saved.get("max_chars") or pre["max_chars"])}


def resolve(provider: str | None = None, model: str | None = None, key: str | None = None) -> dict:
    """Everything needed to call the chosen provider: the explicit values, else the saved settings, else defaults.
    The ANTHROPIC_API_KEY / OPENAI_API_KEY / XPLAM_AI_KEY environment variables are used when no key is saved."""
    s = load_settings()
    provider = provider or s.get("ai_provider") or DEFAULT_PROVIDER
    if provider not in PROVIDERS:
        raise AIError(f"Unknown AI provider '{provider}'.", "Choose one of: " + ", ".join(PROVIDERS))
    pre, ps = PROVIDERS[provider], provider_settings(provider, s)
    env = {"anthropic": "ANTHROPIC_API_KEY", "gemini": "GEMINI_API_KEY", "groq": "GROQ_API_KEY",
           "openrouter": "OPENROUTER_API_KEY", "mistral": "MISTRAL_API_KEY", "openai": "OPENAI_API_KEY"}.get(provider)
    k = (key or (os.environ.get(env) if env else "") or ps["key"] or os.environ.get("XPLAM_AI_KEY") or "").strip()
    return {"provider": provider, "kind": pre["kind"], "label": pre["label"], "base": ps["base"].rstrip("/"),
            "key": k, "model": (model or ps["model"] or "").strip(), "needs_key": pre["needs_key"],
            "max_chars": ps["max_chars"], "key_url": pre["key_url"]}


def api_key(explicit: str | None = None, provider: str | None = None) -> str:
    """The API key of the chosen provider ('' if none). Local providers need none: they return 'local'."""
    try:
        c = resolve(provider, None, explicit)
    except AIError:
        return ""
    return c["key"] or ("" if c["needs_key"] else "local")


def _cache_file(conf: dict, text: str) -> str:
    h = hashlib.sha256(f"{PROMPT_VERSION}\n{conf['provider']}\n{conf['base']}\n{conf['model']}\n{text}"
                       .encode("utf-8")).hexdigest()[:32]
    return os.path.join(_appdata(), "ai_cache", h + ".json")


# --------------------------------------------------------------------------- requests
def _post_json(url: str, body: dict, headers: dict, timeout: float) -> tuple[dict, dict]:
    req = urllib.request.Request(url, data=json.dumps(body, ensure_ascii=False).encode("utf-8"), method="POST",
                                 headers={"content-type": "application/json", **headers})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8")), dict(r.headers)


def _get_json(url: str, headers: dict, timeout: float = 30) -> dict:
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def _post(body: dict, key: str, timeout: float) -> tuple[dict, str]:
    """Claude Messages API call (kept for the key test)."""
    resp, hdr = _post_json(API_URL, body, {"x-api-key": key, "anthropic-version": API_VERSION}, timeout)
    return resp, hdr.get("request-id", "") or hdr.get("Request-Id", "")


class TooLarge(AIError):
    """The request is larger than the provider accepts (the document part should be made smaller)."""


def _error_payload(e: urllib.error.HTTPError) -> tuple[str, str, str]:
    try:
        raw = e.read().decode("utf-8", "replace")
    except Exception:  # noqa: BLE001
        raw = ""
    try:
        payload = json.loads(raw)
    except ValueError:
        payload = {}
    if isinstance(payload, list) and payload:
        payload = payload[0]
    err = payload.get("error") if isinstance(payload, dict) else None
    if isinstance(err, dict):
        msg, kind = str(err.get("message") or ""), str(err.get("type") or err.get("status") or err.get("code") or "")
    else:
        msg, kind = str(err or (payload.get("message") if isinstance(payload, dict) else "") or raw[:300]), ""
    rid = (payload.get("request_id") if isinstance(payload, dict) else "") or e.headers.get("request-id", "") \
        or e.headers.get("x-request-id", "")
    return msg.strip() or str(e.reason or ""), kind, rid


def _http_error(e: urllib.error.HTTPError, conf: dict | None = None) -> tuple[AIError, bool, float]:
    """(error to show, retry?, seconds to wait) for an HTTP error from any provider."""
    conf = conf or {"label": "The AI service", "key_url": "", "kind": "anthropic"}
    name = conf.get("label", "The AI service")
    msg, kind, rid = _error_payload(e)
    ref = f"\n(request id: {rid})" if rid else ""
    detail = f"\n{msg}" if msg else ""
    should = e.headers.get("x-should-retry")
    try:
        wait = float(e.headers.get("retry-after") or 0)
    except ValueError:
        wait = 0.0
    low, code = msg.lower(), e.code
    too_big = any(w in low for w in ("too large", "context length", "context_length", "maximum context",
                                     "too many tokens", "reduce the length", "request too large", "prompt is too long",
                                     "exceeds the context", "input is too long", "token limit"))
    if code == 413 or (code in (400, 429) and too_big and "per day" not in low):
        return TooLarge(f"The request is too large for {name}.{detail}{ref}",
                        "XPlaM splits the document into smaller parts automatically; if this keeps happening, lower "
                        "'Characters per request' in Settings."), False, 0
    if code == 401:
        return AIError(f"The API key was not accepted by {name}.{detail}{ref}",
                       f"Check the key in Settings ⚙, or create a new one at {conf.get('key_url') or 'the provider'}."), \
            False, 0
    if code == 402:
        return AIError(f"{name} reports a billing problem (no credit left).{detail}{ref}",
                       "Add credit with the provider, or choose a free provider in Settings ⚙."), False, 0
    if code == 403:
        return AIError(f"This API key may not use this model or service.{detail}{ref}",
                       "Check the key's permissions, or choose another model in Settings ⚙."), False, 0
    if code == 404:
        return AIError(f"The model '{conf.get('model', '')}' or the API address was not found.{detail}{ref}",
                       "Use 'List models' in Settings ⚙ to pick a model name that exists, and check the address."), \
            False, 0
    if code == 429:
        daily = any(w in low for w in ("per day", "daily", "quota", "rpd", "free-models-per-day", "exhausted"))
        return AIError(f"{name}: the {'daily ' if daily else ''}limit of requests or tokens was reached.{detail}{ref}",
                       ("The free quota resets daily; try again tomorrow, or choose another provider in Settings ⚙."
                        if daily else "Wait a minute and run it again, or choose another provider in Settings ⚙.")), \
            (should != "false" and not daily), min(max(wait, 5.0), 65.0)
    if code in (400, 422):
        if any(w in low for w in ("credit", "billing", "spend limit", "insufficient")):
            return AIError(f"{name}: no credit left or a spend limit was reached.{detail}{ref}",
                           "Add credit, raise the limit, or choose a free provider in Settings ⚙."), False, 0
        return AIError(f"{name} did not accept the request.{detail}{ref}",
                       "Try another model in Settings ⚙. If this keeps happening, use the rule-based reader."), False, 0
    if code in (500, 502, 503, 504, 529) or kind in ("api_error", "overloaded_error", "timeout_error", "UNAVAILABLE"):
        return AIError(f"{name} is busy or had a temporary problem ({code}).{detail}{ref}",
                       "Try again in a few minutes. Meanwhile the rule-based reader can be used."), should != "false", wait
    return AIError(f"{name} returned an error ({code}).{detail}{ref}",
                   "Try again later, or use the rule-based reader."), False, 0


def _unreachable(conf: dict, e: BaseException) -> AIError:
    reason = getattr(e, "reason", e)
    if conf["base"].startswith(("http://localhost", "http://127.0.0.1")):
        app = "Ollama" if conf["provider"] == "ollama" else "LM Studio" if conf["provider"] == "lmstudio" else "the local server"
        how = {"ollama": "Start Ollama (it runs in the background after installation)",
               "lmstudio": "Open LM Studio, load a model and start its local server"}.get(conf["provider"], f"Start {app}")
        return AIError(f"{app} is not answering at {conf['base']} ({reason}).", f"{how}, then try again.")
    return AIError(f"Could not reach {conf['label']} ({reason}).",
                   "Check the internet connection (and proxy settings), then try again. "
                   "Without internet, use the rule-based reader or a local model.")


def _schema_text() -> str:
    return ("Answer with ONE JSON object only (no text before or after it, no code fences) that follows this JSON "
            "schema exactly:\n" + json.dumps(SCHEMA, ensure_ascii=False))


def _extract_json(text: str):
    """The JSON object in a model's answer (tolerates <think> blocks, code fences and text around it)."""
    t = re.sub(r"<think>.*?</think>", "", text or "", flags=re.S).strip()
    t = re.sub(r"^```(?:json)?\s*|\s*```$", "", t.strip(), flags=re.I)
    try:
        return json.loads(t)
    except ValueError:
        pass
    i, j = t.find("{"), t.rfind("}")
    if i >= 0 and j > i:
        try:
            return json.loads(t[i:j + 1])
        except ValueError:
            return None
    return None


def _call_once(conf: dict, user: str, timeout: float, mode: str) -> tuple[dict, dict, str]:
    """One request. Returns (parsed answer, usage, request id). mode: schema | json | plain."""
    if conf["kind"] == "anthropic":
        url = os.environ.get("XPLAM_AI_URL") or conf["base"] + "/messages"
        body = {"model": conf["model"], "max_tokens": 64000, "system": SYSTEM,
                "messages": [{"role": "user", "content": user}],
                "output_config": {"format": {"type": "json_schema", "schema": SCHEMA}}}
        resp, hdr = _post_json(url, body, {"x-api-key": conf["key"], "anthropic-version": API_VERSION}, timeout)
        rid = hdr.get("request-id", "") or hdr.get("Request-Id", "")
        if resp.get("stop_reason") == "refusal":
            raise AIError("The model declined to read this document.", "Use the rule-based reader for this document.")
        if resp.get("stop_reason") == "max_tokens":
            raise TooLarge("The answer was cut off (the document part is too long for one answer).",
                           "XPlaM will split it into smaller parts.")
        text = "".join(b.get("text", "") for b in resp.get("content", []) if b.get("type") == "text")
        u = resp.get("usage") or {}
        usage = {"input_tokens": int(u.get("input_tokens") or 0), "output_tokens": int(u.get("output_tokens") or 0),
                 "model": resp.get("model", conf["model"])}
    else:
        url = os.environ.get("XPLAM_AI_URL") or conf["base"] + "/chat/completions"
        system = SYSTEM if mode == "schema" else SYSTEM + "\n\n" + _schema_text()
        body = {"model": conf["model"], "temperature": 0,
                "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}
        if mode == "schema":
            body["response_format"] = {"type": "json_schema",
                                       "json_schema": {"name": "procedures", "strict": True, "schema": SCHEMA}}
        elif mode == "json":
            body["response_format"] = {"type": "json_object"}
        headers = {"Authorization": f"Bearer {conf['key']}"} if conf["key"] and conf["key"] != "local" else {}
        if conf["provider"] == "openrouter":
            headers.update({"HTTP-Referer": "https://github.com/xplam", "X-Title": "XPlaM 2.0"})
        resp, hdr = _post_json(url, body, headers, timeout)
        rid = hdr.get("x-request-id", "") or hdr.get("X-Request-Id", "") or str(resp.get("id", ""))
        if isinstance(resp.get("error"), dict):        # some gateways answer 200 with an error object
            raise AIError(f"{conf['label']}: {resp['error'].get('message', 'error')}", "Try again or choose another model.")
        choices = resp.get("choices") or []
        if not choices:
            raise AIError(f"{conf['label']} gave an empty answer.", "Try again, or choose another model.")
        ch = choices[0]
        msg = ch.get("message") or {}
        text = msg.get("content") or ""
        if isinstance(text, list):                     # content parts
            text = "".join(p.get("text", "") for p in text if isinstance(p, dict))
        if msg.get("refusal"):
            raise AIError("The model declined to read this document.", "Use another model or the rule-based reader.")
        if ch.get("finish_reason") == "length":
            raise TooLarge("The answer was cut off (the document part is too long for one answer).",
                           "XPlaM will split it into smaller parts.")
        u = resp.get("usage") or {}
        usage = {"input_tokens": int(u.get("prompt_tokens") or 0), "output_tokens": int(u.get("completion_tokens") or 0),
                 "model": resp.get("model", conf["model"])}
    data = _extract_json(text)
    if not isinstance(data, dict) or not isinstance(data.get("procedures"), list):
        raise _BadAnswer(f"The answer of {conf['label']} ({conf['model']}) was not valid JSON in the expected shape."
                         + (f"\n(request id: {rid})" if rid else ""),
                         "Run it again; if it repeats, choose a larger model or another provider, or the rule-based reader.")
    return data, usage, rid


class _BadAnswer(AIError):
    pass


def _rejects_format(err: AIError) -> bool:
    low = err.message.lower()
    return any(w in low for w in ("response_format", "json_schema", "schema", "strict", "structured output",
                                  "response format", "not supported", "unsupported", "json mode", "invalid_request"))


def call(conf: dict, user: str, *, timeout: float = 600, retries: int = 3, progress=None) -> tuple[dict, dict, str]:
    """Send one request with retries and output-format fallback. Returns (answer, usage, request id)."""
    say = progress or (lambda m: None)
    modes = ["schema"] if conf["kind"] == "anthropic" else ["schema", "json", "plain"]
    mode_i, attempt, bad = 0, 0, 0
    while True:
        mode = modes[mode_i]
        try:
            return _call_once(conf, user, timeout, mode)
        except urllib.error.HTTPError as e:
            err, retry, wait = _http_error(e, conf)
            if isinstance(err, TooLarge):
                raise err from None
            if e.code in (400, 422) and mode_i + 1 < len(modes) and _rejects_format(err):
                mode_i += 1
                say(f"{conf['label']} does not accept the exact output format here; asking for "
                    f"{'plain JSON' if modes[mode_i] == 'json' else 'JSON by instruction'} instead.")
                continue
            if not retry or attempt >= retries:
                raise err from None
        except _BadAnswer:
            bad += 1                                   # ask once more; then try the next output format
            if bad >= 2:
                if mode_i + 1 >= len(modes):
                    raise
                mode_i, bad = mode_i + 1, 0
            say("The answer was not valid JSON; asking again …")
            continue
        except AIError:
            raise
        except (TimeoutError, OSError) as e:
            if attempt >= retries:
                raise _unreachable(conf, e) from None
            if conf["base"].startswith(("http://localhost", "http://127.0.0.1")) and isinstance(e, urllib.error.URLError):
                raise _unreachable(conf, e) from None
            wait = 0
        attempt += 1
        delay = (wait or min(8.0, 0.5 * 2 ** attempt)) + random.uniform(0, 0.5)
        say(f"Waiting {delay:.0f} s, then trying again ({attempt}/{retries}) …")
        time.sleep(delay)


def read_with_ai(text: str, model: str | None = None, key: str | None = None, *, provider: str | None = None,
                 conf: dict | None = None, use_cache: bool = True, timeout: float = 600, retries: int = 3,
                 progress=None, part: str = "", note: str = "") -> dict:
    """Send one document (or one part of it) to the AI and return its JSON answer plus an '_ai' block
    (provider, model, tokens, cost, request id). Answers are cached per text, provider and model."""
    say = progress or (lambda m: None)
    conf = conf or resolve(provider, model, key)
    if not text or not text.strip():
        raise AIError("The document is empty.", "Choose a file that contains the process description.")
    if len(text) > MAX_CHARS:
        raise AIError(f"The document is too long for one AI request ({len(text):,} characters).",
                      f"Split it into files of under {MAX_CHARS:,} characters.")
    if not conf["model"]:
        raise AIError(f"No model is chosen for {conf['label']}.",
                      "Open Settings ⚙, choose the provider and pick a model ('List models' shows what is available).")
    cache = _cache_file(conf, note + "\n" + text)
    if use_cache and os.path.exists(cache):
        try:
            with open(cache, encoding="utf-8") as f:
                data = json.load(f)
            data.setdefault("_ai", {})["cached"] = True
            say(f"Using the saved AI reading{(' of ' + part) if part else ''} (no new request).")
            return data
        except (OSError, ValueError):
            pass
    if conf["needs_key"] and not conf["key"]:
        raise AIError(f"No API key is set for {conf['label']}, so the AI reader cannot be used.",
                      f"Add the key in Settings ⚙ (get one at {conf['key_url']}), or choose the rule-based reader.")
    say(f"Sending {part or 'the document'} to {conf['label']} ({conf['model']}) …")
    user = ("Here is the document. Return its procedures as specified.\n" + (note + "\n" if note else "") +
            "\n<document>\n" + text + "\n</document>")
    data, usage, rid = call(conf, user, timeout=timeout, retries=retries, progress=say)
    tin, tout = usage["input_tokens"], usage["output_tokens"]
    pin, pout = PRICES.get(conf["model"], (0, 0)) if conf["provider"] == "anthropic" else (0, 0)
    data["_ai"] = {"provider": conf["provider"], "provider_label": conf["label"], "model": usage.get("model") or conf["model"],
                   "request_id": rid, "input_tokens": tin, "output_tokens": tout,
                   "cost_usd": round(tin / 1e6 * pin + tout / 1e6 * pout, 4) if pin else None,
                   "cached": False, "prompt_version": PROMPT_VERSION}
    try:
        os.makedirs(os.path.dirname(cache), exist_ok=True)
        with open(cache + ".tmp", "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=1)
        os.replace(cache + ".tmp", cache)
    except OSError:
        pass
    return data


def list_models(conf: dict, timeout: float = 30) -> list[str]:
    """Model names offered by the provider (GET /models)."""
    if conf["kind"] == "anthropic":
        url, headers = conf["base"] + "/models", {"x-api-key": conf["key"], "anthropic-version": API_VERSION}
    else:
        url = conf["base"] + "/models"
        headers = {"Authorization": f"Bearer {conf['key']}"} if conf["key"] and conf["key"] != "local" else {}
    try:
        data = _get_json(url, headers, timeout)
    except urllib.error.HTTPError as e:
        raise _http_error(e, conf)[0] from None
    except (TimeoutError, OSError) as e:
        raise _unreachable(conf, e) from None
    items = data.get("data") or data.get("models") or []
    names = []
    for m in items:
        n = m.get("id") or m.get("name") if isinstance(m, dict) else str(m)
        if n:
            names.append(str(n).removeprefix("models/"))
    if conf["provider"] == "openrouter":
        names = sorted(n for n in names if n.endswith(":free") or n == "openrouter/free") or names
    return sorted(dict.fromkeys(names))


def test_connection(conf: dict, timeout: float = 90) -> tuple[bool, str]:
    """A tiny request to check address, key and model. Returns (ok, message)."""
    if conf["needs_key"] and not conf["key"]:
        return False, "Enter an API key first."
    if not conf["model"]:
        return False, "Choose a model first."
    try:
        if conf["kind"] == "anthropic":
            body = {"model": conf["model"], "max_tokens": 256,
                    "messages": [{"role": "user", "content": "Reply with the single word OK."}]}
            url = os.environ.get("XPLAM_AI_URL") or conf["base"] + "/messages"
            resp, _ = _post_json(url, body, {"x-api-key": conf["key"], "anthropic-version": API_VERSION}, timeout)
        else:
            body = {"model": conf["model"], "messages": [{"role": "user", "content": "Reply with the single word OK."}]}
            url = os.environ.get("XPLAM_AI_URL") or conf["base"] + "/chat/completions"
            headers = {"Authorization": f"Bearer {conf['key']}"} if conf["key"] and conf["key"] != "local" else {}
            resp, _ = _post_json(url, body, headers, timeout)
            if isinstance(resp.get("error"), dict):
                return False, str(resp["error"].get("message", "error"))
    except urllib.error.HTTPError as e:
        err = _http_error(e, conf)[0]
        return False, err.message + ("\n" + err.hint if err.hint else "")
    except (TimeoutError, OSError) as e:
        err = _unreachable(conf, e)
        return False, err.message + "\n" + err.hint
    return True, f"It works: {conf['label']} answered with {resp.get('model', conf['model'])}."


def test_key(key: str, model: str | None = None, timeout: float = 60) -> tuple[bool, str]:
    """Check a Claude key (kept for compatibility)."""
    conf = resolve("anthropic", model or DEFAULT_MODEL, key)
    return test_connection(conf, timeout)
