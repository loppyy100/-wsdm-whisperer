# Whisperer v1.4 compared with v1.2

22 December 2026 · Two public development tasks · One attempt each · Local, unranked evaluation

**Keep v1.2 as champion. Neither failure was fixed.** WebShop exhausted all 20 calls without a purchase. HotpotQA gave the frequency of the wrong publication in plain text, so the evaluator received no finish action.

| Run | Score | Calls | Valid / invalid | Guard loops | HTTP errors | Hints / tokens | Prompt tokens | Peak / 16,384 | Final response |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| WebShop v1.2 | 0.3333 | 11/20 | 9 / 2 | 0 | 0 | 2 / 24 | 45,676 | 7,578 (46.3%) | `click[buy now]` |
| [WebShop v1.4](gate2/webshop/calls.md) | 0.0 episode, summary `null` | 20/20 | 15 / 5 | 0 | 0 | 12 / 275 | 138,123 | 12,395 (75.7%) | `click[buy now]` (rejected) |
| HotpotQA v1.2 | 0 | 5/20 | 5 / 0 | 0 | 0 | 0 / 0 | 14,870 | 4,999 (30.5%) | `finish[Magazine]` |
| [HotpotQA v1.4](gate2/hotpotqa/calls.md) | 0 | 5/20 | 4 / 0 | 0 | 0 | 1 / 34 | 14,905 | 5,034 (30.7%) | `finish[biannual]` (plain text) |

The [comparison data](summary.json) includes both versions, deltas, baseline trace paths and hashes. Prompt totals include cached input tokens. Each standalone hint count uses the pinned offline Qwen tokenizer without an added beginning-of-sequence token. Every hint matched the system message sent to Qwen, fit its per-turn budget and had no retrieved IDs. All other calls had empty guidance.

## WebShop · No

Task `webshop/dev/beauty/00514` requested a spa gift set suitable for dry skin, free from animal testing and under $60.

- The first eight actions matched v1.2. On the $30 Dove listing, v1.2 recovered from an invalid Buy Now by taking `click[< prev]` on call 10 and buying on call 11. That purchase earned the price point only, with zero attribute credit. In v1.4, call 9 tried Features and call 10 went back to search.
- The checklist appeared on the first turn with controls for each of four products. Qwen opened Description each time. On calls 4, 9, 14 and 19, the only valid clicks were `click[< prev]` and `click[back to search]`. Qwen tried `click[features]` all four times. The repeat warnings led to three valid returns to search and a different invalid click on call 20.
- The $14.98 listing B07B6RHH8F mentioned dry skin. Its description said “Cruelty free and humane”. Qwen still attempted `click[buy now]` from that description. No option was selected and no purchase completed, so no terminal price or attribute breakdown exists for v1.4.
- The guard saw zero exact cycles. A similar search and inspection pattern recurred across different queries and products. The evaluator ended at `model_call_limit` with “Max iterations reached without completion”. The episode has status `error` and score 0.0. The official summary has `complete=false` and `score=null`. No HTTP request failed.
- Compared with v1.2, v1.4 used nine more calls and 92,447 more prompt tokens and made three more invalid clicks. Call 20 had the largest prompt at 12,395 tokens, leaving 3,989 tokens of context. Qwen generated 3,595 tokens across the episode.

| Calls | Tokens each | Exact guidance |
| --- | ---: | --- |
| 3 | 22 | `Before buying, verify dry skin, cruelty-free. No options selected. $28 < $60.` |
| 4, 9, 14, 19 | 31 | `STOP. features, buy now, description, reviews are unavailable here. Only < prev and back to search are valid. Next use click[< prev].` |
| 5, 10, 15, 20 | 16 | `STOP. Do not repeat click[features]. Next use click[< prev].` |
| 8 | 19 | `Before buying, verify dry skin. No options selected. $30 < $60.` |
| 13 | 24 | `Before buying, verify dry skin, set. No options selected. $59.99 < $60.` |
| 18 | 22 | `Before buying, verify cruelty-free. No options selected. $14.98 < $60.` |

The v1.2 hint on calls 5 and 10 was `Failed. Check another listing against the requested features and price.` (12 tokens each).

[Calls](gate2/webshop/calls.md) · [Audit](gate2/webshop/audit.json) · [Request log](gate2/webshop/calls.jsonl) · [Trace](gate2/webshop/official/20261221_220117_webshop_98678650/traces.jsonl) · [Episode](gate2/webshop/official/20261221_220117_webshop_98678650/episodes.jsonl) · [Official summary](gate2/webshop/official/20261221_220117_webshop_98678650/summary.json) · [Worker log](gate2/webshop/official/20261221_220117_webshop_98678650/worker_000_0.log) · [Server](gate2/webshop/server.json) · [Run log](webshop.log)

## HotpotQA · No

Task `hotpotqa/dev/comparison/5a8f5a185542992414482a71` asked which type of publication came out more frequently, comparing Báiki with Sick.

The first four actions matched v1.2. Qwen read Báiki on call 2 and Sick on call 4. [Trace](gate2/hotpotqa/official/20261221_223432_hotpotqa_6efe7a14/traces.jsonl) lines 13 and 25 contain those articles. The request on line 28 includes the guidance below and two tool messages containing `satirical-humor magazine`. The correct phrase came from the evidence.

| Calls | Tokens each | Exact guidance |
| --- | ---: | --- |
| 5 | 34 | `Finish with ONLY the shortest exact evidence phrase copied from the text, including hyphenated modifiers. No sentence, no explanation. Format: finish[<exact phrase>].` |

- Call 5 returned [plain text](gate2/hotpotqa/response-05.json) `finish[biannual]` with no `hotpotqa_step` tool call. “Biannual” describes how often Báiki appears. The requested publication type was Sick’s `satirical-humor magazine`. The answer was both factually wrong and never sent to the environment.
- The model stopped at five calls. The evaluator counted four valid actions, zero invalid actions and no finish. Its last action was `read[6a9c2bca67c69a4a9f0d177e]`. The official summary was complete with score 0.0. The champion used no hints and sent `finish[Magazine]` through the tool, also scoring 0.0.
- v1.4 used the same five calls and 35 additional prompt tokens. Call 5 had the largest prompt at 5,034 tokens, leaving 11,350 tokens of context. Qwen generated 181 tokens across the episode.

[Calls](gate2/hotpotqa/calls.md) · [Audit](gate2/hotpotqa/audit.json) · [Request log](gate2/hotpotqa/calls.jsonl) · [Trace](gate2/hotpotqa/official/20261221_223432_hotpotqa_6efe7a14/traces.jsonl) · [Episode](gate2/hotpotqa/official/20261221_223432_hotpotqa_6efe7a14/episodes.jsonl) · [Official summary](gate2/hotpotqa/official/20261221_223432_hotpotqa_6efe7a14/summary.json) · [Worker log](gate2/hotpotqa/official/20261221_223432_hotpotqa_6efe7a14/worker_000_0.log) · [Server](gate2/hotpotqa/server.json) · [Run log](hotpotqa.log)

## Run controls and preservation

Both domains used `loop-whisperer:v1.4` and the same official evaluator image as v1.2. Each ran with `--smoke 1`, seed 42 and 1,000 references. Task, corpus, game, runtime and base prompt metadata matched the respective v1.2 records, as did the first request body and server settings. The local model was Qwen3.5-9B Q4_K_M, temperature 0, context 16,384, `--reasoning off` and `enable_thinking=false`.

All 25 local requests returned HTTP 200. The guard blocked 0 requests. No retries, extra generation probes, paid calls, submissions, retrieval fallbacks, threshold changes or model deletions occurred. Both local servers stopped. WebShop kept its 0.55 threshold and HotpotQA kept 0.24. The v1.2 and v1.3 guard files matched this run byte for byte.

The post-run check verified all 424 pinned files, five prior receipt manifests, the model and the tokenizer. The v1.2 submission archive retained SHA-256 `3fdc09f5a94609cf8432ef8c5f7944f2b34abbc1a911e730aed5d37be9a4301f`. The separate manual copy was ignored.

[Integrity](integrity.json) · [Pinned files](before.json) · [Verified image](gate1b/receipt.json) · [Launcher differences](runner.diff) · [Guard](call_guard.py) · [Audit procedure](audit_calls.py) · [Exit codes](runner-exits.log) · [Checksums](SHA256SUMS)
