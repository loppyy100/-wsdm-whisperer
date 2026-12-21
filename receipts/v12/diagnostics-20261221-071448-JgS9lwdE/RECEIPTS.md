# Whisperer v1.2 • Offline diagnostics

21 December 2026 · Local development evidence · Guidance proposals only

| Check | Result | Receipt |
| --- | --- | --- |
| ALFWorld failure | 46 requests, 45 valid actions. Both v1.2 retrieval modes produced the same guidance and source IDs on all 46 requests. | [Per-request comparison](alfworld/calls.csv) · [summary](alfworld/summary.json) |
| WebShop beauty/00514 | 0 of 1,000 demos eligible. Top confidence 0.2829 against 0.5500. | [Distribution](webshop/distribution.json) · [demo scores](webshop/demo-scores.csv) · [50 goals](webshop/goal-summary.csv) |
| HotpotQA comparison | The official evaluator reproduced 0 for `Magazine` and scored the verbatim phrase from the second read 1. | [Selected dev task, evidence and scoring cases](hotpotqa/normalization.json) |
| Preservation | All 13 algorithm files match the v1.2 build. Both earlier manifests passed verification for 107 entries. | [Before](before.json) · [after](after.json) · [integrity](integrity.json) · [checksums](SHA256SUMS) |

No code, configuration, image or threshold changes. Zero new Qwen generations, paid calls, submissions, threshold sweeps or model deletions. The draft is outside the checkout. The Docker probes used the existing local images with networking disabled.

## ALFWorld

The [original v1.1 failure](../../local-qwen/run-x2i1h8s3/alfworld/official/20261220_061139_alfworld_2b2a62e9/traces.jsonl) asked the agent to examine the bowl with the desklamp. The agent took the bowl on action 2. From action 3 it repeated `go to shelf 1` → `go to desk 1` → `examine bowl 1` 14 times, then returned to shelf 1 once more. Observations and menus repeated exactly. No pre-action menu offered a lamp control. Request 46 exceeded the 16,384-token context by 54 tokens and returned HTTP 400 before any action.

| Measure | Recorded v1.1 | Frozen v1.2 replay |
| --- | ---: | ---: |
| Requests with guidance | 46 | 10 |
| Raw guidance tokens summed across requests | 6,845 | 259 |
| Final request input tokens | 16,438 | 16,286 estimated |
| Remaining input capacity on that request | −54 | +98 estimated |

[Default hybrid](alfworld/hybrid.json) and [BM25](alfworld/bm25.json) agreed on all 46 hints and source lists. The BM25 file also matched the [archived receipt](../replay.json) byte for byte. v1.2 emitted start and subgoal hints at requests 1–3, then period-three warnings at 9, 15, 21, 27, 33, 39 and 45. All eight quoted commands were listed. All hints fit their per-request limits, with a peak of 37 tokens.

The 96.2% reduction is summed over independent requests. The final request saved an estimated 152 tokens after replacing only its system guidance. Recorded actions and tool results were held fixed. The 98-token margin leaves little room. This replay establishes neither recovery from the loop nor a new task score.

## WebShop

The recorded task requested a spa gift set for dry skin, free of animal testing, below $60. The [fixed goal filter](../../../algorithms/methods/whisperer.py#L212) requires at least two overlapping terms here. For the 11 distinct goal terms, lexical coverage is overlap divided by 11. Semantic confidence is `max(0, (cosine − 0.65) / 0.35)`. With enough overlap, the larger of those two scores is compared with 0.55. [Eligibility](../../../algorithms/methods/whisperer_v11.py#L28) also requires positive utility. The semantic component alone would require cosine ≥ 0.8425.

| Metric | Count | Median | P90 | P95 | P99 | Max |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Raw cosine | 1,000 | 0.5499 | 0.6247 | 0.6558 | 0.6991 | 0.7490 |
| Lexical coverage | 1,000 | 0.0909 | 0.0909 | 0.1818 | 0.1818 | 0.2727 |
| Rescaled semantic | 1,000 | 0 | 0 | 0.0166 | 0.1404 | 0.2829 |
| Confidence after overlap filter | 1,000 | 0 | 0 | 0.1818 | 0.1818 | 0.2829 |
| Confidence among demos with enough overlap | 59 | 0.1818 | 0.2073 | 0.2727 | 0.2770 | 0.2829 |

941 demos scored zero, 53 fell in [0.10, 0.20) and 6 in [0.20, 0.30). The top demo, `webshop/train/beauty/human_0594`, shared three terms, had positive utility and missed the threshold by 0.2671. Zero demos cleared confidence even before utility filtering. Across all 50 public dev goals, 37 had zero eligible demos, 10 had one and 3 had two. These are offline goal comparisons before step ranking. Eligibility does not guarantee a hint or measure task success.

[Recorded menus and decisions](webshop/evidence.json) show that the model received the current menu on all 11 calls. Opening Description left only `click[< prev]` and `click[back to search]`. On calls 4 and 9 the model tried `click[features]` and `click[buy now]` respectively. Each was available one page earlier. v1.2 emitted generic failure hints only on calls 5 and 10. Call 11 bought the $30 item after returning to the product page.

The [prior official scoring replay](../hotpotqa-20261221-065934-0h2LJJKJ/webshop-analysis/score.json) matched all 11 transitions and attributed the entire 0.3333 reward to price. Attribute credit was zero. In the [visible item text](../hotpotqa-20261221-065934-0h2LJJKJ/webshop-analysis/decisions.json), excluding the repeated instruction, the first item's description mentioned dry skin. The purchased item's title and description explicitly said cruelty-free but did not mention dry skin. Visible wording and evaluator credit are separate observations.

## HotpotQA

The selected task was `hotpotqa/dev/comparison/5a8f5a185542992414482a71`. Its local dev row and manifest matched the recorded game fingerprint. The [official adapter](../../../environments/hotpotqa.py#L126) compares the trimmed answer via exact match. The evaluator file inside the recorded official image matched the [source lock](../../../docker/source-lock.json).

The question asks for the type of the more frequently published of two publications. The [recorded trace](../hotpotqa-20261221-065934-0h2LJJKJ/gate2/hotpotqa/official/20261220_230001_hotpotqa_e6322225/traces.jsonl) shows Báiki described as biannual at line 13. At line 25, the Sick article says “Sick was a satirical-humor magazine published from 1960 to 1980, lasting 134 issues.” The final request at line 28 included both pieces of evidence. At line 31, valid `finish[Magazine]` ended the episode with zero. All five actions were valid, with no guidance.

| Input to official scorer | Normalized string | Exact match |
| --- | --- | ---: |
| Recorded `Magazine` | `magazine` | 0 |
| `a Magazine.` | `magazine` | 0 |
| Dev gold and observed span `satirical-humor magazine` | `satiricalhumor magazine` | 1 |
| `satirical humor magazine` | `satirical humor magazine` | 0 |
| `satiricalhumor magazine` | `satiricalhumor magazine` | 1 |

The official normalizer lowercases, deletes ASCII punctuation, removes standalone English articles and collapses whitespace. A hyphen disappears without adding a space. The recorded answer omitted the modifier. Changing capitalization alone cannot recover it. Gold was used only for this offline scoring check and was never supplied to the planner. The alternative strings are scoring probes, with no new episode.

## Narrowed triggers proposed for v1.3

These are proposed decisions based on recorded states. No guidance was implemented or tested live. The [guidance hook](../../../environments/agent.py#L129) runs before the model chooses an action. It can draw attention to available evidence and cannot veto a future click or answer.

| Domain | When to speak | What to say or suppress |
| --- | --- | --- |
| WebShop navigation | Once on a transition from a product menu to a detail page with only navigation controls, as on calls 4 and 9. | Quote only the current controls. Point to the listed return action for product controls. Suppress repeats on an unchanged menu. |
| WebShop purchase | When Buy Now is listed again after inspection or a selection change and a required attribute, selected option or price comparison is missing or conflicting, as on call 11. | Check the current item's evidence only. Show the unresolved requirement and the observed price against the requested limit. Clear evidence on item switch. Suppress repeats until evidence or selection changes. Both WebShop hints should work with zero eligible demos. |
| HotpotQA | Once after distinct relevant reads cover both sides of a comparison asking for a type or kind, and the text provides a qualified phrase, as before call 5. | Track the entity, comparison evidence and answer phrase from each read. Compare first, then copy the complete supported phrase with modifiers and punctuation into `finish[...]`. Keep the prompt independent of gold. |
| ALFWorld | Keep v1.2's existing cycle detection and spaced reminders. | No additional trigger is justified by this fixed-history replay. |

These call numbers illustrate the recorded states. They are neither trigger conditions nor estimates of improvement.
