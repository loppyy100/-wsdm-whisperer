# Whisperer v1.3 verification receipts

21 December 2026 · Offline checks only · [Implementation and reproduction](../../../V13.md) · [Machine-readable summary](summary.json)

**The new guidance appeared at the four intended decisions.** The two generic WebShop failure reminders were suppressed on the unchanged menus. The agent never acted on the new guidance, so these checks establish no change in task scores.

| History | Requests | v1.2 → v1.3 nonempty hints | v1.2 → v1.3 total hint tokens | What changed |
| --- | ---: | ---: | ---: | --- |
| WebShop | 11 | 2 → 3 | 24 → 57 | Warnings moved to calls 4 and 9. Calls 5 and 10 stayed quiet. Call 11 asked to verify dry skin and compared the displayed $30 with the strict $60 limit. |
| HotpotQA | 5 | 0 → 1 | 0 → 17 | Call 5 asked for the complete evidence phrase with modifiers and punctuation after two relevant reads. |
| ALFWorld | 46 | 10 → 10 | 259 → 259 | Same text, IDs and triggers on every call, including loop reminders at 9, 15, 21, 27, 33, 39 and 45. |

[Call-by-call comparison](calls.csv) · [BM25 host replay](replay.json) · [Default hybrid Docker worker replay](hybrid.json)

The [replay tool](../../../tools/replay_v13.py) verified each trace and public corpus hash and reconstructed only the planning inputs for each request. The host replay compared v1.2 and v1.3 on the same histories. The v1.2 control reproduced the WebShop and HotpotQA recordings and the archived v1.2 replay of the older ALFWorld failure.

The default hybrid worker ran with networking disabled and 1,000 public trajectories per domain. It matched all 62 host replies, including source IDs, with no fallback. All exact retries were stable. The WebShop and HotpotQA tasks had zero eligible BM25 demonstrations. All four local hints made zero retrieval calls in the instrumented host replay and returned no source IDs. Counts use the installed offline tokenizer and sum individual hints across requests.

## Verification

| Check | Result | Evidence |
| --- | --- | --- |
| Unit and regression tests | 89 passed, including 21 v1.3 tests. Four legacy tests that apply non-default thresholds were excluded. | [Selection](offline_tests.py) · [Log](tests.log) · [New tests](../../../tests/test_v13.py) |
| Synthetic prompts | 28 distinct rendered hints within the 72, 48 or 30 token limits. Includes missing prices, conflicting selections and reduced budgets. | [Texts and counts](synthetic-hints.json) |
| Public histories | 18,798 pre-action states. All retries matched. Zero observed token-bound violations. The four-call ALFWorld success history also matched v1.2. | [Public check](public-check.json) · [Script](public_check.py) |
| Docker build | `loop-whisperer:v1.3` adds the two v1.3 files over the pinned local v1.2 image. All 15 image file hashes matched. | [Manifest](docker/build.json) · [Build log](docker/build.log) |
| Official Docker verify | Isolation, four baseline protocols and worker recovery passed. The separate hybrid replay above exercised the v1.3 method. | [Verify log](docker/verify.log) · [Isolation](docker/verify/containers_233059cd3b/host_isolation_check.json) |
| Official Docker check | All three domains passed with 50 tasks and 1,000 references each. WebShop printed nonfatal warnings about Gym maintenance and the pure Python SequenceMatcher. | [Check log](docker/check.log) · [Commands and image IDs](docker/receipt.json) |
| Preservation | 208 tracked files unchanged, including 144 prior v1.2 receipt files. All 135 entries in the four earlier checksum manifests passed. | [Before](before.json) · [Integrity](integrity.json) · [Model and tokenizer](model-check.sha256) |

**Public-history limitation.** ALFWorld and WebShop demonstrations lack live menus. HotpotQA read menus were reconstructed from earlier searches. The ALFWorld and HotpotQA public guidance digests match v1.2. In WebShop the only 1,626 differences were withheld search suggestions where the history omitted `search_available`. The separate 11-call trace contains the actual menus and search status.

**Image identity.** `sha256:2336206a9c68f7e1ff35443610acaa5a43592181ae08c9e5533d0941acd5ca55`. The v1.1, v1.2 and official tags retained their original IDs. No live reruns, Qwen generations, paid calls, submissions, threshold changes, threshold sweeps or model deletions occurred.

The [first pass](first-pass/docker/build.json) predates the repeated missing-price fix. The [second pass](second-pass/docker/build.json) predates the wording fix for an option that disappears. The top-level files here describe the final image. All three builds produced the same text and source IDs on the 62 recorded inputs.

Verify [source hashes](sources.sha256) from the starter-kit directory and [receipt hashes](SHA256SUMS) from this directory.

```bash
sha256sum --strict --check receipts/v13/offline-20261221-165807-brd18o0N/sources.sha256
(cd receipts/v13/offline-20261221-165807-brd18o0N && sha256sum --strict --check SHA256SUMS)
```
