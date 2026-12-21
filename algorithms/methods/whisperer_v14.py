"""Whisperer v1.4. Strengthen a few local instructions over the frozen v1.3 planner."""
import re

from algorithms.base import Guidance
from algorithms.methods import shop_v13, shop_v14, whisperer as v1, whisperer_v13 as v13
from algorithms.methods import whisperer_v12 as v12


_FINISH = (
    "Finish with ONLY the shortest exact evidence phrase copied from the text, including "
    "hyphenated modifiers. No sentence, no explanation. Format: finish[<exact phrase>].",
    "ONLY the shortest exact phrase with hyphenated modifiers. No sentence or explanation. "
    "Use finish[<exact phrase>].",
)
# Like v1.2, charge each byte except verified space-prefixed whole words.
# Both fixed instructions and these additional words are checked with llama-tokenize offline.
_WORDS = v12.ONE_TOKEN | frozenset("""
unavailable here features buy now reviews description attributes Valid valid clicks
back prev repeat Do not Before buying Selected none options Price No Only are click read
color size style scent quantity all requirements
""".split())


def token_bound(text):
    if text in _FINISH:
        return 34 if text == _FINISH[0] else 24
    words = re.findall(r" ([A-Za-z]+)(?=[ .,=\[\]]|$)", text)
    return len(text.encode()) - sum(len(w) for w in words if w in _WORDS)


def invalid(row):
    return row.get("valid") is False or bool(row.get("error"))


def repeat_risk(state, initial_menu):
    last = state.history[-1]
    action = last.get("action")
    if not invalid(last) or not isinstance(action, str) or not action.strip():
        return False
    # Do not change ALFWorld's ordinary single failures or its valid-action cycles.
    if state.domain == "alfworld":
        return (len(state.history) >= 2 and invalid(state.history[-2])
                and state.history[-2].get("action") == action)
    previous = state.history[-2].get("available_actions") if len(state.history) > 1 else initial_menu
    return (last.get("before") == state.observation or
            (previous is not None and set(previous) == set(state.available_actions)))


def alternatives(state, focus):
    """Offer one executable action. Never use a purchase as a recovery step."""
    failed = state.history[-1]["action"].strip().casefold()
    menu = state.available_actions
    if state.domain == "webshop":
        order = [*shop_v14.returns(menu), focus, *menu]
    else:
        order = [focus, *menu]
    for cmd in dict.fromkeys(order):
        if (cmd and cmd in menu and cmd.casefold() not in (failed, shop_v13.BUY)
                and "\n" not in cmd and "\r" not in cmd):
            yield cmd
    if state.domain == "hotpotqa" or (
            state.domain == "webshop" and state.history[-1].get("search_available") is True):
        # Both free-text adapters can have an empty menu. Use actual goal words.
        terms = v1.terms(state.goal)
        for length in (3, 2, 1):
            query = " ".join(terms[:length])
            cmd = f"search[{query}]"
            if query and cmd.casefold() != failed and query not in {"query", "keywords", "keyword"}:
                yield cmd


def recovery(state, focus):
    failed = state.history[-1]["action"].strip()
    if "\n" in failed or "\r" in failed:
        return
    first = None
    for action in alternatives(state, focus):
        first = first or action
        yield f"STOP. Do not repeat {failed}. Next use {action}."
        yield f"Do not repeat {failed}. Use {action}."
    # If a very long input cannot fit verbatim, keep the next command intact.
    if first:
        yield f"Do not repeat the failed action. Use {first}."
    yield f"Do not repeat {failed}. Check available actions."


def safe(text, state):
    """An unavailable command can appear only as the exact rejected action in a veto."""
    if state.domain != "webshop":
        return True
    if state.history and invalid(state.history[-1]):
        action = str(state.history[-1].get("action") or "").strip()
        for prefix in ("STOP. Do not repeat ", "Do not repeat "):
            lead = f"{prefix}{action}. "
            if text.startswith(lead):
                text = text[len(lead):]
                break
    return shop_v13.safe(text, state)


class Whisperer(v13.Whisperer):
    def get_guidance(self, state):
        if (state.task_id == self.task and state.domain == self.domain and state != self.last_state
                and state.history and not state.history[-1].get("done") and not state.history[-1].get("success")):
            if repeat_risk(state, self.initial_menu):
                return self._local(state, "repeat-invalid")
            if self.domain == "webshop":
                event = shop_v14.transition(state, self.initial_menu)
                if event:
                    return self._local(state, event)
        # Includes task checks, idempotent retries, terminal states, paired reads,
        # detail/option transitions and the v1.2 fallback for routine states.
        return super().get_guidance(state)

    def _local(self, state, event):
        if self.domain == "alfworld":
            # Let the original planner maintain the stage and cycle history.
            super().get_guidance(state)
        else:
            # The parent's steady path updates the history and stage without retrieval.
            super()._local(state, "steady")
        if event == "repeat-invalid":
            texts = recovery(state, self.stage[1])
        elif event == "navigation":
            texts = shop_v14.navigation(state, self.initial_menu)
        elif event in ("inspect", "return", "option"):
            texts = shop_v14.checklist(state, self.history, self.initial_menu, entered=event == "inspect")
            event = "checklist"
        elif event == "phrase":
            texts = _FINISH
        else:
            return self.guidance
        limit = v12.budget(state)
        for text in texts:
            if token_bound(text) <= limit and safe(text, state):
                self.trigger = event
                self.guidance = Guidance(text)
                break
        return self.guidance


def create_algorithm(config):
    return Whisperer(config.get("domain", "alfworld"), config.get("options") or {})
