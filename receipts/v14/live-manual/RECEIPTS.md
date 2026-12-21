# Whisperer v1.3 capped live receipts

21 December 2026 · Two public dev tasks · Local Qwen3.5-9B Q4_K_M · Unranked

**Did v1.3 fix the two failures? No on both tasks.** The navigation warnings reached the model on both description pages. It repeated both unavailable clicks and never reached a purchase checklist. The HotpotQA reminder reached the final prompt along with the exact answer phrase. The model omitted the modifier and answered with a comparison.

| Run | Episode score | Qwen calls | Valid / invalid | Loops | HTTP errors | Hints / tokens | Total prompt | Peak prompt / 16,384 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| [WebShop v1.2](../../v12/resume-20261221-063328-E94PVI4c/gate2/webshop/calls.md) | 0.3333 | 11/20 | 9 / 2 | 0 | 0 | 2 / 24 | 45,676 | 7,578 |
| [WebShop v1.3](gate2/webshop/calls.md) | 0.0 error, summary `null` | 10/20 | 7 / 3 | 1 of period 1 | 1 guard 422 | 2 / 38 | 39,242 | 7,225 (44.1%) |
| [HotpotQA v1.2](../../v12/hotpotqa-20261221-065934-0h2LJJKJ/gate2/hotpotqa/calls.md) | 0 | 5/20 | 5 / 0 | 0 | 0 | 0 / 0 | 14,870 | 4,999 |
| [HotpotQA v1.3](gate2/hotpotqa/calls.md) | 0 | 5/20 | 5 / 0 | 0 | 0 | 1 / 17 | 14,888 | 5,017 (30.6%) |

All 15 requests forwarded to Qwen returned HTTP 200. The WebShop evaluator logged 11 requests, including one rejected before inference. Prompt totals sum reported input usage including cached tokens. The blocked request has no Qwen usage. Standalone hint counts use the pinned offline Qwen tokenizer without a beginning-of-sequence token. Every nonempty hint matched the actual system message and carried no retrieved IDs.

## WebShop · No

`webshop/dev/beauty/00514`

Calls **4 and 9** each received **19 tokens**, once on entry to each description page.

`Only navigation. Use click[< prev] for product controls or click[back to search].`

- The first five actions matched v1.2. Only the two return controls were available on calls 4, 9 and 10. The simulator rejected `click[features]` on call 4 and `click[buy now]` on calls 9 and 10. The warning stayed silent on 5 and 10 while the same menus remained.
- The first description led back to search. The second search changed, and the agent opened B07FNDXM8L at $35.99. Its description mentioned dry skin and cruelty-free products. The agent stayed on that description page. It never returned to Buy Now controls or selected an option, so **zero purchase checklists** were rendered. This run leaves the checklist's effect on buying untested.
- The last action was the rejected `click[buy now]` on call 10. Calls 9 and 10 had the same action, observation, menu and error. The unchanged v1.2 guard detected a period-one loop and returned HTTP 422 on request 11 before forwarding. The trace records this at lines 63–66. The worker log also records a cleanup error after the guard response.
- The [episode](gate2/webshop/official/20261221_112534_webshop_794023a4/episodes.jsonl) records 0.0 and status `error`. The [official summary](gate2/webshop/official/20261221_112534_webshop_794023a4/summary.json) records `complete=false` and `score=null`. No purchase occurred, so there is no terminal attribute or price breakdown. The [v1.2 purchase](../../v12/hotpotqa-20261221-065934-0h2LJJKJ/webshop-analysis/score.json) cost $30 and earned only the price point, with zero attribute credit.
- The peak on call 10 left 9,159 tokens of input capacity. The model generated 1,780 output tokens across the episode.

[Full trace](gate2/webshop/official/20261221_112534_webshop_794023a4/traces.jsonl) · [Worker log](gate2/webshop/official/20261221_112534_webshop_794023a4/worker_000_0.log) · [Audit](gate2/webshop/audit.json) · [Guard log](gate2/webshop/calls.jsonl) · [Server](gate2/webshop/server.json) · [Run log](webshop.log)

## HotpotQA · No

`hotpotqa/dev/comparison/5a8f5a185542992414482a71`

Call **5** received **17 tokens** after the two relevant reads.

`Compare both first. In finish, copy the full evidence phrase with modifiers and punctuation.`

The first four actions matched v1.2. The agent read Báiki on call 2 and Sick on call 4. The [trace](gate2/hotpotqa/official/20261221_114259_hotpotqa_ef0e909a/traces.jsonl) records both articles at lines 13 and 25, the final request containing the hint and `satirical-humor magazine` at line 28, and this valid final action at line 31.

`finish[Sick was a magazine published 134 times from 1960 to 1980, while Báiki is a biannual publication, so Sick was published more frequently.]`

The answer identified Sick but gave a frequency explanation and omitted `satirical-humor`. The [exact-match target](../../v12/diagnostics-20261221-071448-JgS9lwdE/hotpotqa/normalization.json) was `satirical-humor magazine`. Both this answer and v1.2's `finish[Magazine]` scored zero. Call 5 left 11,367 tokens of input capacity. Qwen generated 244 output tokens across the episode.

[Official summary](gate2/hotpotqa/official/20261221_114259_hotpotqa_ef0e909a/summary.json) · [Episode](gate2/hotpotqa/official/20261221_114259_hotpotqa_ef0e909a/episodes.jsonl) · [Audit](gate2/hotpotqa/audit.json) · [Guard log](gate2/hotpotqa/calls.jsonl) · [Server](gate2/hotpotqa/server.json) · [Run log](hotpotqa.log)

## Controls and preservation

Each domain ran once under the official Docker evaluator with `--smoke 1`, seed 42, temperature 0, 1,000 references, 16,384-token context, `--reasoning off` and `enable_thinking=false`. There were no retries, retrieval fallbacks, extra model probes, paid calls, submissions, threshold changes or model deletions. Both local servers stopped. Only these two dev tasks were run.

The live launcher selected the verified v1.3 image and made both tasks independent. [Launcher changes](runner.diff) apply to the receipt copy. The guard and audit scripts match v1.2 byte for byte. The method, evaluator and model settings were frozen throughout. The verified hybrid thresholds stayed at 0.55 for WebShop and 0.24 for HotpotQA. The task, corpus, game, runtime and base prompt matched each v1.2 receipt. All 229 pinned files plus the model and tokenizer passed verification after both attempts.

[Machine-readable comparison](summary.json) · [Integrity](integrity.json) · [Pinned files](before.json) · [Image verification](gate1b/receipt.json) · [Guard](call_guard.py) · [Checksums](SHA256SUMS)
