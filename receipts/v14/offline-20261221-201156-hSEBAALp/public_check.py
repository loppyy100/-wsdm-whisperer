"""Extra pre-action coverage without any threshold changes or environment steps."""
from collections import Counter
from dataclasses import replace
import json
from pathlib import Path
from unittest.mock import patch

from algorithms import create_algorithm
from algorithms.base import PlanningInput
from algorithms.methods import whisperer_v12 as v12, whisperer_v13 as v13, whisperer_v14 as v14
from environments import load_trajectories
from tools.dev import DOMAINS, ROOT, digest, read, write
from tools.probe_v11 import replay
from tools.replay_v12 import TOKENIZER, MODEL, token_counts
from tools.verify_v14 import METHOD

OUT = Path(__file__).resolve().parent


def public_check(domain):
    baseline = read(ROOT / "receipts/v12/public-check.json")["domains"][domain]
    rows, meta = load_trajectories(ROOT / "data" / domain)
    if meta["corpus_sha256"] != baseline["corpus_sha256"]:
        raise ValueError("Different public library")
    alg = create_algorithm(ROOT / METHOD, domain=domain, options={"mode": "bm25"})
    alg.prepare(rows)
    guidance = alg.get_guidance
    texts = set()
    changes = Counter()
    if domain == "webshop":
        old = v13.create_algorithm(dict(domain=domain, options={"mode": "bm25"}))
        old.prepare(rows)

    def observe(state):
        new_call = alg.last_state != state
        result = guidance(state)
        if domain == "webshop" and new_call:
            if not state.history:
                old.reset(state, rows)
            prior = old.get_guidance(state)
            if prior != result:
                if not result.text and "search[" in prior.text and not v14.safe(prior.text, state):
                    key = "search_clickability_unknown" if state.history else "start_search_unavailable"
                    changes[key] += 1
                else:
                    changes["other"] += 1
        if v14.token_bound(result.text) > v12.budget(state):
            raise ValueError("Over budget")
        if domain == "webshop" and not v14.safe(result.text, state):
            raise ValueError("Unlisted control")
        texts.add(result.text)
        return result

    # Only the replay helper is used. The old threshold sensitivity driver is never called.
    with patch.object(alg, "get_guidance", observe):
        check = replay(alg, rows, domain)
    if check["pre_action_states"] != baseline["states"]:
        raise ValueError("Different pre-action state count")
    counts = token_counts(sorted(texts), TOKENIZER, MODEL)
    if any(actual > v14.token_bound(text) for text, actual in counts.items()):
        raise ValueError("Qwen token bound exceeded")
    same = check["guidance_sha256"] == baseline["guidance_sha256"]
    if domain == "alfworld" and not same:
        raise ValueError("ALFWorld guidance or source changed")
    return dict(**meta, threshold=alg.threshold, states=check["pre_action_states"],
                guidance_sha256=check["guidance_sha256"], matches_v12_digest=same,
                peak_qwen_tokens=max(counts.values()), observed=check["observed"],
                unique_nonempty=sum(bool(t) for t in texts), bound_violations=0,
                **({"webshop_differences_from_v13": changes} if domain == "webshop" else {}))


def successful_path():
    previous, = (ROOT / "receipts/v12").glob("live-cpu-*")
    record = read(previous / "manifest.json")
    rows, _ = load_trajectories(ROOT / "data/alfworld")
    alg = create_algorithm(ROOT / METHOD, domain="alfworld", options={"mode": "bm25"})
    alg.prepare(rows)
    state = None
    calls = []
    for path in sorted(previous.glob("call-*.json")):
        prior = read(path)
        if state is None:
            start = json.loads(prior["request_messages"][1]["content"])
            state = PlanningInput(record["task_id"], start["goal"], start["observation"],
                                  tuple(start["available_actions"]), (), "alfworld")
            alg.reset(state, rows)
        hint = alg.get_guidance(state)
        if (hint != alg.get_guidance(state) or hint.text != prior["guidance"] or
                list(hint.retrieved_ids) != prior["retrieved_ids"] or alg.trigger != prior["trigger"]):
            raise ValueError("Successful ALFWorld path changed")
        calls.append(dict(file=str(path.relative_to(ROOT)), sha256=digest(path), call=prior["call"],
                          matches_text_and_ids=True, trigger=alg.trigger))
        event = dict(prior["tool_result"], before=state.observation, action=prior["action"], valid=prior["valid"])
        state = replace(state, observation=event["observation"], available_actions=tuple(event["available_actions"]),
                        history=(*state.history, event))
    if len(calls) != 4 or not state.history[-1]["success"]:
        raise ValueError("Incomplete four-step path")
    return calls


report = dict(scope="BM25 public pre-action histories. ALFWorld and WebShop menus absent. HotpotQA menus "
                    "reconstructed from seen search IDs. Separate four-call ALFWorld fixed-history comparison.",
              method_sha256=digest(ROOT / METHOD), model_calls=0, domains={})
for domain in DOMAINS:
    report["domains"][domain] = public_check(domain)
    print(domain, report["domains"][domain], flush=True)
report["alfworld_successful_path"] = successful_path()
write(OUT / "public-check.json", report)
