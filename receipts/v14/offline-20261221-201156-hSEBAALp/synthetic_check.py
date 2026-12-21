"""Count all actual v1.4 hints exercised in unit tests with the offline tokenizer."""
import unittest
from pathlib import Path
from unittest.mock import patch
from algorithms.methods import whisperer_v14 as method, whisperer_v12 as base
from tests import test_v14
from tools.dev import write
from tools.replay_v12 import TOKENIZER, MODEL, token_counts

records = {}
load = test_v14.create_algorithm


def track(path, **kwargs):
    alg = load(path, **kwargs)
    if path != test_v14.METHOD:
        return alg
    original = alg.get_guidance
    def observe(state):
        hint = original(state)
        if hint.text:
            key = (state.domain, alg.trigger, base.budget(state), hint.text)
            records[key] = dict(domain=state.domain, event=alg.trigger, text=hint.text,
                                budget=base.budget(state), bound=method.token_bound(hint.text))
        return hint
    alg.get_guidance = observe
    return alg


with patch.object(test_v14, "create_algorithm", track):
    suite = unittest.defaultTestLoader.loadTestsFromModule(test_v14)
    result = unittest.TextTestRunner().run(suite)
    assert result.wasSuccessful()
assert records
counts = token_counts([k[-1] for k in records], TOKENIZER, MODEL)
values = []
for obj in records.values():
    obj["tokens"] = counts[obj["text"]]
    assert obj["tokens"] <= obj["bound"] <= obj["budget"], obj
    values.append(obj)
print(len(counts), "unique nonempty hints,",len(values),"distinct test cases checked")
write(Path(__file__).with_name("synthetic-hints.json"), values)
