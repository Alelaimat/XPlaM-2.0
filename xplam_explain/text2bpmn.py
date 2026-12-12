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
"""Text to explainable BPMN (English and Arabic).

A transparent, rule-based extractor: every task, gateway, goal and condition in
the generated model can be traced back to the sentence it came from (the
"extraction trace"). This suits an explainability tool better than a black box,
needs no training data and runs offline. The cue words follow the annotation
scheme of the PET dataset (Activity, Actor, XOR/AND Gateway, Condition
Specification) and can be evaluated against it with tools/evaluate_pet.py.

Mapping to "Context Matters" explanations:
  goal       <- purpose clauses: "in order to / so that / to ensure"  |  من أجل / لكي / بهدف / لضمان
  condition  <- "if / once / after / when", branch conditions          |  إذا / في حال / بمجرد / بعد
  future     <- what comes next in the extracted control flow
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from .bpmn_view import Diagram, Node, to_bpmn_xml

# ════════════════════════════════════════════════════════════ language
AR_CHARS = re.compile(r"[؀-ۿ]")


def detect_language(text: str) -> str:
    letters = re.findall(r"[A-Za-z؀-ۿ]", text)
    if not letters:
        return "en"
    return "ar" if sum(1 for c in letters if AR_CHARS.match(c)) / len(letters) > 0.3 else "en"


# ════════════════════════════════════════════════════════════ English lexicon
EN_VERBS = set("""
accept access acknowledge add adjust administer advise allocate analyse analyze answer apply approve archive arrange
assemble assess assign attach audit authorise authorize book calculate call cancel capture categorise categorize change
charge check choose classify clean close collect communicate compare compile complete compute conduct configure confirm
consult contact continue control convert coordinate copy correct create credit debit decide define delegate deliver
deny deploy describe design detect determine develop diagnose discuss dispatch distribute document download draft
edit enter escalate establish estimate evaluate examine execute fetch file fill finalise finalize find fix follow
forward generate get give grant handle identify implement inform initiate inspect install interview investigate invite
invoice isolate issue keep label launch link list load log make manage mark measure meet merge modify monitor move
notify obtain offer open order organise organize pack package pay perform pick place plan post prepare present print
prioritise prioritize process produce propose provide publish purchase put raise rank read receive recommend record
register reject release remind remove renew repair replace reply report request require reserve resolve respond
restart retrieve return review revise route run save scan schedule screen select send serve set ship sign solve sort
specify start stock store submit supply support test track train transfer translate transmit treat update upload
validate verify visit wait write reconcile measure triage admit discharge refer prescribe sample label quote negotiate
draft settle refund upgrade activate deactivate onboard archive enrol enroll grade
end finish reuse achieve ensure guarantee avoid prevent reduce improve allow enable help minimise minimize
maximise maximize speed comply satisfy meet protect secure inform understand learn decide support build
""".split())
EN_IRREGULAR = {"sent": "send", "made": "make", "done": "do", "paid": "pay", "given": "give", "taken": "take",
                "chosen": "choose", "written": "write", "found": "find", "kept": "keep", "built": "build",
                "brought": "bring", "held": "hold", "set": "set", "put": "put", "run": "run", "read": "read",
                "got": "get", "gotten": "get", "shown": "show", "sold": "sell", "bought": "buy", "told": "tell",
                "laid": "lay", "led": "lead", "met": "meet", "left": "leave", "drawn": "draw", "seen": "see"}
EN_MODALS = {"must", "should", "will", "shall", "can", "could", "may", "might", "would", "has", "have", "had",
             "needs", "need", "to", "then", "also", "first", "next", "finally", "afterwards", "subsequently",
             "immediately", "always", "usually", "normally", "now", "lastly", "and", "secondly", "thirdly"}
EN_PRONOUNS = {"he", "she", "it", "they", "we", "you", "i", "this", "that", "them", "him", "her"}
EN_DETS = {"the", "a", "an", "its", "their", "his", "her", "our", "your", "this", "that", "these", "those", "all", "each"}
EN_PREPS = {"to", "in", "into", "at", "within", "by", "from", "using", "via", "with", "for", "on", "about", "of", "after", "before"}

EN_PURPOSE = re.compile(r"\s*,?\s*\b(in order to|so as to|so that|to ensure(?: that)?|to make sure(?: that)?|"
                        r"for the purpose of|with the aim of|aiming to)\b\s+(.*)$", re.I)
EN_IF = re.compile(r"^(?:and\s+|but\s+)?(if not|if no|unless|if|in case(?: of| that)?|should|provided that|whenever)\s+(.*)$", re.I)
EN_ELSE = re.compile(r"^(?:but\s+|and\s+)?(otherwise|else|if not|in all other cases|in any other case|alternatively)\b[\s,]*(.*)$", re.I)
EN_PAR = re.compile(r"^(?:and\s+)?(at the same time|meanwhile|in the meantime|in parallel|simultaneously|concurrently|"
                    r"parallel to this|while this happens)\b[\s,]*(.*)$", re.I)
EN_PRE = re.compile(r"^(?:and\s+)?(after|once|as soon as|when|following|upon|before)\s+(.*)$", re.I)
EN_END = re.compile(r"^(?:then\s+|and\s+|finally,?\s+)?(?:the\s+)?(?:whole\s+)?(?:process|procedure|workflow|case)"
                    r"\s+(?:then\s+|is\s+then\s+)?(?:ends?|finish(?:es)?|terminates?|stops?|is (?:complete|completed|"
                    r"finished|closed|over))\b", re.I)
EN_START = re.compile(r"^(?:the\s+)?(?:process|procedure|workflow)\s+(?:starts|begins|is triggered|is initiated)\s+"
                      r"(?:when|with|once|if|as soon as|after)\s+(.*)$", re.I)
EN_SEQ = re.compile(r"\s*(?:;|,\s*and then\s+|,\s*then\s+|\s+and then\s+|\s+then\s+|,\s*after which\s+|,\s*afterwards\s+|"
                    r",\s*followed by\s+|,\s*and finally\s+)", re.I)
EN_INLINE_ELSE = re.compile(r"\s*[,;]?\s*\b(?:otherwise|else|if not)\b[\s,]*", re.I)
EN_LEAD = re.compile(r"^(?:then|next|first(?:ly)?|second(?:ly)?|third(?:ly)?|finally|lastly|afterwards|after that|"
                     r"subsequently|also|and|in addition|additionally|in the end|at the end)\b[\s,]*", re.I)
EN_PAR_INLINE = re.compile(r"\s*,?\s*\b(?:while|whilst|and at the same time|and simultaneously|and in parallel)\b\s*", re.I)


def en_lemma(w: str) -> str | None:
    w = w.lower()
    if w in EN_VERBS:
        return w
    if w in EN_IRREGULAR:
        return EN_IRREGULAR[w]
    cands = []
    if w.endswith("ies"):
        cands.append(w[:-3] + "y")
    if w.endswith("es"):
        cands.append(w[:-2])
    if w.endswith("s"):
        cands.append(w[:-1])
    if w.endswith("ied"):
        cands.append(w[:-3] + "y")
    if w.endswith("ed"):
        cands += [w[:-2], w[:-1]]
        if len(w) > 4 and w[-3] == w[-4]:
            cands.append(w[:-3])
    if w.endswith("ing"):
        cands += [w[:-3], w[:-3] + "e"]
    for c in cands:
        if c in EN_VERBS:
            return c
    return None


def _clean(t: str) -> str:
    return re.sub(r"\s+", " ", t).strip(" ,;:.")


def en_negate(cond: str) -> str:
    m = re.search(r"\b(is|are|was|were|has|have|can|will|does|do)\b", cond)
    if m:
        return cond[:m.end()] + " not" + cond[m.end():]
    return f"it is not the case that {cond}"


# ════════════════════════════════════════════════════════════ Arabic lexicon
AR_DIAC = re.compile(r"[ً-ْـ]")
AR_PURPOSE = re.compile(r"(?:^|(?<=\s))[،,]?\s*((?:من أجل|من اجل|لأجل|لاجل|لكي|كي|بهدف|بغرض|لضمان|للتأكد|للتاكد|للتحقق|"
                        r"للحصول|حتى)\s.*|ل(?!أن|ان\b|ذلك|هذا|ها\b|هم\b|ه\b)(?:است|ت|إ|أ)\S{2,}.*)$")
AR_IF = re.compile(r"^(?:و)?(إذا لم|اذا لم|إن لم|ان لم|في حال عدم|في حالة عدم|في حال لم|إذا|اذا|إن|في حال|في حالة|لو)\s+(.*)$")
AR_ELSE = re.compile(r"^(?:و)?(إلا|الا|خلاف ذلك|بخلاف ذلك|عدا ذلك|في غير ذلك|في الحالات الأخرى)(?:\s*[،,])?\s*(.*)$")
AR_PAR = re.compile(r"^(?:و)?(في نفس الوقت|في الوقت نفسه|بالتوازي(?: مع ذلك)?|بالتزامن(?: مع ذلك)?|في أثناء ذلك|"
                    r"أثناء ذلك|خلال ذلك|في الأثناء)(?:\s*[،,])?\s*(.*)$")
AR_PRE = re.compile(r"^(?:و)?(بعد أن|بعد ان|بعد|بمجرد|حالما|عندما|عند|فور|قبل أن|قبل)\s+(.*)$")
AR_END = re.compile(r"(?:^|\s)(?:و|ف)?(?:ت|ي)نتهي\s+(?:العملية|الإجراء|الاجراء|المعاملة)|^(?:و)?(?:بهذا|بذلك)\s+(?:ت|ي)نتهي"
                    r"|(?:^|\s)(?:و)?(?:ت|ي)كتمل\s+(?:العملية|الإجراء)")
AR_START = re.compile(r"^(?:و)?(?:ت|ي)بدأ\s+(?:العملية|الإجراء|الاجراء|المعاملة)\s+(?:عندما|عند|بعد|حين|حينما|بمجرد)\s+(.*)$")
AR_SEQ = re.compile(r"\s*(?:[؛;]|[،,]?\s+(?:ثم|ومن ثم|وبعد ذلك|بعد ذلك|وبعدها|بعدها|وأخيرا|وأخيراً|وفي النهاية)\s+|"
                    r"\s+و(?=(?:ي|ت)(?:قوم|تم)\b))")
AR_INLINE_ELSE = re.compile(r"\s*[،,]?\s*(?:وإلا|والا|وإن لم|وإذا لم|وفي غير ذلك)\s*[،,]?\s*")
AR_LEAD = re.compile(r"^(?:ثم|ومن ثم|بعد ذلك|وبعد ذلك|وبعدها|بعدها|وأخيرا|وأخيراً|أخيرا|أخيراً|في النهاية|وفي النهاية|"
                     r"أولا|أولاً|ثانيا|ثانياً|كما|وكذلك|أيضا|أيضاً)(?:\s*[،,])?\s+")
# sentences that state a rule (permission, requirement, definition) rather than a step
AR_RULE = re.compile(r"^(?:و|ف)?(?:لا\s+)?(?:يسمح|تسمح|يجوز|تلغي|يلغى|تلغى|يعمل|تعمل|يعين|تعين|يتقاضى|تتقاضى|يحتفظ|يشترط|تشترط|يكون|تكون|يعتبر|تعتبر|يعد|تعد|يفضل|يقصد|تطبق|يطبق|يحق|"
                     r"يتضمن|تتضمن|يستثنى|تستثنى|تسري|يسري|يراعى|تراعى|يحتسب|تحتسب|يحسب|تحسب|يلتزم|تلتزم|يمنح|تمنح|"
                     r"يستحق|تستحق|تنتهي|ينتهي|يستبعد|تستبعد|يخضع|تخضع|يبقى|تبقى|يمكن|يتوجب)\b")
EN_RULE = re.compile(r"^(?:it is (?:required|permitted|allowed|not allowed|prohibited|forbidden)|"
                     r"(?:this|these) (?:rules?|instructions?|regulations?|provisions?) appl|"
                     r"(?:[\w-]+\s+){0,5}(?:may|may not|is entitled|are entitled|is eligible|are eligible|"
                     r"shall be (?:considered|deemed|entitled)|is (?:considered|deemed)|are (?:considered|deemed))\b)", re.I)
AR_NOT_VERBS = {"تعليمات", "تقرير", "تصنيف", "تاريخ", "تعيين", "تحويل", "تكاليف", "تدريس", "تقييم", "تنسيب", "توصية", "تجربة",
                "تثبيت", "ترقية", "تسجيل", "تطبيق", "تحديد", "تقديم", "تمديد", "تعديل", "تأمين", "تخصص", "تفرغ", "يوم", "يوما",
                "تموز", "تشرين", "تحت", "تلك", "تكون", "يكون", "يجب", "تمام", "تماما", "تقريبا", "تبعا", "توافر"}
AR_MASDAR_SET = None   # filled below from AR_MASDAR
AR_PAR_INLINE = re.compile(r"\s*[،,]?\s*(?:بينما|في حين|وفي نفس الوقت|وفي الوقت نفسه|وبالتوازي)\s+")
AR_ACTORS = set("""الموظف الموظفة المدير المديرة العميل الزبون الطالب الطالبة المحاسب المحاسبة الطبيب الطبيبة
المريض الممرض الممرضة النظام الفني الفنية المشرف المشرفة الفريق اللجنة القسم الدائرة المورد المستخدم المراجع
المسؤول المسؤولة المحلل المهندس المندوب البنك الشركة الإدارة المستشار السكرتير السكرتيرة العميد المدرس المعلم
المجلس الرئيس القسم الكلية المعهد المقيم المقيمون المتقدم المعين المجاز الموفد المحاضر الباحث العمادة الوزارة""".split())
# (AR_MASDAR_SET is filled right after AR_MASDAR below)
# present-tense verb stem (without ي/ت) -> verbal noun, so labels read like the others ("تقديم الطلب")
AR_MASDAR = {"قدم": "تقديم", "رسل": "إرسال", "راجع": "مراجعة", "ستلم": "استلام", "دفع": "دفع", "بلغ": "إبلاغ",
             "طلب": "طلب", "سجل": "تسجيل", "ملأ": "تعبئة", "ملا": "تعبئة", "وقع": "توقيع", "تحقق": "التحقق",
             "حدد": "تحديد", "عتمد": "اعتماد", "رفض": "رفض", "قبل": "قبول", "صدر": "إصدار", "جري": "إجراء",
             "نشئ": "إنشاء", "حول": "تحويل", "غلق": "إغلاق", "فتح": "فتح", "حدث": "تحديث", "عد": "إعداد",
             "جهز": "تجهيز", "ختار": "اختيار", "فحص": "فحص", "عالج": "معالجة", "تابع": "متابعة", "وافق": "الموافقة",
             "خطر": "إخطار", "دخل": "إدخال", "حفظ": "حفظ", "طبع": "طباعة", "وزع": "توزيع", "شتري": "شراء",
             "شخص": "تشخيص", "قيم": "تقييم", "رسال": "إرسال", "صلح": "إصلاح", "عيد": "إعادة", "رد": "الرد",
             "سلم": "تسليم", "حسب": "حساب", "كتب": "كتابة", "قرأ": "قراءة", "جمع": "جمع", "نقل": "نقل",
             "حجز": "حجز", "لغي": "إلغاء", "عدل": "تعديل", "ضيف": "إضافة", "حذف": "حذف", "رفع": "رفع",
             "نزل": "تنزيل", "صمم": "تصميم", "بني": "بناء", "ختبر": "اختبار", "شتري": "شراء", "خزن": "تخزين",
             "صنف": "تصنيف", "رتب": "ترتيب", "نظم": "تنظيم", "علن": "إعلان", "ستقبل": "استقبال", "ستكمل": "استكمال",
             "نتظر": "انتظار", "صرف": "صرف", "قيس": "قياس", "كشف": "كشف", "شرح": "شرح", "ناقش": "مناقشة",
             "عرض": "عرض", "بت": "البت", "نظر": "النظر", "شكل": "تشكيل", "نسب": "التنسيب", "درس": "دراسة", "وصي": "التوصية",
             "منح": "منح", "حيل": "إحالة", "بلغ": "إبلاغ", "طلع": "الاطلاع", "قترح": "اقتراح", "ختص": "اختصاص",
             "تخذ": "اتخاذ", "عتمد": "اعتماد", "صادق": "المصادقة", "باشر": "مباشرة", "عين": "تعيين"}
AR_MASDAR_SET = set(AR_MASDAR.values()) | {"مراجعة", "تدقيق", "فحص", "استلام", "تسليم", "توقيع", "دفع", "إصدار", "إعداد",
                                           "تجهيز", "تحليل", "تقييم", "اعتماد", "إرسال", "إبلاغ", "تسجيل", "إدخال", "رفع",
                                           "البحث", "الضغط", "دراسة", "طباعة", "التوقيع", "حفظ", "الدخول", "تعبئة",
                                           "إقرار", "اقرار", "توقيع", "ضغط", "دخول", "بحث"}
AR_ACTOR_HEADS = {"موظف", "مدير", "فريق", "قسم", "دائرة", "لجنة", "مسؤول", "رئيس", "مجلس", "عميد", "نائب", "عضو", "مكتب",
                  "وحدة", "مركز", "هيئة", "أعضاء", "مديرية"}
AR_PRON_TAIL = re.compile(r"\s+(?:إليه|إليها|إليهم|اليه|اليها|اليهم|له|لها|لهم|عليه|عليها|منه|منها)$")


def ar_norm(t: str) -> str:
    return AR_DIAC.sub("", t)


# ════════════════════════════════════════════════════════════ document segmentation
AR_ORDINALS = r"(?:أولا|أولاً|ثانيا|ثانياً|ثالثا|ثالثاً|رابعا|رابعاً|خامسا|خامساً|سادسا|سادساً|سابعا|سابعاً|ثامنا|ثامناً|تاسعا|تاسعاً|عاشرا|عاشراً)"
EN_ORDINALS = r"(?:first|second|third|fourth|fifth|sixth|seventh|eighth|ninth|tenth)ly"
LIST_MARK = re.compile(
    r"^\s*(?:[-•*–·▪●◦➢✓]|\(?\d{1,3}(?:\.\d{1,3})*[.)\-]|\(?\d{1,3}\)|\(?[a-zA-Z][.)]|\(?[\u0621-\u064A](?:\.\d{1,2})?[.)\-]|"
    r"\([\u0621-\u064A]\))\s*")
ORDINAL_MARK = re.compile(rf"^\s*(?:{AR_ORDINALS}|{EN_ORDINALS}|(?:part|section|chapter)\s+\w+)\s*[:：.\-–]+\s*", re.I)
ARTICLE_MARK = re.compile(r"^\s*(?:المادة|مادة|البند|بند|الفقرة|article|clause|section|§)\s*\(?\s*[\d\u0660-\u0669]+\s*\)?\s*[:：.\-–]*\s*",
                          re.I)
DEFINITION = re.compile(r"^([^:：]{1,40})[:：]\s*(.*)$")


MARKER_START = re.compile(r"^\s*(?:\.?\d{1,3}(?:\.\d{1,3})*[.)\-]?\s|\(?[\u0621-\u064A][.)\-]|\([\u0621-\u064A]\)|[-•*–·▪●◦➢✓]\s|"
                          r"(?:المادة|مادة|البند|article|section)\b|" + AR_ORDINALS + r"\s*[:.\-])", re.I)


def join_wrapped_lines(text: str) -> list[str]:
    """PDFs (and Word files made from PDFs) break sentences at the end of every printed line.
    Join a line to the one before it when that one is a long line that did not finish its sentence."""
    out: list[str] = []
    for raw in re.split(r"\n", text):
        line = raw.strip()
        if not line:
            if out and out[-1]:
                out.append("")              # keep real paragraph breaks
            continue
        if out and out[-1]:
            prev = out[-1]
            unfinished = not re.search(r"[.!?؟:؛;)]\s*$", prev)
            wrapped = len(prev.split()) >= 7
            if unfinished and wrapped and not MARKER_START.match(line):
                out[-1] = prev + " " + line
                continue
        out.append(line)
    return [x for x in out if x]


def fix_merged_words(text: str) -> str:
    """Words that lost the space between them in the source document (common in PDFs)."""
    text = re.sub(r"\b([يت]قوم)(?!ون|ان|ا\b)(?=[\u0621-\u064A])", r"\1 ", text)       # يقوممجلس -> يقوم مجلس
    text = re.sub(r"(تأكد)(من)\b", r"\1 \2", text)                                     # التأكدمن -> التأكد من
    text = re.sub(r"\bعدمم(?=[\u0621-\u064A]{3})", "عدم م", text)                      # عدمممانعة -> عدم ممانعة
    # a verbal noun glued to the next word: إدخالقرار / طباعةتعيين / اجراءتعيين / إقرارخطة
    text = re.sub(r"\b((?:و|ب|ف|ل|وب|وال|بال|ال)?(?:إدخال|ادخال|طباعة|إقرار|اقرار|إجراء|اجراء|اعتماد|تعيين|إرسال|ارسال|"
                  r"تقديم|مراجعة|رفع))(?!ات|ها|هم|ه\b|ي\b|ية|يا|ين|ان|ون)(?=[\u0621-\u064A]{3,})", r"\1 ", text)
    # taa marbuta only ends a word: توصيةلجنة -> توصية لجنة, الكليةاجراءات -> الكلية اجراءات
    text = re.sub(r"ة(?=[\u0621-\u064A])", "ة ", text)
    text = re.sub(r"(?<=[\u0621-\u064A]{2})(إلى|الى|على)(?=ال[\u0621-\u064A]{2})", r" \1 ", text)  # إلىالقسم
    text = re.sub(r"(?<=[\u0621-\u064A])ى(?=ال[\u0621-\u064A]{2})", "ى ", text)
    # a process verb glued to its object: يرسلقرار -> يرسل قرار (not يرسلها / يرفعون)
    text = re.sub(r"\b([يت](?:رسل|رفع|نظر|درس|حيل|صدر|عتمد|بلغ|سلم|دخل))(?!ها|هم|هما|ون|ان|ه\b|وا\b|ونه|انه)"
                  r"(?=[\u0621-\u064A]{3,})", r"\1 ", text)
    text = re.sub(r"(?<=[\u0621-\u064A]{3})(في حال)", r" \1", text)                   # الطالبفي حال
    text = re.sub(r"\b(ال[\u0621-\u064A]{2,}ب)(ب[\u0621-\u064A]{4,})\b", r"\1 \2", text)   # الراغببتعديل
    text = re.sub(r"(?<=[\u0621-\u064A])(?=[A-Za-z]{2})|(?<=[A-Za-z0-9])(?=[\u0621-\u064A]{2})", " ", text)
    text = re.sub(r"(?<=\s)([تنم]) (?=[\u0621-\u064A]{3,})", r"\1", text)             # ت عديل -> تعديل
    text = re.sub(r"(?<=[\u0621-\u064A]{3})ات(?=[اإأ][\u0621-\u064A]{3,})", "ات ", text)   # حالاتاقرار
    text = re.sub(r"\b(أو|او)(?=ال[\u0621-\u064A]{2})", r"\1 ", text)                   # أوالمشرف
    return text


@dataclass
class Para:
    text: str
    kind: str = "text"        # text | heading | article | definition | fragment
    bullet: bool = False


def _words_with_letters(t):
    return [w for w in t.split() if re.search(r"[A-Za-z\u0621-\u064A]{2,}", w)]


def segment(text: str, lang: str, has_action) -> list[Para]:
    """Split a document into paragraphs and tell real text from headings, article markers,
    definitions and table cells (so those never become tasks)."""
    text = text.replace("\r", "").replace("\xa0", " ").replace("\u200f", "").replace("\u200e", "")
    if lang == "ar":
        text = ar_norm(text)
    if lang == "ar":
        text = fix_merged_words(text)
    paras: list[Para] = []
    for line in join_wrapped_lines(text):
        line = line.strip()
        if not line:
            continue
        bullet = False
        article = False
        for _ in range(4):                      # "ب.1." / "أولا:" / "المادة (4):" can be stacked
            m = ARTICLE_MARK.match(line)
            if m:
                article, line = True, line[m.end():]
                continue
            m = ORDINAL_MARK.match(line) or LIST_MARK.match(line)
            if m and m.end() < len(line):
                bullet, line = True, line[m.end():]
                continue
            break
        line = line.strip(" \t:：-–")
        if not line or not _words_with_letters(line):
            if article:
                paras.append(Para("", "article"))
            continue                            # numbers, marks and empty cells
        words = line.split()
        ends = bool(re.search(r"[.!?؟؛;]$", line))
        action = has_action(line)
        d = DEFINITION.match(line)
        if d and len(d.group(1).split()) <= 4 and not has_action(d.group(1)) and not re.match(
                r"^(?:if|when|once|after|إذا|اذا|عند|بعد|في حال)", d.group(1), re.I):
            paras.append(Para(line, "definition", bullet))
        elif not action and not ends and len(words) <= 8:
            paras.append(Para(line, "fragment", bullet))
        else:
            paras.append(Para(line, "text", bullet))
        if article and paras[-1].kind == "fragment":
            paras[-1].kind = "text"             # "المادة (10): ..." keeps its sentence
    # a short line is a heading only if it stands alone (a run of short lines is a table or a list)
    for i, p in enumerate(paras):
        if p.kind != "fragment":
            continue
        prev = paras[i - 1].kind if i else "text"
        nxt = paras[i + 1].kind if i + 1 < len(paras) else "text"
        if prev != "fragment" and nxt != "fragment" and nxt != "definition" and not p.bullet:
            p.kind = "heading"
        elif p.bullet and nxt != "fragment" and prev != "fragment" and len(p.text.split()) >= 2:
            p.kind = "text"                     # a single bulleted step like "• Review the request"
    return mark_procedure_forms(paras)


# Procedure manuals (ISO-style "procedure cards") repeat a header table on every procedure:
# title, number, dates, legislation, steps, responsibility and related forms.
PROC_TITLE = re.compile(r"^(?:[إا]جراء(?:ات)?\s*[:：\-–]?\s*\S|procedure\s*(?:no\.?\s*\S+\s*)?[:\-–]?\s*[A-Za-z])", re.I)
META_LABEL = re.compile(
    r"^(?:رقم\s*(?:ال)?(?:[إا]جراء|سياسة|مراجعة|نموذج)|تاريخ\s*(?:ال)?(?:[إا]صدار|مراجعة|اعتماد)|رقم المراجعة|"
    r"عدد\s*الصفحات|قرار مجلس|العمليات$|التشريعات|خطوات(?:\s*التنفيذ)?$|التنفيذ$|مسؤولية\s*(?:التنفيذ|التطبيق)|"
    r"النماذج ذات العلاقة|والتعديل$|"
    r"procedure\s*(?:no|number|code)\b|issue date|revision|effective date|approved by|number of pages|"
    r"legislation|references?$|related (?:forms|documents)|responsib(?:le|ility)\s*(?:for|:)|steps$|implementation steps)",
    re.I)
SKIP_ZONE = re.compile(r"^(?:التشريعات|النماذج ذات العلاقة|legislation|references?\b|related (?:forms|documents))", re.I)
STEPS_LABEL = re.compile(r"^(?:خطوات|التنفيذ$|steps|implementation steps|procedure steps)", re.I)


def is_procedure_title(text: str) -> bool:
    t = text.strip()
    return bool(PROC_TITLE.match(t)) and 2 <= len(t.split()) <= 12 and not t.endswith((".", ":", "؛"))


def mark_procedure_forms(paras: list[Para]) -> list[Para]:
    """Recognise procedure cards: titles become headings, header-table labels become metadata, and
    the legislation / related-forms blocks are skipped. Plain documents are returned unchanged."""
    titles = [i for i, p in enumerate(paras) if p.kind in ("fragment", "heading", "text") and not p.bullet
              and is_procedure_title(p.text)]
    labels = sum(1 for p in paras if META_LABEL.match(p.text.strip()))
    if not titles or labels < 3:
        return paras
    out, skip, i = [], False, 0
    while i < len(paras):
        p = paras[i]
        t = p.text.strip()
        if i in titles:
            title = t
            # a title wrapped in a table cell: "إجراء تغيير الإشراف على رسالة دراسات" + "عليا"
            if i + 1 < len(paras) and paras[i + 1].kind == "fragment" and len(paras[i + 1].text.split()) <= 2 \
                    and not META_LABEL.match(paras[i + 1].text.strip()):
                title += " " + paras[i + 1].text.strip()
                i += 1
            out.append(Para(title, "heading"))
            skip = False
        elif META_LABEL.match(t):
            if SKIP_ZONE.match(t):
                skip = True
            elif STEPS_LABEL.match(t):
                skip = False
            out.append(Para(t, "meta"))
        elif skip and p.kind != "heading":
            out.append(Para(t, "meta", p.bullet))
        else:
            out.append(p)
        i += 1
    return out


# ════════════════════════════════════════════════════════════ structure
@dataclass
class Task:
    label: str
    actor: str = ""
    goal: str = ""            # purpose phrase including its marker ("in order to …", "من أجل …")
    pre: str = ""             # precondition clause ("the payment has been received" / "بعد استلام الدفعة")
    sentence: int = 0
    source: str = ""
    id: str = ""
    branch_cond: str = ""     # set on the first task of a gateway branch
    branch_neg: bool = False


@dataclass
class Xor:
    branches: list = field(default_factory=list)   # [cond, negated, [blocks]]
    sentence: int = 0


@dataclass
class And:
    branches: list = field(default_factory=list)   # [[blocks], ...]


@dataclass
class TraceRow:
    n: int
    sentence: str
    reading: str


class Extractor:
    def __init__(self, lang: str):
        self.lang = lang
        self.main: list = []
        self.trace: list[TraceRow] = []
        self.start_event = ""
        self.last_actor = ""
        self.tasks: list[Task] = []
        self.title = ""
        self.last_object = ""
        self.rules: list[TraceRow] = []
        self._cur_bullet = False

    # ---------------------------------------------------------------- sentences
    def sentences(self, paras: list[Para]) -> list[tuple[str, Para]]:
        out = []
        for p in paras:
            if p.kind != "text":
                out.append((p.text, p))
                continue
            parts = re.split(r"(?<=[.!?؟؛;])\s+(?=\S)", p.text)
            out += [(x.strip(), p) for x in parts if x.strip()]
        return out

    # ---------------------------------------------------------------- run
    def run(self, text_or_paras):
        paras = (segment(text_or_paras, self.lang, self._has_action) if isinstance(text_or_paras, str)
                 else text_or_paras)
        sents = self.sentences(paras)
        prev_kind = None
        open_xor = None          # Xor built by the previous if/else sentence
        nest_target = None       # branch list after an "otherwise" sentence (nested decisions go there)
        last_list = self.main
        en = self.lang == "en"
        skip_label = {"definition": "Definition (not a step)" if en else "تعريف (ليس خطوة)",
                      "fragment": "Table cell or list item without an action (skipped)" if en
                      else "جزء من جدول أو قائمة بلا إجراء (تم تجاوزه)",
                      "heading": "Heading" if en else "عنوان",
                      "meta": "Procedure header, legislation or form reference (skipped)" if en
                      else "بيانات الإجراء أو تشريعات أو نماذج (تم تجاوزها)",
                      "article": None}
        n = 0
        for raw, para in sents:
            if para.kind != "text":
                if para.kind == "article" or not raw:
                    continue
                n += 1
                if para.kind == "heading" and not self.title and not self.tasks:
                    self.title = raw.rstrip(".:")
                    self._t(n, raw, "Title" if en else "العنوان")
                else:
                    self._t(n, raw, skip_label[para.kind])
                continue
            n += 1
            self._cur_bullet = para.bullet
            try:
                state = self._sentence(n, raw, prev_kind, open_xor, nest_target, last_list)
            except Exception as e:  # noqa: BLE001 - one odd sentence must not stop the whole extraction
                self._t(n, raw, (f"Skipped: this sentence could not be read ({e.__class__.__name__})" if self.lang == "en"
                                 else f"تم تجاوز هذه الجملة: تعذرت قراءتها ({e.__class__.__name__})"))
                continue
            prev_kind, open_xor, nest_target, last_list = state
        self._close_xors(self.main)
        return self

    def _sentence(self, n, raw, prev_kind, open_xor, nest_target, last_list):
        """Read one sentence; returns the updated parser state."""
        for _ in (0,):
            s = raw.rstrip(".!?؟؛; ")
            if (EN_END if self.lang == "en" else AR_END).search(s) and len(s.split()) <= 8:
                self._t(n, raw, "End of the process" if self.lang == "en" else "نهاية العملية")
                prev_kind = "end"
                continue
            m = (EN_START if self.lang == "en" else AR_START).match(s)
            if m:
                self.start_event = _clean(m.group(1))
                self._t(n, raw, ("Start event: " if self.lang == "en" else "حدث البداية: ") + self.start_event)
                continue
            if self.lang == "ar":
                s = re.sub(r"^((?:و)?[يت]قوم(?:ون|ان)?\s+\S+(?:\s+ال\S+)?)\s+في حال(?:ة)?\s+.*?\s(ب\S{3,}.*)$", r"\1 \2", s)
            body = (EN_LEAD if self.lang == "en" else AR_LEAD).sub("", s)
            if raw.rstrip().endswith((":", "：")) and len(s.split()) > 2:
                self.rules.append(TraceRow(n, s, ""))
                self._t(n, raw, "Introduces a list (not a step)" if self.lang == "en" else "تمهيد لقائمة (ليس خطوة)")
                continue
            bracketed = s.lstrip().startswith("(") and s.rstrip(" .").endswith(")")   # "(يجوز … بالطريقة نفسها …)"
            if bracketed or (EN_RULE if self.lang == "en" else AR_RULE).match(re.sub(r"^و(?=\S)", "", body.lstrip("( "))):
                self.rules.append(TraceRow(n, s, ""))
                self._t(n, raw, "Rule (not a step) — kept with the related step" if self.lang == "en"
                        else "قاعدة (ليست خطوة) — أُلحقت بالخطوة المرتبطة بها")
                continue
            cue_par = (EN_PAR if self.lang == "en" else AR_PAR).match(s)
            cue_else = (EN_ELSE if self.lang == "en" else AR_ELSE).match(s)
            cue_if = (EN_IF if self.lang == "en" else AR_IF).match(s)
            if cue_else and cue_else.group(1).lower() == "if not" and cue_if:
                cue_else = None if "," in s[:40] and open_xor is None else cue_else
            if cue_par:
                tasks = self.clause_tasks(cue_par.group(2), n)
                if not tasks:
                    self._t(n, raw, "Context (no task found)" if self.lang == "en" else "سياق (لا توجد مهمة)")
                    continue
                if last_list:
                    last = last_list[-1]
                    if isinstance(last, And):
                        last.branches.append(tasks)
                    else:
                        last_list[-1] = And([[last], tasks])
                else:
                    self.main += tasks
                self._t(n, raw, self._fmt("Parallel to the previous step: {}", "بالتوازي مع الخطوة السابقة: {}", tasks))
                prev_kind = "par"
                continue
            if cue_else and open_xor is not None:
                rest = cue_else.group(2)
                tasks, pre = self._with_pre(rest, n)
                if not tasks:
                    self.rules.append(TraceRow(n, s, ""))
                    self._t(n, raw, "Rule for the other case (no step)" if self.lang == "en"
                            else "قاعدة للحالة الأخرى (لا تتضمن خطوة)")
                    continue
                branch = [None, True, tasks]
                open_xor.branches.append(branch)
                if tasks:
                    tasks[0].branch_neg = True
                    tasks[0].branch_cond = open_xor.branches[0][0]
                self._t(n, raw, self._fmt("Otherwise-branch of the decision: {}", "المسار البديل للقرار: {}", tasks))
                nest_target, last_list = branch[2], branch[2]
                open_xor = None if not tasks else open_xor
                prev_kind = "else"
                open_xor = None
                continue
            if cue_if:
                marker, body = cue_if.group(1).lower(), cue_if.group(2)
                negated = marker.startswith(("if not", "if no", "unless")) or "لم" in marker or "عدم" in marker
                cond, rest = self._split_condition(body)
                if marker.startswith("if no") and not marker.startswith("if not"):
                    cond = "no " + cond
                    negated = False
                if marker.startswith("unless"):
                    negated = True
                if self.lang == "ar" and ("لم" in marker or "عدم" in marker):
                    cond = ("لم " if "لم" in marker else "عدم ") + cond
                    negated = False
                then_part, else_part = self._split_inline_else(rest)
                tasks = self.clause_tasks(then_part, n)
                if not tasks and not (else_part and self.clause_tasks(else_part, n)):
                    self.rules.append(TraceRow(n, s, cond))
                    self._t(n, raw, "Conditional rule (no step to perform) — kept with the related step"
                            if self.lang == "en" else "قاعدة مشروطة (لا تتضمن خطوة) — أُلحقت بالخطوة المرتبطة بها")
                    continue
                if prev_kind in ("if",) and open_xor is not None:
                    xor = open_xor
                else:
                    xor = Xor(sentence=n)
                    target = nest_target if (prev_kind in ("else", "par") and nest_target is not None) else self.main
                    target.append(xor)
                if tasks:
                    tasks[0].branch_cond, tasks[0].branch_neg = cond, negated
                xor.branches.append([cond, negated, tasks])
                desc = self._fmt(f"Decision — if {cond}: {{}}", f"قرار — في حال {cond}: {{}}", tasks)
                if else_part:
                    etasks = self.clause_tasks(else_part, n)
                    if etasks:
                        etasks[0].branch_cond, etasks[0].branch_neg = cond, True
                    xor.branches.append([None, True, etasks])
                    desc += self._fmt("; otherwise: {}", "؛ وإلا: {}", etasks)
                    open_xor = None
                    prev_kind = "if_closed"
                else:
                    open_xor = xor
                    prev_kind = "if"
                last_list = tasks if tasks else last_list
                self._t(n, raw, desc)
                continue
            # ordinary sentence (possibly with a precondition, possibly "A while B")
            par_rx = EN_PAR_INLINE if self.lang == "en" else AR_PAR_INLINE
            halves = [h for h in par_rx.split(s) if h.strip()]
            if len(halves) == 2:
                ta, pre = self._with_pre(halves[0], n)
                tb = self.clause_tasks(halves[1], n)
                if ta and tb:
                    self.main.append(And([ta, tb]))
                    last_list = self.main
                    open_xor, nest_target, prev_kind = None, None, "seq"
                    self._t(n, raw, self._fmt("Parallel steps: {}", "خطوات متوازية: {}", ta + tb))
                    continue
            tasks, pre = self._with_pre(s, n)
            if not tasks:
                self._t(n, raw, "Context (no task found)" if self.lang == "en" else "سياق (لا توجد مهمة)")
                continue
            self.main += tasks
            last_list = self.main
            open_xor, nest_target, prev_kind = None, None, "seq"
            msg = self._fmt("Step: {}", "خطوة: {}", tasks)
            if pre:
                msg += (f" — starts once {pre}" if self.lang == "en" else f" — تبدأ {pre}")
            self._t(n, raw, msg)
        return prev_kind, open_xor, nest_target, last_list

    def _close_xors(self, blocks):
        for b in blocks:
            if isinstance(b, Xor):
                if not any(br[1] and br[0] is None for br in b.branches) and len(b.branches) == 1:
                    b.branches.append([None, True, []])
                for br in b.branches:
                    self._close_xors(br[2])
            elif isinstance(b, And):
                for br in b.branches:
                    self._close_xors(br)

    def _t(self, n, s, reading):
        self.trace.append(TraceRow(n, s, reading))

    def _fmt(self, en, ar, tasks):
        sep = ", " if self.lang == "en" else "، "
        names = sep.join(f"“{t.label}”" if self.lang == "en" else f"«{t.label}»" for t in tasks) or "—"
        return (en if self.lang == "en" else ar).format(names)

    # ---------------------------------------------------------------- clause helpers
    def _has_action(self, s):
        if self.lang == "en":
            return any(en_lemma(w) for w in re.findall(r"[A-Za-z]+", s)[1:]) or bool(re.search(r"\b(is|are)\s+\w+ed\b", s))
        for w in s.split():
            w = re.sub(r"^(?:و|ف)", "", w.strip("،,.:؛"))
            if re.fullmatch(r"[يت][\u0621-\u064A]{2,6}", w) and not w.endswith(("ات", "ة", "ية", "يات")) \
                    and w not in AR_NOT_VERBS:
                return True
        return False

    def _split_condition(self, body):
        if self.lang == "en":
            m = re.search(r",\s*(?:then\s+)?|\s+then\s+", body)
            if m:
                return _clean(body[:m.start()]), body[m.end():]
            # no comma: "If X the clerk does Y" — split before a determiner+noun followed by a verb
            words = body.split()
            for i in range(2, len(words) - 1):
                if words[i].lower() in ("the", "a", "an") and any(en_lemma(w) for w in words[i + 1:i + 4]):
                    return _clean(" ".join(words[:i])), " ".join(words[i:])
            return _clean(body), ""
        m = re.search(r"\s*[،,]\s*|\s+(?=ف(?:ي|ت|إن|ان|سي|ست)\S)", body)
        if m:
            rest = body[m.end():]
            rest = re.sub(r"^ف(?=ي|ت|إن|ان|سي|ست)", "", rest)
            return _clean(body[:m.start()]), rest
        words = body.split()
        for i in range(1, len(words)):
            if re.match(r"^(?:ي|ت)(?:قوم|تم)\b", words[i]):
                return _clean(" ".join(words[:i])), " ".join(words[i:])
        return _clean(body), ""

    def _split_inline_else(self, rest):
        rx = EN_INLINE_ELSE if self.lang == "en" else AR_INLINE_ELSE
        m = rx.search(rest)
        if m and m.start() > 3:
            return rest[:m.start()], rest[m.end():]
        return rest, ""

    def _with_pre(self, s, n):
        s = (EN_LEAD if self.lang == "en" else AR_LEAD).sub("", s.strip())
        m = (EN_PRE if self.lang == "en" else AR_PRE).match(s)
        pre = ""
        if m:
            marker, body = m.group(1), m.group(2)
            cond, rest = self._split_condition(body)
            if rest.strip():
                pre = cond if self.lang == "en" else f"{marker} {cond}"
                if self.lang == "en" and marker.lower() == "before":
                    pre = ""
                s = rest
        tasks = self.clause_tasks(s, n)
        if tasks and pre:
            tasks[0].pre = pre
        return tasks, pre

    def clause_tasks(self, text, n) -> list[Task]:
        text = text.strip()
        if not text:
            return []
        # purpose (goal) belongs to the whole clause's last action
        goal = ""
        rx = EN_PURPOSE if self.lang == "en" else AR_PURPOSE
        m = None
        if self.lang == "ar":
            m = re.search(r"(?:^|(?<=\s))[،,]?\s*((?:من أجل|من اجل|لأجل|لكي|كي|بهدف|بغرض|لضمان|للتأكد|للتاكد|للتحقق|للحصول)\s.*)$", text)
        m = m or rx.search(text)
        if m and m.start() > 3:
            goal = _clean(text[m.start():].lstrip(" ,،"))
            text = text[:m.start()]
        elif self.lang == "en":
            for mm in re.finditer(r"\s+to\s+([a-z]+)\b", text):
                if en_lemma(mm.group(1)) == mm.group(1) and mm.start() > 3:
                    goal = _clean(text[mm.start():])
                    text = text[:mm.start()]
                    break
        parts = [p for p in (EN_SEQ if self.lang == "en" else AR_SEQ).split(text) if p and p.strip()]
        # "isolates the root cause and applies the fix" -> two actions
        if self.lang == "en":
            split = []
            for p in parts:
                bits = re.split(r",?\s+and\s+(?=(?:also\s+)?[a-z]+(?:s|es)\b|(?:the|a|an)\s+(?:\w+\s+){0,2}?"
                                r"(?:is|are|was|were|gets|must|should|will|\w+s)\b)", p)
                ok = all(any(en_lemma(w) for w in re.findall(r"[A-Za-z]+", b)) for b in bits)
                split += bits if ok and len(bits) > 1 else [p]
            parts = split
        tasks = []
        for p in parts:
            t = self.action(p, n)
            if t:
                tasks.append(t)
        for a, b in zip(tasks, tasks[1:]):          # "picks and packs the order" -> both act on "the order"
            if len(a.label.split()) == 1 and len(b.label.split()) > 1:
                a.label = a.label + " " + " ".join(b.label.split()[1:3])
        if tasks and goal:
            goal = re.sub(r"\s*\([^)]*\)?\s*", " ", goal).strip(" ،,.")
            gw = goal.split()
            tasks[-1].goal = " ".join(gw[:14]) + ("…" if len(gw) > 14 else "")
        return tasks

    # ---------------------------------------------------------------- actions
    def action(self, text, n) -> Task | None:
        t = (EN_LEAD if self.lang == "en" else AR_LEAD).sub("", _clean(text))
        t = re.sub(r"^و(?=\S)", "", t) if self.lang == "ar" else t
        if (EN_RULE if self.lang == "en" else AR_RULE).match(t):
            return None                     # "a reward is calculated…", "he is considered…": a rule, not a step
        return self._action_en(text, n) if self.lang == "en" else self._action_ar(text, n)

    def _new(self, label, actor, n, source):
        label = _clean(label)
        if not label:
            return None
        if re.search(r"(?:التالية|الآتية|التالي|الآتي|the following|as follows)$", label, re.I) or \
                re.match(r"^(?:يها|ها|هم|ه)\b", label):
            return None                      # a list introduction or a broken fragment, not a step
        if self.lang == "ar":
            ws = label.split()
            m = re.match(r"^((?:إ|ا|ت|م)\S{2,}?)(ها|هم|ه)$", ws[0])
            if m and self.last_object:
                ws = [m.group(1)] + self.last_object.split() + ws[1:]
                label = " ".join(ws[:7])
            obj = [w for w in label.split()[1:4] if w not in ("إلى", "الى", "على", "في", "من", "عن", "مع")]
            if obj:
                self.last_object = " ".join(obj[:2])
        t = Task(label=label, actor=actor, sentence=n, source=_clean(source))
        if actor:
            self.last_actor = actor
        self.tasks.append(t)
        return t

    def _action_en(self, text, n):
        src = text
        text = EN_LEAD.sub("", _clean(text))
        text = EN_PAR_INLINE.split(text)[0]
        words = re.findall(r"[A-Za-z][\w'/-]*", text)
        if not words:
            return None
        low = [w.lower() for w in words]

        def noun_phrase(ws):
            ws = [w for w in ws if w.lower() not in EN_DETS and w.lower() not in EN_MODALS]
            return " ".join(ws)

        def trim_object(ws):
            ws = [w for w in ws if w.lower() not in EN_DETS]
            out = []
            for i, w in enumerate(ws):
                if w.lower() in ("by", "which", "that", "who", "whose", "where", "unless", "provided", "according") and i >= 1:
                    break
                if w.lower() in EN_PREPS and i >= 2 and len(ws) > 4:
                    break
                if w.lower() in EN_PRONOUNS and i > 0 and out and out[-1].lower() in EN_PREPS:
                    out.pop()
                    break
                out.append(w)
            return out[:6]

        # passive: "<object> is/are (being) <participle> (by <actor>)" — unless an active verb comes first
        first_active = next((i for i, w in enumerate(low) if en_lemma(w) and w != en_lemma(w) and w.endswith("s")
                             and not w.endswith("ss")), len(low))
        for i, w in enumerate(low):
            if i > first_active:
                break
            if w in ("is", "are", "be", "been", "gets", "get", "being") and i + 1 < len(low):
                j = i + 1
                if low[j] in ("then", "also", "being", "immediately", "automatically"):
                    j += 1
                if j < len(low) and (low[j].endswith(("ed", "en")) or low[j] in EN_IRREGULAR):
                    lemma = en_lemma(low[j])
                    if lemma:
                        obj = noun_phrase(words[:i])
                        if obj.lower() in EN_PRONOUNS:
                            obj = ""
                        actor = ""
                        if "by" in low[j + 1:]:
                            k = low.index("by", j + 1)
                            actor = noun_phrase(words[k + 1:k + 5])
                        tail = trim_object(words[j + 1:])
                        label = " ".join([lemma.capitalize(), obj] + (tail if tail and len(tail) <= 3 and tail[0].lower() in ("to", "for", "on", "off", "up", "out", "back", "into") and tail[-1].lower() not in EN_PRONOUNS else []))
                        return self._new(label, actor, n, src)
        # active: "<subject> <verb>s <object>" or imperative "<verb> <object>"
        cands = []
        for i, w in enumerate(low):
            lemma = en_lemma(w)
            if not lemma or w.endswith("ing"):
                continue
            prev = low[i - 1] if i else ""
            if w != lemma and w.endswith("s"):
                rank = 0                      # "the clerk checks" / "... and applies the fix"
            elif prev in EN_MODALS and i > 0:
                rank = 1                      # "the clerk must check"
            elif i == 0 and w == lemma:
                rank = 2                      # "Check the application"
            elif w == lemma:
                rank = 3
            else:
                continue
            cands.append((rank, i, lemma))
        if not cands:
            return None
        _, i, lemma = min(cands)
        subject = noun_phrase(words[:i])
        actor = self.last_actor if subject.lower() in EN_PRONOUNS else subject
        rest = words[i + 1:]
        if rest and rest[0].lower() in ("it", "them", "this", "these") and self.last_object:
            rest = self.last_object.split() + rest[1:]
        obj = trim_object(rest)
        if obj and obj[0].lower() in EN_PRONOUNS:
            obj = obj[1:]
        label = " ".join([lemma.capitalize()] + obj)
        t = self._new(label, actor if len(actor.split()) <= 4 else "", n, src)
        if t and obj:
            self.last_object = " ".join(w for w in obj if w.lower() not in EN_PREPS)[:40]
        return t

    def _action_ar(self, text, n):
        src = text
        t = AR_LEAD.sub("", _clean(text))
        t = re.sub(r"^و(?=(?:ي|ت)\S{2,})", "", t)
        t = _clean(t)
        if not t:
            return None

        def trim(label):
            full = label
            label = re.split(r"[،,؛;:(]|\s(?:من خلال|عن طريق|بواسطة|من قبل|وذلك|بالموافقة أو)\s", " " + label + " ")[0].strip()
            if len(label.split()) == 1 and re.search(r"\sبالموافقة أو\s", " " + full + " "):
                label += " بالموافقة أو الرفض"          # "تقوم بالتنسيب بالموافقة أو عدم الموافقة"
            ws = label.split()
            # "يرفع رئيس القسم لعميد الكلية ما يثبت …": the recipient comes before the object
            if len(ws) > 3 and re.match(r"^(?:ل\S{2,}|إلى|الى|للـ?\S*)$", ws[1]) and "ما" in ws[2:6]:
                ws = [ws[0]] + ws[ws.index("ما", 2):]
                label = " ".join(ws)
            for i, w in enumerate(ws):
                if w in ("التي", "الذي", "الذين", "اللذين", "اللتين", "اللواتي", "ضمن", "بموجب", "وفق", "وفقا", "وفقاً",
                         "حسب", "لغايات", "شريطة", "شرط", "بشرط", "خلال", "بعد", "قبل", "حيث", "مما", "بما") and i >= 2:
                    ws = ws[:i]
                    break
                if w in ("عبر", "من خلال", "باستخدام", "بواسطة", "عن طريق") and i >= 1:
                    ws = ws[:i]
                    break
                if w in ("إلى", "الى", "على", "في", "مع") and i >= 3:
                    ws = ws[:i]
                    break
            for i, w in enumerate(ws):
                if i >= 3 and w.startswith("و") and AR_MASDAR_SET.intersection({w[1:], w[3:] if w.startswith("وال") else w[1:]}):
                    ws = ws[:i]                 # "… والتوقيع" / "… والضغط": a second action starts here
                    break
            ws = ws[:6]
            while len(ws) > 1 and ws[-1] in ("أو", "او", "و", "من", "في", "على", "إلى", "الى", "عن", "مع", "ب", "ل", "التي", "الذي"):
                ws = ws[:-1]
            return AR_PRON_TAIL.sub("", " ".join(ws))

        t = re.sub(r"\b(ال(?:راغب|راغبة|راغبين|راغبون)\s+)ب(\S+(?:\s+(?!ب)\S+){0,5}?)(?=\s+ب)", r"\1في \2", t)
        m = re.match(r"^(?:ي|ت)قوم(?:ون|ان)?\s+(?:(.+?)\s+)??ب(\S.*)$", t)
        if m:
            actor = (m.group(1) or "").strip()
            actor = re.split(r"\s(?:في حال|في حالة|عند|بعد|إذا|اذا|حين|لدى)\s", " " + actor + " ")[0].strip()
            actor = re.sub(r"^(.*?الراغب(?:ة|ين|ون)? في(?:\s+\S+){1,2}).*$", r"\1", actor)   # keep actor names short
            actor = re.sub(r"^((?:\S+\s+){1,}?\S+)\s+لل\S+.*$", r"\1", actor)    # "المشرف المقترح للإشراف على الطالب"
            return self._new(trim(m.group(2)), actor or self.last_actor, n, src)
        m = re.match(r"^(?:ي|ت)تولى(?:ون)?\s+(.+?)\s+((?:إ|أ|است|ت(?!ال))\S{2,}.*)$", t)
        if m:
            return self._new(trim(m.group(2)), m.group(1).strip(), n, src)
        m = re.match(r"^(?:ي|ت)تم\s+(.*?)(?:\s+(?:من قبل|بواسطة|عن طريق)\s+(.*))?$", t)
        if m:
            return self._new(trim(m.group(1)), (m.group(2) or "").strip(), n, src)
        ws = t.split()
        if self._has_action(ws[0]) and ws[0] not in ("تكون", "يكون", "يجب", "يمكن", "تبدأ", "يبدأ"):
            actor = ""
            rest = ws[1:]
            if rest and (rest[0] in AR_ACTORS or (rest[0].startswith("ال") and len(rest) > 2 and rest[1].startswith("ال")
                                                  and rest[0] in AR_ACTORS)):
                actor, rest = rest[0], rest[1:]
            elif len(rest) >= 2 and rest[0] in ("موظف", "مدير", "فريق", "قسم", "دائرة", "لجنة", "مسؤول", "رئيس", "مجلس",
                                                "عميد", "نائب", "عضو", "مكتب", "وحدة", "مركز", "هيئة", "أعضاء", "مديرية"):
                actor, rest = " ".join(rest[:2]), rest[2:]
            if actor:
                # "عضو هيئة التدريس المريض", "العميد ورئيس القسم المعنيان": keep the whole name of who acts
                while rest and len(actor.split()) < 7:
                    w0 = rest[0]
                    adjective = w0.endswith(("ة", "ية", "ي", "ان", "ون", "ين")) or w0 in AR_ACTORS or \
                        w0 in ("العليا", "الدنيا", "العام", "الخاص", "المعني", "المختص", "المساعد", "الأعلى")
                    if w0.startswith("ال") and (adjective or len(actor.split()) >= 2 and actor.split()[-1] in AR_ACTOR_HEADS) \
                            and not AR_MASDAR_SET.intersection({w0, w0[2:]}) or \
                            (w0.startswith("و") and (w0[1:] in AR_ACTORS or w0[1:] in AR_ACTOR_HEADS)):
                        actor, rest = actor + " " + w0, rest[1:]
                    elif actor.split()[-1] in AR_ACTOR_HEADS and not w0.startswith("ال") and rest[1:2] and rest[1].startswith("ال") \
                            and len(actor.split()) == 1:
                        actor, rest = actor + " " + w0, rest[1:]
                    else:
                        break
                # "لجنة الدراسات في القسم المعني", "لجنة الدراسات العليا في الكلية"
                if len(rest) >= 2 and rest[0] == "في" and rest[1] in ("القسم", "الكلية", "المعهد", "الدائرة", "الجامعة",
                                                                     "الوحدة", "المديرية", "الشعبة"):
                    actor, rest = actor + " في " + rest[1], rest[2:]
                    if rest and rest[0] in ("المعني", "المعنية", "المختص", "المختصة"):
                        actor, rest = actor + " " + rest[0], rest[1:]
            if not actor and self.tasks:
                actor = self.last_actor
            verb = ws[0]
            masdar = AR_MASDAR.get(verb[1:]) or AR_MASDAR.get(re.sub(r"(?:ون|ان)$", "", verb[1:]))
            return self._new(trim(" ".join([masdar or verb] + rest)), actor, n, src)
        first = ws[0]
        if AR_MASDAR_SET.intersection({first, "ال" + first, first[2:] if first.startswith("ال") else first}) \
                and self.tasks and len(ws) >= 2 and re.match(r"^(?:و|ثم|ف)", text.strip()):
            return self._new(trim(t), self.last_actor, n, src)     # "…and then (he) forwards the recommendation"
        if re.match(r"^(?:يجب|ينبغي|يمكن)\s+(?:أن|ان)\s+", t):
            return self._action_ar(re.sub(r"^(?:يجب|ينبغي|يمكن)\s+(?:أن|ان)\s+", "", t), n)
        if self._cur_bullet and 2 <= len(ws) <= 7 and AR_MASDAR_SET.intersection({ws[0], "ال" + ws[0]}) \
                and not AR_PRE.match(t):
            return self._new(trim(t), "", n, src)       # a bulleted step written as a verbal noun
        return None


# ════════════════════════════════════════════════════════════ simplification
def _short_text(t: str, k: int) -> str:
    t = re.sub(r"\s+", " ", t).strip()
    return t if len(t) <= k else t[:k].rsplit(" ", 1)[0] + "…"


def clean_label(label: str) -> str:
    """Short, tidy task names: no bracketed asides, no dangling punctuation, at most six words."""
    label = re.sub(r"\([^)]*\)|\[[^\]]*\]|«[^»]*»|\"[^\"]*\"", " ", label)
    label = re.sub(r"[(\[«\"].*$", " ", label)                 # an aside that was cut off
    label = re.sub(r"\b[A-Z]{2,}[\-\dA-Z]*\d[\-\dA-Z]*\b|[()\[\]]", " ", label)   # form codes like SGS-06-02-F001
    label = re.sub(r"\s+", " ", label).strip(" ،,:;-–.")
    words = label.split()[:6]
    while len(words) > 2 and words[-1] in DANGLING:
        words.pop()
    return " ".join(words) if words else label


DANGLING = {"رقم", "ما", "من", "في", "على", "إلى", "الى", "عن", "أو", "او", "و", "التي", "الذي", "اللذين", "وهو", "وهي",
            "أما", "إما", "اما", "مع", "حتى", "عند", "بعد", "قبل", "لدى", "ثم", "of", "to", "for", "with", "and",
            "or", "the", "a", "an", "in", "on", "at", "by", "from", "that", "which"}


def simplify_model(ex) -> dict:
    """Make the extracted model as simple as the text allows:
    tidy names, drop repeated steps, drop decisions with no step on any path, flatten one-path blocks."""
    stats = {"repeated_steps_removed": 0, "empty_decisions_removed": 0, "single_branch_blocks_flattened": 0}

    def walk(blocks):
        out, seen = [], set()
        for b in blocks:
            if isinstance(b, Task):
                b.label = clean_label(b.label) or b.label
                key = (b.label.lower(), (b.actor or "").strip())
                if key in seen:
                    stats["repeated_steps_removed"] += 1
                    continue
                seen.add(key)
                out.append(b)
            elif isinstance(b, Xor):
                for br in b.branches:
                    br[2] = walk(br[2])
                full = [br for br in b.branches if br[2]]
                if not full:
                    stats["empty_decisions_removed"] += 1
                    conds = [br[0] for br in b.branches if br[0]]
                    if conds:
                        ex.rules.append(TraceRow(b.sentence, conds[0], conds[0]))
                    continue
                empty = [br for br in b.branches if not br[2]]
                b.branches = full + empty[:1]
                if len(b.branches) == 1:
                    b.branches.append([None, True, []])
                out.append(b)
            elif isinstance(b, And):
                b.branches = [walk(br) for br in b.branches]
                full = [br for br in b.branches if br]
                if not full:
                    continue
                if len(full) == 1:
                    stats["single_branch_blocks_flattened"] += 1
                    out.extend(full[0])
                    continue
                b.branches = full
                out.append(b)
        return out

    ex.main = walk(ex.main)
    alive = set()

    def collect(blocks):
        for b in blocks:
            if isinstance(b, Task):
                alive.add(id(b))
            elif isinstance(b, Xor):
                for br in b.branches:
                    collect(br[2])
            elif isinstance(b, And):
                for br in b.branches:
                    collect(br)
    collect(ex.main)
    ex.tasks = [t for t in ex.tasks if id(t) in alive]
    return stats


# ════════════════════════════════════════════════════════════ explanations
TXT = {
    "en": {
        "goal": "{t} is done {g}.", "goal_f": "This is done {g}.",
        "cond": "{t} is done because {c}.", "cond_f": "It can start because {c}.",
        "neg": "{t} is done because {c}.",
        "prev": "{t} is done because {p} has been completed.", "prev_f": "It starts once {p} has been completed.",
        "prev_many": "{t} is done once {p} has been completed.",
        "start": "{t} is done because {c}.",
        "fut_pre": "{t} is done because {s} can only start once {c}.",
        "fut_need": "{t} is done because {s} needs the {o}.",
        "fut_plain": "After {t}, the process moves on to {s}.",
        "fut_f_pre": "It matters for what comes next: {s} can only start once {c}.",
        "fut_f_need": "It matters for what comes next: {s} needs the {o}.",
        "fut_f_plain": "Next, the process moves on to {s}.",
        "fut_end": "{t} is the last step; the process ends here.",
        "either": "either {a}", "or": "or", "and": "and", "by": "Performed by: {a}.",
        "branch_if": "if {c}", "branch_else": "otherwise", "rule": "It follows the rule: “{r}”.",
        "decision": "{after}, the process takes one of these paths: {paths}.",
        "decision_after": "After {a}", "decision_start": "At this point",
        "path": "{to} {when}",
    },
    "ar": {
        "goal": "يتم تنفيذ «{t}» {g}.", "goal_f": "ويتم ذلك {g}.",
        "cond": "يتم تنفيذ «{t}» {c}.", "cond_f": "وتبدأ {c}.",
        "neg": "يتم تنفيذ «{t}» لأن الشرط «{c}» غير متحقق.",
        "prev": "يتم تنفيذ «{t}» بعد الانتهاء من «{p}».", "prev_f": "وتبدأ بعد الانتهاء من «{p}».",
        "prev_many": "يتم تنفيذ «{t}» بعد الانتهاء من أحد المسارات السابقة ({p}).",
        "start": "يتم تنفيذ «{t}» عندما {c}.",
        "fut_pre": "يتم تنفيذ «{t}» لأن «{s}» لا يمكن أن تبدأ إلا {c}.",
        "fut_need": "يتم تنفيذ «{t}» لأن «{s}» تحتاج إلى {o}.",
        "fut_plain": "بعد «{t}» تنتقل العملية إلى «{s}».",
        "fut_f_pre": "وهي مهمة لما بعدها: «{s}» لا يمكن أن تبدأ إلا {c}.",
        "fut_f_need": "وهي مهمة لما بعدها: «{s}» تحتاج إلى {o}.",
        "fut_f_plain": "وبعدها تنتقل العملية إلى «{s}».",
        "fut_end": "«{t}» هي الخطوة الأخيرة، وبها تنتهي العملية.",
        "either": "إما {a}", "or": "أو", "and": "و", "by": "المنفذ: {a}.",
        "branch_if": "في حال {c}", "branch_else": "وإلا", "rule": "وتخضع للقاعدة: «{r}».",
        "decision": "{after} تسلك العملية أحد المسارات التالية: {paths}.",
        "decision_after": "بعد «{a}»", "decision_start": "عند هذه النقطة",
        "path": "«{to}» {when}",
    },
}
EN_STOP = EN_DETS | EN_PREPS | {"and", "or", "it", "them"}


class _Cond:
    def __init__(self, text):
        self.text = text


class _Info:
    """Looks like engine.ActivityInfo so the HTML report can be reused."""

    def __init__(self, name, stage, strategies):
        self.name, self.stage, self.strategies = name, stage, strategies
        self.goals, self.effects, self.conditions = [], [], []
        self.explanations, self.text, self.runs = {}, "", 0
        self.actor, self.source, self.sentence = "", "", 0
        self.rules = []


class TextModel:
    """The extracted, explainable process (same interface the report writer uses)."""

    def __init__(self, text: str | None, cfg: dict | None = None, lang: str | None = None, title: str = "",
                 paras: list | None = None, extractor=None, source_note: str = ""):
        cfg = cfg or {}
        self.lang = lang if lang in ("en", "ar") else detect_language(text or " ".join(p.text for p in paras or []))
        self.L = TXT[self.lang]
        # `extractor` is a reading made elsewhere (the AI reader); otherwise the rule-based reader reads the text
        ex = extractor if extractor is not None else Extractor(self.lang).run(paras if paras is not None else text)
        self.simplified = {}
        if cfg.get("simplify", True) and extractor is None:
            self.simplified = simplify_model(ex)
        # the same wording done by different people: name each step with who does it
        from collections import Counter
        counts = Counter(t.label for t in ex.tasks)
        for t in ex.tasks:
            if counts[t.label] > 1 and t.actor:
                who = " ".join(w for w in t.actor.split()[:2] if w not in ("أو", "و", "or", "and"))
                t.label = f"{t.label} ({who})"
        self.extractor, self.trace = ex, ex.trace
        self.title = title or ex.title or ("Process from text" if self.lang == "en" else "عملية مستخرجة من نص")
        self.cfg = {"output": {"title": self.title}, "show_other_strategies": cfg.get("show_other_strategies", True),
                    "strategies": cfg.get("strategies") or {"initiation": ["goal"], "execution_core": ["condition"],
                                                            "decision_point": ["condition", "future"],
                                                            "closure": ["condition", "goal"]},
                    "combine": cfg.get("combine", True)}
        self.model_source = (f"Extracted from an English text ({len(ex.tasks)} tasks)" if self.lang == "en"
                             else f"مستخرج من نص عربي ({len(ex.tasks)} مهام)")
        if source_note:
            self.model_source = source_note + (f" · {len(ex.tasks)} tasks" if self.lang == "en" else f" · {len(ex.tasks)} مهام")
        self.warnings = list(getattr(ex, "warnings", []))
        self._build_diagram()
        self._attach_rules()
        self._explain()
        if not ex.tasks:
            self.warnings.append("No tasks were found in the text." if self.lang == "en" else "لم يتم العثور على مهام في النص.")

    # -------------------------------------------------------------- diagram
    def _build_diagram(self):
        d, L = Diagram(), self.L
        cnt = {"n": 0}
        self.succ, self.pred, self.task_by_id = {}, {}, {}

        def node(kind, name=""):
            cnt["n"] += 1
            nid = f"{kind.capitalize()}_{cnt['n']}"
            d.nodes[nid] = Node(nid, kind, name)
            return nid

        def flow(a, b, name=None):
            fid = f"Flow_{len(d.flows) + 1}"
            d.flows.append((fid, a, b))
            if name:
                d.flow_names[fid] = name
            return fid

        def emit(blocks, prev, name=None):
            for b in blocks:
                if isinstance(b, Task):
                    nid = node("task", b.label)
                    b.id = nid
                    self.task_by_id[nid] = b
                    for p in prev:
                        flow(p, nid, name)
                    name, prev = None, [nid]
                elif isinstance(b, Xor):
                    g = node("xor", getattr(b, "question", "") or "")
                    d.nodes[g].direction = "Diverging"
                    for p in prev:
                        flow(p, g, name)
                    ends = []
                    for cond, neg, tasks, *more in b.branches:
                        stops = bool(more and more[0])
                        label = (L["branch_if"].format(c=cond) if cond and not neg else
                                 L["branch_else"] if not cond else
                                 (en_negate(cond) if self.lang == "en" else f"{L['branch_else']}"))
                        if stops:                       # this path ends the process ("rejected")
                            last = emit(tasks, [g], label) if tasks else [("__direct__", g, label)]
                            e_ = node("end")
                            for x in last:
                                if isinstance(x, tuple):
                                    flow(x[1], e_, x[2])
                                else:
                                    flow(x, e_)
                        elif tasks:
                            ends += emit(tasks, [g], label)
                        else:
                            ends.append(("__direct__", g, label))
                    if not ends:                        # every path ends the process
                        name, prev = None, []
                        self._decisions_src.append((g, b))
                        continue
                    if len(ends) == 1 and not isinstance(ends[0], tuple):   # only one path goes on: no join needed
                        name, prev = None, ends
                        self._decisions_src.append((g, b))
                        continue
                    j = node("xor")
                    d.nodes[j].direction = "Converging"
                    for e in ends:
                        if isinstance(e, tuple):
                            flow(e[1], j, e[2])
                        else:
                            flow(e, j)
                    name, prev = None, [j]
                    self._decisions_src.append((g, b))
                elif isinstance(b, And):
                    g = node("and")
                    d.nodes[g].direction = "Diverging"
                    for p in prev:
                        flow(p, g, name)
                    ends = []
                    for br in b.branches:
                        ends += emit(br, [g])
                    j = node("and")
                    d.nodes[j].direction = "Converging"
                    for e in ends:
                        flow(e, j)
                    name, prev = None, [j]
            return prev

        self._decisions_src = []
        s = node("start", self.extractor.start_event[:60])
        last = emit(self.extractor.main, [s])
        if last or not any(n.kind == "end" for n in d.nodes.values()):
            e = node("end")
            for p in last:
                flow(p, e)
        self.diagram = d
        # task-level successors / predecessors through gateways
        out = {}
        for fid, a, b in d.flows:
            out.setdefault(a, []).append((fid, b))
        def reach(nid, seen=None):
            seen = seen or set()
            res = []
            for fid, b in out.get(nid, []):
                if b in seen:
                    continue
                seen.add(b)
                if d.nodes[b].kind == "task":
                    res.append((b, d.flow_names.get(fid)))
                elif d.nodes[b].kind != "end":
                    res += [(x, nm or d.flow_names.get(fid)) for x, nm in reach(b, seen)]
            return res
        self.reach = reach
        for nid in self.task_by_id:
            self.succ[nid] = reach(nid)
            for b, _ in self.succ[nid]:
                self.pred.setdefault(b, []).append(nid)
        self.first_tasks = [x for x, _ in reach(s)]
        self.ends = {nid for nid in self.task_by_id if not self.succ[nid]}

    # -------------------------------------------------------------- explanations
    def _stage(self, nid):
        if nid in self.first_tasks:
            return "initiation"
        if nid in self.ends:
            return "closure"
        if len(self.succ[nid]) > 1 and any(nm for _, nm in self.succ[nid]):
            return "decision_point"
        d = self.diagram
        if any(a == nid and d.nodes[b].kind == "xor" and getattr(d.nodes[b], "direction", "") == "Diverging"
               for _, a, b in d.flows):
            return "decision_point"
        return "execution_core"

    def _objects(self, label):
        if self.lang == "en":
            ws = [w.lower() for w in label.split()[1:]]
            return [w for w in ws if w not in EN_STOP and len(w) > 2]
        return [w for w in label.split() if w.startswith("ال") and len(w) > 3]

    def _cond_phrase(self, t: Task):
        """(kind, text) of the strongest enabling condition of a task."""
        if t.pre:
            return "cond", t.pre
        if t.branch_cond is not None and (t.branch_cond or t.branch_neg):
            if t.branch_neg and t.branch_cond:
                return (("cond", en_negate(t.branch_cond)) if self.lang == "en"
                        else ("neg", re.sub(r"^(?:كان|كانت|كانوا)\s+", "", t.branch_cond)))
            if t.branch_cond and not t.branch_neg:
                return "cond", (t.branch_cond if self.lang == "en" else f"في حال {t.branch_cond}")
        preds = self.pred.get(t.id, [])
        if not preds:
            if self.extractor.start_event:
                return "start", self.extractor.start_event
            return None, ""
        names = [self.task_by_id[p].label for p in preds]
        if len(names) == 1:
            return "prev", names[0]
        sep = f" {self.L['or']} "
        return "prev_many", sep.join(names) if self.lang == "en" else " أو ".join(f"«{x}»" for x in names)

    def _end_paths(self, nid):
        """Names of decision paths right after this task that end the process ("if rejected")."""
        d, out = self.diagram, []
        for _, a, g in d.flows:
            if a == nid and d.nodes[g].kind == "xor":
                for fid, a2, b in d.flows:
                    if a2 == g and d.nodes[b].kind == "end":
                        out.append(d.flow_names.get(fid, ""))
        return [x for x in out if x]

    def _future(self, t: Task, follow=False):
        text = self._future_main(t, follow)
        ends = self._end_paths(t.id)
        if text and ends:
            if self.lang == "en":
                text += " " + " ".join(f"{e[0].upper() + e[1:]}, the process ends." for e in ends)
            else:
                text += " " + " ".join(f"و{e}، تنتهي العملية." for e in ends)
        return text

    def _future_main(self, t: Task, follow=False):
        L, nxt = self.L, self.succ.get(t.id, [])
        if not nxt:
            return None if follow else L["fut_end"].format(t=t.label)
        parts = []
        for nid, _ in nxt:
            s = self.task_by_id[nid]
            if s.pre:
                parts.append(("pre", s.label, s.pre))
                continue
            same_action = t.label.split()[0] == s.label.split()[0]
            shared = [] if same_action else [w for w in self._objects(t.label) if w in self._objects(s.label)]
            if shared:
                parts.append(("need", s.label, shared[0] if self.lang == "ar" else " ".join(shared[:2])))
            else:
                parts.append(("plain", s.label, ""))
        k, sname, val = parts[0]
        if len(parts) > 1:
            names = [p[1] for p in parts]
            sname = (L["either"].format(a=f" {L['or']} ".join(names)) if self.lang == "en"
                     else "إما " + " أو ".join(f"«{x}»" for x in names).strip("«»"))
            if self.lang == "ar":
                key = "fut_f_plain" if follow else "fut_plain"
                return L[key].format(t=t.label, s=" أو «".join(names).replace(" أو «", "» أو «"))
            k = "plain"
        key = {"pre": "fut_pre", "need": "fut_need", "plain": "fut_plain"}[k]
        if follow:
            key = key.replace("fut_", "fut_f_")
        c = val if not (k == "pre" and self.lang == "en") else val
        return L[key].format(t=t.label, s=sname, c=c, o=val)

    def _explain(self):
        L = self.L
        self.acts = {}
        for nid, t in self.task_by_id.items():
            stage = self._stage(nid)
            info = _Info(t.label, stage, list(self.cfg["strategies"].get(stage, ["condition"])))
            info.actor, info.source, info.sentence = t.actor, t.source, t.sentence
            if t.goal:
                info.goals = [t.goal]
            kind, c = self._cond_phrase(t)
            if c:
                info.conditions = [_Cond(c)]
            goal = L["goal"].format(t=t.label, g=t.goal) if t.goal else None
            cond = L[kind].format(t=t.label, c=c, p=c) if kind else None
            fut = self._future(t)
            info.explanations = {"goal": goal, "condition": cond, "future": fut}
            # compose: first available selected strategy leads, the others follow
            chosen = [s for s in info.strategies if info.explanations.get(s)]
            if not chosen:
                chosen = [s for s in ("goal", "condition", "future") if info.explanations.get(s)][:1]
            sentences = []
            for i, s in enumerate(chosen):
                if i == 0:
                    sentences.append(info.explanations[s])
                elif s == "goal":
                    sentences.append(L["goal_f"].format(g=t.goal))
                elif s == "condition":
                    sentences.append(L["cond_f"].format(c=c) if kind in ("cond", "start") else
                                     L["prev_f"].format(p=c) if kind == "prev" else info.explanations[s])
                else:
                    f = self._future(t, follow=True)
                    if f:
                        sentences.append(f)
            if t.actor:
                sentences.append(L["by"].format(a=t.actor))
            rules = self.task_rules.get(nid, [])
            if rules:
                sentences.append(L["rule"].format(r=_short_text(rules[0], 160)))
                info.rules = rules
            info.text = " ".join(sentences)
            self.acts[t.label if t.label not in self.acts else f"{t.label} ({nid})"] = info
            info.node_id = nid
        # decisions (gateways)
        self.decisions = {}
        for g, xor in self._decisions_src:
            prev = [self.task_by_id[p].label for p in self.pred_of_node(g)]
            paths = []
            for b, nm in self.reach(g):
                paths.append(L["path"].format(to=self.task_by_id[b].label, when=f"({nm})" if nm else "").strip())
            for fid, a, b in self.diagram.flows:           # a path that ends the process right away
                if a == g and self.diagram.nodes[b].kind == "end":
                    nm = self.diagram.flow_names.get(fid)
                    paths.append((f"the process ends ({nm})" if self.lang == "en" else f"تنتهي العملية ({nm})")
                                 if nm else ("the process ends" if self.lang == "en" else "تنتهي العملية"))
            if not paths:
                continue
            after = L["decision_after"].format(a=" / ".join(prev)) if prev else L["decision_start"]
            sep = "; " if self.lang == "en" else "؛ "
            self.decisions[g] = {"after": prev, "branches": [], "kind": "xor",
                                 "text": L["decision"].format(after=after, paths=sep.join(paths))}
        docs = {}
        for name, info in self.acts.items():
            docs[info.name] = info.text
        self.bpmn_xml = to_bpmn_xml(self.diagram, docs, self.title)

    def _content_words(self, text):
        if self.lang == "en":
            return {w for w in re.findall(r"[a-z]{4,}", text.lower()) if w not in EN_STOP}
        stop = {"التي", "الذي", "هذه", "هذا", "على", "إلى", "الى", "عن", "في", "من", "أن", "ان", "أو", "او", "ذلك", "بعد", "قبل",
                "عند", "حال", "كان", "كانت", "يكون", "تكون", "يجوز", "يشترط", "الجامعة", "مع", "كل", "غير", "لا", "ما", "التي"}
        out = set()
        for w in re.findall(r"[\u0621-\u064A]{3,}", text):
            w = re.sub(r"^(?:و|ف|ب|ل|ك)?(?:ال)", "", w)          # light stemming: drop conjunction + article
            if len(w) >= 3 and w not in stop:
                out.add(w)
        return out

    def _attach_rules(self):
        """Attach each rule sentence to the step it is about (most shared words); keep the rest as general rules."""
        self.task_rules, self.rule_rows = {}, []
        words = {nid: self._content_words(t.label + " " + t.source) for nid, t in self.task_by_id.items()}
        # words found in many steps ("the student", "the department") say nothing about which step a rule belongs to
        from collections import Counter
        freq = Counter(w for ws in words.values() for w in ws)
        common = {w for w, c in freq.items() if c >= max(3, len(words) // 4)}
        words = {nid: ws - common for nid, ws in words.items()}
        order = sorted(self.task_by_id.items(), key=lambda kv: kv[1].sentence)
        fixed = getattr(self.extractor, "rule_targets", None)
        for ri, r in enumerate(self.extractor.rules):
            if fixed is not None:                         # the AI reader says which step a rule governs
                t = fixed.get(ri)
                target = t.id if t is not None and t.id in self.task_by_id else None
                if target is not None:
                    self.task_rules.setdefault(target, []).append(r.sentence)
                self.rule_rows.append((r.n, r.sentence, self.task_by_id[target].label if target else ""))
                continue
            rw = self._content_words(r.sentence) - common
            target = None
            if order and r.n < order[0][1].sentence:
                target = order[0][0]                          # written before any step: a precondition of the procedure
            if target is None:
                before = [(nid, t) for nid, t in order if t.sentence <= r.n and r.n - t.sentence <= 3]
                if before and len(rw & words[before[-1][0]]) >= 1:
                    target = before[-1][0]                    # the step it follows in the text
            if target is None:
                best, score = None, 0
                for nid, tw in words.items():
                    sc = len(rw & tw)
                    if sc > score:
                        best, score = nid, sc
                if score >= 3:
                    target = best
            if target is not None:
                self.task_rules.setdefault(target, []).append(r.sentence)
                self.rule_rows.append((r.n, r.sentence, self.task_by_id[target].label))
            else:
                self.rule_rows.append((r.n, r.sentence, ""))

    def pred_of_node(self, nid):
        preds = []
        for fid, a, b in self.diagram.flows:
            if b == nid:
                if self.diagram.nodes[a].kind == "task":
                    preds.append(a)
                elif self.diagram.nodes[a].kind not in ("start",):
                    preds += self.pred_of_node(a)
        return preds

    def condition_violations(self):
        return []

    def to_dict(self):
        return {
            "title": self.title, "language": self.lang, "model_source": self.model_source,
            "start_event": self.extractor.start_event,
            "tasks": [{"task": i.name, "stage": i.stage, "actor": i.actor, "sentence": i.sentence,
                       "source": i.source, "goal": i.goals[0] if i.goals else "",
                       "condition": i.conditions[0].text if i.conditions else "",
                       "explanation": i.text, "all_explanations": i.explanations} for i in self.acts.values()],
            "decisions": {k: v["text"] for k, v in self.decisions.items()},
            "trace": [{"sentence": r.n, "text": r.sentence, "reading": r.reading} for r in self.trace],
            "rules": [{"sentence": n, "rule": t, "task": task} for n, t, task in self.rule_rows],
            "simplified": self.simplified,
        }


def read_text_file(path: str) -> str:
    """Plain text, Markdown or a Word .docx file (read without extra libraries)."""
    import os
    import zipfile

    from .errors import TextError, check_input_file
    path = check_input_file(path, "process description", (".txt", ".md", ".docx", ".text", ".pdf"), max_mb=50)
    if os.path.splitext(path)[1].lower() == ".pdf":
        try:
            import pypdf
        except ImportError as e:
            raise TextError("Reading PDF files needs the 'pypdf' package.", "Install it with: pip install pypdf", path) from e
        try:
            reader = pypdf.PdfReader(path)
            if reader.is_encrypted:
                try:
                    reader.decrypt("")
                except Exception:  # noqa: BLE001
                    raise TextError(f"The PDF is password-protected:\n{path}", "Remove the password and try again.", path)
            text = "\n".join((pg.extract_text() or "") for pg in reader.pages)
        except TextError:
            raise
        except Exception as e:  # noqa: BLE001
            raise TextError(f"The PDF could not be read:\n{path}\n({e.__class__.__name__})",
                            "Open it and save it again, or copy its text into a .txt file.", path) from e
        if not re.search(r"[A-Za-z\u0600-\u06FF]{3}", text):
            raise TextError(f"This PDF has no readable text (it may be a scanned image):\n{path}",
                            "Use a PDF with selectable text, or run it through OCR first.", path)
        return text
    if os.path.splitext(path)[1].lower() == ".docx":
        from lxml import etree
        try:
            with zipfile.ZipFile(path) as z:
                root = etree.fromstring(z.read("word/document.xml"))
        except zipfile.BadZipFile as e:
            raise TextError(f"The Word file is damaged or is not really a .docx file:\n{path}",
                            "Open it in Word and save it again as .docx, or copy the text into a .txt file.", path) from e
        except KeyError as e:
            raise TextError(f"The Word file has no document text:\n{path}", "Save it again from Word as .docx.", path) from e
        except etree.XMLSyntaxError as e:
            raise TextError(f"The Word file's text could not be read:\n{path}", "Save it again from Word as .docx.", path) from e
        ns = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
        paras = ["".join(t.text or "" for t in p.iter("{%s}t" % ns["w"])) for p in root.iter("{%s}p" % ns["w"])]
        text = "\n".join(p for p in paras if p.strip())
    else:
        text = None
        with open(path, "rb") as fb:
            head = fb.read(4)
        utf16 = head.startswith((b"\xff\xfe", b"\xfe\xff"))
        for enc in (("utf-16",) if utf16 else ("utf-8-sig", "cp1256", "latin-1")):
            try:
                with open(path, encoding=enc) as f:
                    text = f.read()
                break
            except (UnicodeDecodeError, UnicodeError):
                continue
        if text is None:
            raise TextError(f"The text file's encoding could not be read:\n{path}", "Save it as UTF-8 and try again.", path)
        if "\x00" in text[:2000]:
            raise TextError(f"This does not look like a text file:\n{path}",
                            "Choose a .txt, .md or .docx file with the process description.", path)
    if not text.strip():
        raise TextError(f"The process description is empty:\n{path}", "Write the process steps in the file first.", path)
    return text


def explain_text(text: str, cfg: dict | None = None, lang: str | None = None, title: str = "") -> TextModel:
    from .errors import TextError
    if text is None or not str(text).strip():
        raise TextError("The process description is empty.", "Write the process steps, one per sentence.")
    text = str(text)
    if len(text) > 2_000_000:
        raise TextError("The process description is very long (over 2 million characters).",
                        "Split it into separate process descriptions.")
    if not re.search(r"[A-Za-z\u0600-\u06FF]", text):
        raise TextError("The text contains no English or Arabic words.",
                        "This plugin reads process descriptions written in English or Arabic.")
    model = TextModel(text, cfg, lang, title)
    if not model.acts:
        raise TextError("No process steps were found in the text." if model.lang == "en" else
                        "لم يتم العثور على خطوات عملية في النص.",
                        "Describe each step as a sentence with an action, e.g. 'The clerk checks the application.' "
                        "or 'يقوم الموظف بمراجعة الطلب.'")
    return model


# ════════════════════════════════════════════════════════════ documents with several procedures
@dataclass
class Document:
    title: str
    lang: str
    models: list            # one TextModel per procedure
    skipped: list           # (section title, number of steps, number of rules) for sections that are not procedures
    notes: list = field(default_factory=list)    # how the document was read (AI model, cost, fallback)
    ai: dict = field(default_factory=dict)       # AI usage: model, tokens, cost, request id

    @property
    def single(self):
        return len(self.models) == 1


READERS = ("auto", "ai", "rules")


def _credit() -> str:
    from .about import credit_line
    return credit_line()


def explain_document(text: str, cfg: dict | None = None, lang: str | None = None, split: str = "auto",
                     reader: str = "rules", ai_model: str | None = None, api_key: str | None = None,
                     progress=None, ai_provider: str | None = None) -> Document:
    """Read a whole document and build its explainable models.

    reader: "rules" (offline, rule-based), "ai" (the AI chosen in Settings reads the text; errors are reported) or
    "auto" (the AI if one is set up, otherwise — or if the AI request fails — the rule-based reader)."""
    if reader not in READERS:
        reader = "rules"
    if reader in ("ai", "auto"):
        from . import ai_reader
        from .ai_model import models_from_ai, read_document
        from .errors import AIError
        if reader == "ai" or ai_reader.api_key(api_key, ai_provider):
            try:
                data, lng = read_document(str(text or ""), lang, provider=ai_provider, model=ai_model, key=api_key,
                                          progress=progress)
                doc = models_from_ai(data, str(text), cfg, lng)
                ai, en = doc.ai, doc.lang == "en"
                who = f"{ai.get('provider_label') or 'AI'} – {ai.get('model')}"
                if ai.get("cached"):
                    extra = " (saved reading, no new request)" if en else " (قراءة محفوظة، دون طلب جديد)"
                else:
                    cost = ai.get("cost_usd")
                    extra = (f" · {ai.get('input_tokens', 0):,} tokens in, {ai.get('output_tokens', 0):,} out, "
                             + (f"about ${cost:.3f}" if cost else "no charge")) if en else \
                        (f" · {ai.get('input_tokens', 0):,} رمز مُدخل، {ai.get('output_tokens', 0):,} رمز مُخرج، "
                         + (f"التكلفة نحو {cost:.3f}$" if cost else "دون تكلفة"))
                    if (ai.get("parts") or 1) > 1:
                        extra += (f" · sent in {ai['parts']} parts" if en else f" · أُرسل على {ai['parts']} أجزاء")
                doc.notes.append(("Read by AI: " if en else "قراءة بالذكاء الاصطناعي: ") + who + extra)
                return doc
            except AIError as e:
                if reader == "ai":
                    raise
                fallback = f"The AI reader could not be used ({e.message.splitlines()[0]}); the rule-based reader was used."
                if progress:
                    progress(fallback)
                doc = explain_document(text, cfg, lang, split, "rules")
                doc.notes.append(fallback)
                for m in doc.models:
                    m.warnings.append(fallback)
                return doc
    from .errors import TextError
    if text is None or not str(text).strip():
        raise TextError("The process description is empty.", "Write the process steps, one per sentence.")
    text = str(text)
    if len(text) > 2_000_000:
        raise TextError("The document is very long (over 2 million characters).", "Split it into smaller files.")
    if not re.search(r"[A-Za-z\u0600-\u06FF]", text):
        raise TextError("The text contains no English or Arabic words.",
                        "This plugin reads process descriptions written in English or Arabic.")
    cfg = cfg or {}
    lang = lang if lang in ("en", "ar") else detect_language(text)
    probe = Extractor(lang)
    paras = segment(text, lang, probe._has_action)
    heads = [p.text for p in paras[:12] if p.kind == "heading" or (p.kind == "fragment" and len(p.text.split()) >= 3)]
    named = re.compile(r"(?:إجراء|اجراء|عملية|سياسة|دليل|تعليمات|نظام|خطوات|procedure|process|policy|workflow|guideline)", re.I)
    doc_title = next((h for h in heads if named.search(h) and len(h.split()) >= 2), "") or \
        next((h for h in heads if len(h.split()) >= 3), heads[0] if heads else "")
    sections, cur = [], {"title": "", "paras": []}
    for p in paras:
        if p.kind == "heading":
            if cur["paras"] or cur["title"]:
                sections.append(cur)
            cur = {"title": p.text, "paras": [p]}
        else:
            cur["paras"].append(p)
    sections.append(cur)

    def no_steps_error(m):
        return TextError("No process steps were found in the text." if m.lang == "en" else
                         "لم يتم العثور على خطوات عملية في النص.",
                         "Describe each step as a sentence with an action, e.g. 'The clerk checks the application.' "
                         "or 'يقوم الموظف بمراجعة الطلب.'")

    proc_secs = [sec for sec in sections if sec["title"] and is_procedure_title(sec["title"])]
    manual = len(proc_secs) >= 2
    if split != "one" and sum(1 for sec in sections if sec["title"]) >= 2:
        models, skipped = [], []
        for sec in sections:
            body = [p for p in sec["paras"] if p.kind == "text"]
            if not body:
                continue
            if manual and sec not in proc_secs:
                skipped.append((sec["title"] or ("Introduction" if lang == "en" else "مقدمة"), None, None))
                continue
            m = TextModel(None, cfg, lang, sec["title"] or doc_title, paras=sec["paras"])
            if len(m.acts) >= 2:
                models.append(m)
            else:
                skipped.append((sec["title"] or ("Introduction" if lang == "en" else "مقدمة"),
                                len(m.acts), len(m.extractor.rules)))
        if len(models) >= 2:
            return Document(doc_title, lang, models, skipped)
    first_heading = next((p.text for p in paras if p.kind == "heading"), "")
    m = TextModel(None, cfg, lang, doc_title if doc_title and doc_title != first_heading else "", paras=paras)
    if not m.acts:
        raise no_steps_error(m)
    return Document(m.title, lang, [m], [])


def write_document_outputs(doc: Document, out_dir: str) -> list[tuple[str, str]]:
    """Write every procedure (report, BPMN, Markdown, JSON) and, for several procedures, an index page.
    Returns (path, label) pairs."""
    import json
    import os

    from .errors import OutputError, ensure_output_dir
    if doc.single:
        paths = write_outputs(doc.models[0], out_dir)
        labels = {"explainable_process.html": "Explainable process from text",
                  "explainable_process.bpmn": "Explainable BPMN from text",
                  "explainable_process.md": "Explanations from text", "explainable_process.json": "Text extraction data"}
        return [(p, labels.get(os.path.basename(p), os.path.basename(p))) for p in paths]
    ensure_output_dir(out_dir)
    out, rows = [], []
    for i, m in enumerate(doc.models, 1):
        sub = os.path.join(out_dir, f"{i:02d} " + (re.sub(r"[^\w\- ]+", "", m.title).strip()[:60] or "procedure"))
        paths = write_outputs(m, sub)
        for p in paths:
            if p.endswith((".html", ".bpmn")):
                kind = "report" if p.endswith(".html") else "BPMN"
                out.append((p, f"{i:02d} {m.title} – {kind}"))
        gws = sum(1 for n in m.diagram.nodes.values() if n.kind in ("xor", "and") and n.direction == "Diverging")
        rows.append((i, m.title, len(m.acts), gws, len(m.rule_rows), os.path.relpath(paths[0], out_dir),
                     os.path.relpath(paths[1], out_dir)))
    ar = doc.lang == "ar"
    T = {"h": "الإجراءات في هذا المستند" if ar else "Procedures in this document",
         "p": ("تم تقسيم المستند إلى إجراءات حسب العناوين. لكل إجراء نموذج BPMN قابل للتفسير وتقرير خاص به."
               if ar else "The document was split into procedures by its headings. Each has its own explainable BPMN model and report."),
         "cols": ("#", "الإجراء", "المهام", "البوابات", "القواعد", "التقرير", "BPMN") if ar else
                 ("#", "Procedure", "Tasks", "Gateways", "Rules", "Report", "BPMN"),
         "open": "فتح" if ar else "open",
         "skip": "أقسام لا تصف إجراءً (تعريفات أو قواعد فقط)" if ar else "Sections that do not describe a procedure (definitions or rules only)"}
    import html as H
    trs = "".join(f"<tr><td>{n}</td><td><b>{H.escape(t)}</b></td><td>{a}</td><td>{g}</td><td>{r}</td>"
                  f"<td><a href='{H.escape(rep)}'>{T['open']}</a></td><td><a href='{H.escape(bp)}'>.bpmn</a></td></tr>"
                  for n, t, a, g, r, rep, bp in rows)
    intro = "قسم تمهيدي (ليس إجراءً)" if ar else "introductory section (not a procedure)"
    skipped = "".join(f"<li>{H.escape(t)} — " + ((H.escape(r) if r else intro) if k is None else
                      f"{k} {'مهمة' if ar else 'task(s)'}, {r} {'قاعدة' if ar else 'rule(s)'}") + "</li>"
                      for t, k, r in doc.skipped)
    page = f"""<!DOCTYPE html><html lang="{doc.lang}" dir="{'rtl' if ar else 'ltr'}"><head><meta charset="utf-8">
<title>{H.escape(doc.title or T['h'])}</title><style>
body{{margin:0;font:16px/1.55 "Segoe UI",Tahoma,system-ui,sans-serif;color:#1d2330;background:#fafaf8}}main{{max-width:1000px;margin:0 auto;padding:32px 20px}}
h1{{font-size:26px;margin:0 0 6px}}p{{color:#5d6675}}table{{border-collapse:collapse;width:100%;background:#fff}}
td,th{{border:1px solid #e3e6ec;padding:8px 12px;text-align:start}}th{{background:#123c63;color:#fff;font-weight:600}}
a{{color:#2f6fde}}li{{color:#5d6675;margin:4px 0}}.note{{background:#eef3fb;border-radius:6px;padding:8px 12px;color:#123c63}}</style></head><body><main>
<h1>{H.escape(doc.title or T['h'])}</h1><p>{T['p']}</p>{"".join(f"<p class='note'>{H.escape(n)}</p>" for n in doc.notes)}<h2>{T['h']}</h2>
<table><tr>{''.join(f'<th>{c}</th>' for c in T['cols'])}</tr>{trs}</table>
{f"<h2>{T['skip']}</h2><ul>{skipped}</ul>" if skipped else ""}</main>
<footer dir="ltr" style="text-align:center;color:#8a94a6;font-size:12px;padding:16px 0">{H.escape(_credit())}</footer>
</body></html>"""
    try:
        idx = os.path.join(out_dir, "procedures_index.html")
        with open(idx, "w", encoding="utf-8") as f:
            f.write(page)
        js = os.path.join(out_dir, "document.json")
        with open(js, "w", encoding="utf-8") as f:
            from .about import generator
            json.dump({"title": doc.title, "language": doc.lang, "notes": doc.notes, "ai": doc.ai,
                       "generator": generator(),
                       "procedures": [m.to_dict() for m in doc.models],
                       "skipped_sections": [{"title": t, "tasks": k, "rules": r} for t, k, r in doc.skipped]},
                      f, ensure_ascii=False, indent=2)
    except OSError as e:
        raise OutputError(f"The index could not be written: {e.strerror or e}", "") from e
    return [(idx, "Procedures index"), (js, "Document extraction data")] + out


def write_outputs(model: TextModel, out_dir: str) -> list[str]:
    """Write the explainable process extracted from text: report, BPMN, Markdown and JSON."""
    from .errors import OutputError, ensure_output_dir
    from .report import UI, write_html
    ensure_output_dir(out_dir)
    try:
        return _write_outputs(model, out_dir, UI, write_html)
    except PermissionError as e:
        raise OutputError(f"A result file could not be written (it may be open in another program):\n{e.filename}",
                          "Close the file and run again.", e.filename) from e
    except OSError as e:
        raise OutputError(f"The results could not be written: {e.strerror or e}",
                          "Check that the drive has free space and is still connected.") from e


def _write_outputs(model, out_dir, UI, write_html):
    import json
    import os
    paths = []
    p = os.path.join(out_dir, "explainable_process.html")
    write_html(model, {}, p)
    paths.append(p)
    p = os.path.join(out_dir, "explainable_process.bpmn")
    with open(p, "w", encoding="utf-8") as f:
        f.write(model.bpmn_xml)
    paths.append(p)
    T = UI[model.lang]
    md = [f"# {model.title}", "", f"*{model.model_source}*", ""]
    for i in model.acts.values():
        md += [f"## {i.name}", f"*{T['stage'][i.stage]}*", "", i.text, ""]
        others = [(s, t) for s, t in i.explanations.items() if t and s not in i.strategies]
        if others:
            md += [f"- **{T['strat'][s]}:** {t}" for s, t in others] + [""]
    if model.decisions:
        md += [f"# {T['decision']}", ""] + [f"- {d['text']}" for d in model.decisions.values()] + [""]
    md += [f"# {T['trace']}", "", f"| # | {T['sentence']} | {T['reading']} |", "|---|---|---|"]
    md += [f"| {r.n} | {r.sentence.replace('|', '/')} | {r.reading.replace('|', '/')} |" for r in model.trace]
    from .about import credit_line, generator
    md += ["", "---", f"*{credit_line()}*"]
    p = os.path.join(out_dir, "explainable_process.md")
    with open(p, "w", encoding="utf-8") as f:
        f.write("\n".join(md) + "\n")
    paths.append(p)
    p = os.path.join(out_dir, "explainable_process.json")
    with open(p, "w", encoding="utf-8") as f:
        json.dump({**model.to_dict(), "generator": generator()}, f, ensure_ascii=False, indent=2)
    paths.append(p)
    return paths
