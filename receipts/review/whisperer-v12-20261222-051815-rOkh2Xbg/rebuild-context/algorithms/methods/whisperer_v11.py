"""Team loop v1.1. Reuse v1 retrieval and prompts without changing the baseline."""
from dataclasses import replace
import logging
from pathlib import Path
import re

import numpy as np

from algorithms.baselines.dense_static import validate_corpus
from algorithms.methods import whisperer as v1
from algorithms.methods import shop_v11 as shop


class ShopMemory(v1.Memory):
    """Weight the combined episode and best-step rank by observed episode reward."""
    def __init__(self, corpus, domain, encoder):
        normalized = []
        self.rewards = tuple(shop.reward(row) for row in corpus)
        # Unlabelled rows retain their original retrieval score.
        self.utility = np.asarray([1. if r is None else r for r in self.rewards], dtype=np.float32)
        for row in corpus:
            # Correct ambiguous ten-character option names in both paths and step contexts.
            actions = ["click[option]" if shop.operation(a, before) == "option" else a
                       for a, before in zip(row["actions"], row["observations"])]
            normalized.append({**row, "actions":actions})
        super().__init__(normalized, domain, encoder)

    def retrieve(self, state, previous, threshold):
        query = v1.context(state.goal, state.observation, previous)
        vector = self.encoder.encode([v1.QUERY_PREFIX + query])[0] if self.encoder else None
        eligible = self.allowed & (self.confidence >= threshold) & (self.utility > 0)
        ranks, _ = self.steps.rank(query, vector, eligible[self.parents])
        best = np.zeros_like(self.prior)
        np.maximum.at(best, self.parents, ranks)
        combined = (self.prior + best) * eligible * self.utility
        if not combined.any():
            return None
        parent = int(combined.argmax())
        positions = np.flatnonzero(self.parents == parent)
        step = positions[ranks[positions].argmax()]
        return v1.Match(self.ids[parent], self.paths[parent], self.offsets[step])


_DEVICES = {"heat":"microwave", "clean":"(?:sinkbasin|bathtubbasin)", "cool":"fridge"}


def confirmation(row):
    """Return the confirmed object (lamp for use), or an empty string on ambiguity."""
    action, obs = row.action.casefold(), row.observation.casefold().strip()
    if row.failed or not obs or obs == row.before.casefold().strip():
        return ""
    if row.op in _DEVICES:
        parts = re.fullmatch(rf"{row.op} (.+ \d+) with ({_DEVICES[row.op]} \d+)", action)
        if not parts:
            return ""
        expected = f"You {row.op} the {parts[1]} using the {parts[2]}."
    elif row.op == "use":
        parts = re.fullmatch(r"use ((?:desk|floor)?lamp \d+)", action)
        if not parts:
            return ""
        expected = f"You turn on the {parts[1]}."
    else:
        return ""
    return parts[1] if obs.rstrip(".") == expected.casefold().rstrip(".") else ""


def alf_plan(state, history):
    kind = v1.family(state.domain, state.goal)
    if kind not in _DEVICES and kind != "lamp":
        return v1.alf_plan(state, history)
    # v1 advances on valid commands. Supply only confirmed transitions to that tracker.
    verified = v1.History()
    verified.failed = history.failed
    held, light = "", ""
    item, dest = v1.alf_slots(state.goal)
    for row in history.rows:
        if not row.failed:
            if row.op == "take":
                held = row.action.casefold()[5:].split(" from ")[0]
            elif row.op == "place":
                held = ""
            elif row.op in _DEVICES:
                if not held or confirmation(row) != held:
                    row = replace(row, failed=True)
            elif row.op == "use" and row.action.casefold().startswith(f"use {dest} "):
                light = confirmation(row)
        verified.rows.append(row)
    plan = v1.alf_plan(state, verified)
    if kind != "lamp":
        phrases = dict(plan.phrases)
        phrases[kind] += " and verify the returned change"
        if kind == "clean" and plan.stage == f"clean {held}":
            basin = next((a for a in state.available_actions if re.fullmatch(
                rf"clean {re.escape(held)} with bathtubbasin \d+", a.casefold())
                and a.casefold() not in history.failed.get(state.observation, ())), "")
            if basin:
                plan = replace(plan, focus=basin,
                               next_step=f"If still listed, use “{basin}”. Verify the returned change.",
                               pitfall="Confirm the same object was cleaned before delivery.")
            phrases[kind] = f"clean the same {item} at a listed basin and verify the returned change"
        return replace(plan, phrases=phrases)
    # Demonstrations may start with the switch. Express a single consistent procedure.
    holding = held.rsplit(" ", 1)[0] == item
    if light:
        tip = plan.next_step
        if holding:
            tip = f"Check the task status with {held} in the light. Avoid toggling {light} again."
            plan = replace(plan, stage=f"inspect {held} under the confirmed light", focus="")
        return replace(plan, next_step=tip, pitfall="Leave the confirmed light on.",
                       phrases={"take":f"take {item}", "use":"verify the light is still on"})
    if holding:
        plan = replace(plan, stage=f"switch on {dest} while holding {held}")
    return replace(plan, verify=f"Confirm pickup of {item}. Check for an explicit turn-on observation for {dest}.",
                   phrases={"take":f"take {item}",
                            "use":f"use {dest} while holding {item} and verify the light"})


def lamp_path(plan, match):
    if not match:
        return None
    # A matched use → take trajectory is valid in the world. The rendered procedure
    # explicitly requires holding the item, so present the pickup first.
    stages = ("take", "use")
    if plan.stage.startswith(("inspect ", "switch on ")):
        stages = ("use",)
    return replace(match, path=stages, offset=0)


class Whisperer(v1.Whisperer):
    def __init__(self, domain, options):
        super().__init__(domain, options)
        self.requested_mode = self.mode
        self.fallback_reason = None

    def prepare(self, corpus):
        self.task = self.memory = None
        validate_corpus(corpus)
        if self.mode == "hybrid" and self.encoder is None:
            try:
                for file in ("tokenizer.json", "onnx/model.onnx"):
                    if not (Path(self.model_path) / file).is_file():
                        raise FileNotFoundError(f"Missing BGE asset {file}")
                self.encoder = v1.BGE(self.model_path, self.batch, self.threads)
            except (ImportError, OSError) as exc:
                self.mode = "bm25"
                self.fallback_reason = f"{type(exc).__name__} {exc}"
                logging.getLogger(__name__).warning(
                    "BGE UNAVAILABLE [%s] — FALLING BACK TO BM25 ONLY. %s",
                    self.domain, self.fallback_reason)
        memory = ShopMemory if self.domain == "webshop" else v1.Memory
        self.memory = memory(corpus, self.domain, self.encoder)

    def reset(self, initial, corpus):
        super().reset(initial, corpus)
        if self.domain == "webshop":
            self.history = shop.ShopHistory()

    def get_guidance(self, state):
        if self.domain == "hotpotqa":
            return super().get_guidance(state)
        if state.task_id != self.task or state.domain != self.domain:
            raise ValueError("Call reset with the current task first")
        flags = self.history.update(state.history)
        key = (len(state.history), state.observation, state.available_actions)
        if not flags and self.last_state == key:
            return self.guidance
        previous = self.history.rows[-1].op if self.history.rows else "start"
        match = self.memory.retrieve(state, previous, self.threshold)
        shopping = self.domain == "webshop"
        lamp = not shopping and v1.family(self.domain, state.goal) == "lamp"
        plan = shop.shop_plan(state, self.history) if shopping else alf_plan(state, self.history)
        if lamp:
            match = lamp_path(plan, match)
        if self.last_state is None:
            flags.add("start")
        else:
            if self.stage != (plan.stage, plan.focus):
                flags.add("subgoal")
            changed = state.observation != self.last_state[1]
            if shopping and changed and (previous in {"search", "page", "inspect"} or plan.results_page):
                flags.add("page")
            if changed and previous != "option" and self.history.failed.get(state.observation):
                flags.add("repeat")
        self.last_state, self.stage = key, (plan.stage, plan.focus)
        self.trigger = "+".join(sorted(flags)) if flags else "steady"
        if flags:
            warning = self.history.warning(state.observation, flags)
            hint = "" if lamp else v1.rule_hint(self.rules, plan.phrases, previous)
            self.guidance = v1.synthesize(state, plan, match, warning, hint)
        return self.guidance


def create_algorithm(config):
    return Whisperer(config.get("domain", "alfworld"), config.get("options") or {})
