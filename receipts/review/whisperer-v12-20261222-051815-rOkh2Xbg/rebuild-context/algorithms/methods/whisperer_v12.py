"""Whisperer v1.2. Short, event-driven guidance for the fixed agent."""
import re

from algorithms.base import Guidance
from algorithms.methods import shop_v11 as shop, whisperer as v1, whisperer_v11 as v11


MAX_TOKENS = 72
# Each of these space-prefixed whole words is a single token in the local Qwen
# vocabulary. Charge every other byte individually, including names and IDs.
# The offline smoke verifies this assumption without shipping a tokenizer.
ONE_TOKEN = frozenset("""
the a of in to and from if while on then when with as this is at an for until
after before new another other different use try keep take place hold look check
find search listed light lamp item first same next object destination option
choose only still route return result exact command go you need your goal action
failed change inspect evidence instead avoid location surface under available
commands progress verify examine alone query listing match every price requested
reach selected product title holding that previous again
Keep Find Try Use Then Next Search Check Look Hold turn it carry
""".split())


def token_bound(text):
    size = len(text.encode("utf-8"))
    return size - sum(len(w) for w in re.findall(r" ([A-Za-z]+)(?=[ .,]|$)", text)
                      if w in ONE_TOKEN)


def budget(state):
    """The interface exposes task history, but no model usage or context size."""
    size = len(state.goal) + len(state.observation)
    for row in state.history:
        size += len(row.get("before") or "") + len(row.get("action") or "")
        size += sum(map(len, row.get("available_actions") or ()))
    if not state.history or "available_actions" not in state.history[-1]:
        size += sum(map(len, state.available_actions))
    if len(state.history) >= 36 or size >= 32_000:
        return 30
    if len(state.history) >= 20 or size >= 16_000:
        return 48
    return MAX_TOKENS


def cycle(rows, history):
    """Return (period, extra steps) after two adjacent identical suffixes."""
    def signature(i):
        r = rows[i]
        # An unchanged product page can still record a successful selection.
        if r.op == "option":
            return i
        menu = tuple(sorted(history[i].get("available_actions") or ()))
        return (r.action.casefold(), r.observation.strip(), r.failed, menu)

    # Bound the common case to the last twelve returns. Only extend an actual
    # cycle to determine when another reminder is due.
    for period in range(1, min(6, len(rows) // 2) + 1):
        same = 0
        while same + period < len(rows) and signature(-1-same) == signature(-1-same-period):
            same += 1
        if same >= period:
            return period, same - period
    return 0, 0


def explore(state, history, rotation, *, light=False):
    """Offer a fresh listed route, never a guessed object location."""
    routes = [a for a in state.available_actions
              if a.casefold().startswith(("open ", "go to "))
              and a.casefold() not in history.actions]
    if not routes:
        return ""
    # For lights search surfaces first, without asserting where a lamp is.
    if light:
        routes.sort(key=lambda a: not re.search(r"(?:desk|table|dresser|shelf) \d+$", a))
    else:
        routes.sort(key=lambda a: (not a.startswith("open "), "drawer" in a))
    return routes[rotation % len(routes)]


def alf_choices(state, history, plan, blocked, rotation):
    item, dest = v1.alf_slots(state.goal)
    lamp = v1.family(state.domain, state.goal) == "lamp"
    focus = plan.focus
    if blocked and focus.casefold() in history.actions:
        focus = ""
    if focus:
        if lamp and plan.stage.startswith("switch on "):
            held = plan.stage.partition("while holding ")[2]
            yield f'Keep {held} in hand. Try "{focus}" and verify the light.'
        yield f'Try "{focus}" if still listed. Check the result.'
        yield f'Try "{focus}".'
    if lamp and plan.stage.startswith("switch on "):
        held = plan.stage.partition("while holding ")[2]
        route = explore(state, history, rotation, light=True)
        if route:
            yield (f'Keep {held}. Look for the {dest}. Try "{route}". '
                   'Use the lamp when listed. Checking the object alone cannot turn it on.')
            yield f'Keep {held}. Try "{route}" to find the {dest}. Use the lamp when listed.'
            yield f'Keep {held}. Find {dest}. Try "{route}".'
            yield f'Find {dest}. Try "{route}".'
        yield f"Keep {held}. Use the {dest} when listed."
        yield f"Keep {item}. Find {dest}."
        yield f"Find {dest}."
    elif lamp and plan.stage.startswith("locate "):
        if plan.phrases["use"].startswith("verify"):
            yield f"Leave the light on. Find and take the {item}."
        elif not blocked:
            yield f"Find and take the {item} first. Then use the {dest} while holding it."
    if blocked and not focus and not plan.stage.startswith("inspect "):
        route = explore(state, history, rotation)
        if route:
            yield f'To {plan.stage}, try "{route}".'
    if not blocked or focus:
        yield plan.next_step
    yield f"Next, {plan.stage}."


def choices(state, history, plan, blocked, rotation):
    if state.domain == "alfworld":
        yield from alf_choices(state, history, plan, blocked, rotation)
    else:
        # Keep v1.1's evidence checks and conditional wording. Never truncate
        # an identifier or remove a purchase condition to make a hint fit.
        if blocked and (not plan.focus or plan.focus.casefold() in history.actions):
            if state.domain == "webshop":
                yield "Check another listing against the requested features and price."
            else:
                yield "Search for a different entity from the question or read new evidence."
        elif plan.focus.casefold() == "click[buy now]":
            yield plan.next_step
            yield "Recheck the selected options and price."
        else:
            yield plan.next_step
            yield f"Next, {plan.stage}."
    if blocked:
        yield "Try another route."


class Whisperer(v11.Whisperer):
    """Keep v1.1 preparation, retrieval gates and domain-specific state tracking."""

    def get_guidance(self, state):
        if state.task_id != self.task or state.domain != self.domain:
            raise ValueError("Call reset with the current task first")
        if state == self.last_state:
            return self.guidance

        flags = self.history.update(state.history)
        planner = {"alfworld": v11.alf_plan, "webshop": shop.shop_plan, "hotpotqa": v1.qa_plan}
        plan = planner[self.domain](state, self.history)
        stage = (plan.stage, plan.focus)
        rows = self.history.rows
        previous = rows[-1].op if rows else "start"
        period, extra = cycle(rows, state.history)
        first = self.last_state is None or "rewind" in flags
        changed = stage != self.stage
        page = (self.domain == "webshop" and not first and previous != "option"
                and state.observation != self.last_state.observation
                and (plan.results_page or previous in {"page", "search", "inspect"}))
        self.last_state, self.stage = state, stage
        self.guidance = Guidance()
        self.trigger = "steady"
        if state.history and (state.history[-1].get("done") or state.history[-1].get("success")):
            return self.guidance

        prefix, rotation = "", 0
        if period:
            # A persistent cycle is one event. Space out reminders and rotate
            # the unused alternatives instead of repeating the same advice.
            stride = max(4, 2 * period)
            if extra % stride:
                return self.guidance
            rotation = 1 + extra // stride
            self.trigger, prefix = f"loop-{period}", "Loop. "
        elif rows and rows[-1].failed:
            self.trigger, prefix = "invalid", "Failed. "
        elif first or changed or page or "option" in flags:
            self.trigger = ("start" if first else "subgoal" if changed else
                            "page" if page else "option")
        else:
            return self.guidance

        # Ordinary hints require a relevant demonstration. A detected failure
        # can stand on local evidence alone, without citing an unrelated ID.
        ids, example = (), ""
        if not prefix:
            match = self.memory.retrieve(state, previous, self.threshold)
            if self.domain == "alfworld" and v1.family(state.domain, state.goal) == "lamp":
                match = v11.lamp_path(plan, match)
            path = v1.worked_path(match, plan.phrases) if match else ""
            if not path:
                return self.guidance
            ids = (match.source,)
            if not rows and not plan.focus and self.domain == "alfworld":
                example = f"A similar task used this sequence. {path.capitalize()}."
        limit = budget(state)
        for hint in choices(state, self.history, plan, bool(prefix), rotation):
            text = prefix + hint
            if example and token_bound(f"{text} {example}") <= limit:
                text = f"{text} {example}"
            if token_bound(text) <= limit:
                self.guidance = Guidance(text, ids)
                break
        return self.guidance


def create_algorithm(config):
    return Whisperer(config.get("domain", "alfworld"), config.get("options") or {})
