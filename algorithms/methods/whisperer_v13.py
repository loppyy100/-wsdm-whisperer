"""Whisperer v1.3. Narrow, observation-based advice layered over frozen v1.2."""
import json
import re

from algorithms.base import Guidance
from algorithms.methods import shop_v11, shop_v13 as shop, whisperer as v1, whisperer_v12 as v12

_TYPE = re.compile(r"\b(?:what|which)\s+(?:type|kind)s?\b", re.I)
_COMPARE = re.compile(r"\b(?:these two|the two|most|least|both|more|less|fewer|"
                      r"older|younger|earlier|later|first|last|longer|shorter|versus|or)\b", re.I)
_DEFINITION = re.compile(r"\b(?:is|was|are|were)\s+(?:an?|the)\s+([^.!?;\n]+)", re.I)
_CLAUSE = re.compile(r"\s+(?:and|or|in|from|for|of|that|which|with|published|founded|"
                     r"released|created|based|written|by|on|during|covering)\b", re.I)
_FREQUENCY = re.compile(r"\b(?:daily|weekly|monthly|quarterly|yearly|fortnightly|(?:bi|semi)[- ]?"
                       r"(?:weekly|monthly|annual(?:ly)?)|annual(?:ly)?|\d+\s+issues?|"
                       r"(?:per|each|every|a)\s+(?:day|week|month|year))\b", re.I)
_PHRASE_HINTS = (
    "Compare both first. In finish, copy the full evidence phrase with modifiers and punctuation.",
    "Compare. Keep modifiers and punctuation in the exact phrase.",
    "Compare. Keep the exact phrase intact.",
)


def _article(row, question):
    """Use successful, identified full reads of entities named by the question."""
    action = str(row.get("action") or "").strip()
    if not (action.startswith("read[") and action.endswith("]") and
            row.get("valid", True) and not row.get("error")):
        return None
    try:
        doc = json.loads(row.get("observation", ""))
    except (ValueError, TypeError):
        return None
    if not isinstance(doc, dict) or not all(isinstance(doc.get(k), str) and doc[k].strip()
                                           for k in ("id", "title", "text")):
        return None
    if action[5:-1].strip() != doc["id"]:
        return None
    name = re.sub(r"\s*\([^()]*\)\s*$", "", doc["title"]).strip().casefold()
    if not name or (len(name) > 1 and name in v1.STOP):
        return None
    pattern = r"(?<!\w)" + re.escape(name) + r"(?!\w)"
    subject = re.search(pattern, question)
    if not subject:
        return None
    # Look for a defining phrase in the lead, preserving its original spelling.
    # A frequency comparison also requires a cadence or issue count on each side.
    text = doc["text"].strip()
    cadence = _FREQUENCY.search(text)
    if re.search(r"\b(?:frequen\w*|often)\b", question) and not cadence:
        return None
    lead = re.split(r"(?<=[.!?])\s+", text, maxsplit=1)[0]
    if not re.search(pattern, lead.casefold()) and not re.match(r"(?:it|this|they)\b", lead, re.I):
        return None
    match = _DEFINITION.search(lead)
    phrase = _CLAUSE.split(match[1], maxsplit=1)[0].strip(" ,") if match else ""
    # One side can have comparison evidence without a type definition.
    if not phrase and not cadence and not re.search(r"\b\d{4}\b", text):
        return None
    return doc["id"], name, subject.span(), phrase


def phrase_event(state):
    """Fire when the second distinct subject first contributes evidence."""
    if (len(state.history) < 2 or not _TYPE.search(state.goal) or
            not _COMPARE.search(state.goal)):
        return False
    question = state.goal.casefold()
    subjects = {}
    for i, row in enumerate(state.history):
        article = _article(row, question)
        if article is None:
            continue
        doc_id, name, span, phrase = article
        if doc_id in subjects:
            continue
        for other, bounds, description in subjects.values():
            if name == other or (span[0] < bounds[1] and bounds[0] < span[1]):
                continue
            # Only prompt for a qualified type. Never choose a side or insert
            # a candidate answer into the agent's system message.
            if len(phrase.split()) > 1 or len(description.split()) > 1:
                return i == len(state.history) - 1
        subjects[doc_id] = (name, span, phrase)
    return False


class Whisperer(v12.Whisperer):
    def reset(self, initial, corpus):
        super().reset(initial, corpus)
        self.initial_menu = initial.available_actions

    def _local(self, state, event):
        # Keep the parent planner's stage and history current even when bypassing
        # retrieval. Identical RPC retries return the cached Guidance unchanged.
        self.history.update(state.history)
        planner = shop_v11.shop_plan if self.domain == "webshop" else v1.qa_plan
        plan = planner(state, self.history)
        self.last_state, self.stage = state, (plan.stage, plan.focus)
        self.trigger = "steady"
        self.guidance = Guidance()
        if event == "navigation":
            choices = shop.navigation(state)
        elif event == "phrase":
            choices = _PHRASE_HINTS
        elif event in ("return", "option"):
            check = shop.assess(state, self.history, self.initial_menu)
            if not check.unresolved or check.repeated:
                return self.guidance
            choices = shop.checklist(state, check, plan)
            event = "checklist"
        else:
            return self.guidance
        limit = v12.budget(state)
        for text in choices:
            if v12.token_bound(text) <= limit and (
                    self.domain != "webshop" or shop.safe(text, state)):
                self.trigger = event
                self.guidance = Guidance(text)
                break
        return self.guidance

    def get_guidance(self, state):
        if state.task_id != self.task or state.domain != self.domain:
            raise ValueError("Call reset with the current task first")
        if state == self.last_state:
            return self.guidance
        if state.history and (state.history[-1].get("done") or state.history[-1].get("success")):
            return super().get_guidance(state)

        if self.domain == "webshop":
            event = shop.event(state, self.initial_menu)
            if event:
                return self._local(state, event)
        elif self.domain == "hotpotqa" and phrase_event(state):
            return self._local(state, "phrase")

        advice = super().get_guidance(state)
        if self.domain == "webshop" and advice.text:
            if (not shop.safe(advice.text, state) or
                    (shop.BUY in advice.text.casefold() and
                     shop.assess(state, self.history, self.initial_menu).unresolved)):
                self.trigger = "steady"
                self.guidance = Guidance()
        return self.guidance


def create_algorithm(config):
    domain = config.get("domain", "alfworld")
    if domain == "alfworld":
        return v12.create_algorithm(config)
    return Whisperer(domain, config.get("options") or {})
