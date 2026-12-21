"""Consolidate fixed-history and preservation checks without invoking a worker."""
import csv
from datetime import datetime
import json
from pathlib import Path
import re
import subprocess

from tools.dev import ROOT, read, digest, write
from tools.verify_v14 import TAG, OFFICIAL, METHOD

out = Path(__file__).resolve().parent
baseline = read(out / "before.json")
pinned = baseline["protected"]
assert __debug__ and all(digest(ROOT/p) == h for p,h in pinned.items())
for name, length in baseline["manifests"].items():
    path = ROOT / name
    assert len(path.read_text().splitlines()) == length
    subprocess.run(["sha256sum","--check","--quiet",path.name], cwd=path.parent, check=True)
for name in ["sources.sha256","model-check.sha256"]:
    subprocess.run(["sha256sum","--check","--quiet",out/name], cwd=ROOT, check=True)
host = read(out / "replay.json")
worker = read(out / "hybrid.json")
official = read(out / "docker/receipt.json")
build = read(out / "docker/build.json")
assert official["complete"] and official["dataset"] == "all"
assert official["preserved_images"] == baseline["images"]
assert official["images"]["algorithm"] == build["image_id"]
assert host["method"] == worker["method"] == official["method"] == METHOD
assert official["model_calls"] == host["model_calls"] == worker["model_calls"] == 0
assert host["sha256"] == worker["sha256"]
assert all(digest(ROOT / p) == h for p,h in build["image_checks"]["files"].items())
assert all(c["returncode"]==0 and c["passed"] for c in official["checks"].values())
tags = ["loop-whisperer:v1.1","loop-whisperer:v1.2","loop-whisperer:v1.3",TAG,OFFICIAL]
actual = dict(zip(tags,(out/"verified-image-ids.txt").read_text().splitlines(),strict=True))
assert actual == {**baseline["images"], TAG:build["image_id"]}
assert host["calls"] == worker["calls"] == 62
public = read(out / "public-check.json")
tests = (out / "tests.log").read_text()
assert tests.strip().endswith("OK") and "Ran 108 tests" in tests
assert len(re.findall(r"^test_.*\(test_v14\..+\) \.\.\. ok$",tests,re.M)) == 19
synthetic = read(out / "synthetic-hints.json")
assert all(t["tokens"] <= t["bound"] <= t["budget"] for t in synthetic)
assert public["domains"]["alfworld"]["matches_v12_digest"]
assert sum(d["states"] for d in public["domains"].values()) == 18798
assert len(public["alfworld_successful_path"]) == 4
model_sha, tokenizer_sha = [line.split()[0] for line in (out / "model-check.sha256").read_text().splitlines()]
assert tokenizer_sha == host["tokenizer_sha256"] == worker["tokenizer_sha256"]
v13_record, = (ROOT/"receipts/v13").glob("live-*/integrity.json")
assert model_sha == read(v13_record)["gguf_sha256"]
domains = {}
with (out/"calls.csv").open("w",newline="",encoding="utf-8") as f:
    tab = csv.writer(f)
    tab.writerow(["domain","planning_request","blocked_in_original","previous_action","trigger","v13_text",
                  "v14_text","v13_tokens","v14_tokens","budget","retrieval_calls","retrieved_ids","hybrid_matches"])
    for domain in ("alfworld","webshop","hotpotqa"):
        data = worker["domains"][domain]
        calls = data["calls"]
        hybrid = data["hybrid"]
        assert host["domains"][domain] == {k:v for k,v in data.items() if k != "hybrid"}
        assert hybrid["image"] == build["image_id"] and not hybrid["fallback"] and hybrid["options"] == {}
        assert hybrid["matches_bm25"] == hybrid["duplicate_checks"] == len(calls)
        assert data["bm25"]["threshold"] == build["image_checks"]["instances"][domain]["threshold"]
        assert data["references"] == 1000
        differences = []
        for c in calls:
            assert c["tokens"] <= c["bound"] <= c["budget"]
            if c["v13"] != dict(text=c["text"], retrieved_ids=c["retrieved_ids"]):
                differences.append(c["call"])
                assert not c["retrieval_calls"] and not c["retrieved_ids"]
            tab.writerow([domain,c["call"],c["originally_blocked"],c["previous_action"],c["trigger"],
                          c["v13"]["text"],c["text"],c["v13_tokens"],c["tokens"],c["budget"],
                          c["retrieval_calls"],json.dumps(c["retrieved_ids"]),True])
        assert differences == {"alfworld":[],"webshop":[3,4,5,8,9,10,11],"hotpotqa":[5]}[domain]
        domains[domain] = dict(task=data["task"], inputs=len(calls), changed=differences,
                               nonempty=data["nonempty"], v13_tokens=sum(c["v13_tokens"] for c in calls),
                               v14_tokens=sum(c["tokens"] for c in calls),
                               v14_excluding_blocked=sum(c["tokens"] for c in calls if not c["originally_blocked"]),
                               peak_tokens=max(c["tokens"] for c in calls), gate=data["bm25"]["threshold"],
                               hybrid_verified=hybrid["matches_bm25"], hybrid_fallback=False,
                               duplicate_checks_per_mode=len(calls))
stamp=datetime.now().astimezone().isoformat(timespec="seconds")
integrity=dict(verified=stamp,checked_files=len(pinned),changed_files=[],images=actual,
               original_receipt_files=sum(p.startswith("receipts/") for p in pinned),
               prior_manifests=baseline["manifests"], manifest_entries=sum(baseline["manifests"].values()),
               prior_algorithm_sources=sum(p.startswith("algorithms/") for p in pinned),
               model_sha256=model_sha,tokenizer_sha256=tokenizer_sha,documentation_sha256=digest(ROOT/"V14.md"),
               before_sha256=digest(out/"before.json"))
write(out / "integrity.json",integrity)
write(out / "summary.json",dict(verified=stamp, complete=True, scope="Offline fixed planning inputs only",
                                method=METHOD, image=TAG, image_id=build["image_id"], domains=domains,
                                offline_tests=dict(passed=108,new=19,excluded_nondefault_thresholds=4),
                                synthetic_unique=len({t["text"] for t in synthetic}),public_pre_action_states=18798,
                                budget_violations=0,alfworld_successful_path_calls=4,
                                docker_verify=True,docker_check_all=True,protected_files=len(pinned),
                                live_episodes=0,paid_calls=0,qwen_generations=0,submissions=0,threshold_changes=0,
                                threshold_sweeps=0,model_deletions=0))
print(json.dumps(domains,indent=2))
