# Whisperer v1.4 offline receipts

[Implementation and reproduction](../../../V14.md) · [Recorded v1.3 reruns](../../v13/live-20261221-192200-Ts5950Yw/RECEIPTS.md) · [Machine-readable results](summary.json)

**The offline checks passed. No new task scores were measured.** The v1.4 worker strengthened the instructions at the failing decisions and left the archived ALFWorld guidance unchanged. Whether an agent follows the instructions remains untested.

## Exact instructions on the recorded histories

| Domain | Planning requests | Tokens each | v1.4 guidance |
| --- | --- | ---: | --- |
| WebShop | 3 | 22 | `Before buying, verify dry skin, cruelty-free. No options selected. $28 < $60.` |
| WebShop | 4 and 9 | 31 | `STOP. features, buy now, description, reviews are unavailable here. Only < prev and back to search are valid. Next use click[< prev].` |
| WebShop | 5 | 16 | `STOP. Do not repeat click[features]. Next use click[< prev].` |
| WebShop | 8 | 22 | `Before buying, verify dry skin. No options selected. $35.99 < $60.` |
| WebShop | 10 and blocked 11 | 17 | `STOP. Do not repeat click[buy now]. Next use click[< prev].` |
| HotpotQA | 5 | 34 | `Finish with ONLY the shortest exact evidence phrase copied from the text, including hyphenated modifiers. No sentence, no explanation. Format: finish[<exact phrase>].` |

- **WebShop** · `webshop/dev/beauty/00514`. Opening each listing now triggers the checklist. The second listing's title supports cruelty-free status, leaving dry skin unresolved. After entering each description page the new warning names controls that disappeared and directs the agent to the exact listed return action. On requests 5 and 10 the guidance explicitly prohibits the preceding invalid click. The earlier v1.3 transport blocked request 11 after a repeated invalid purchase attempt. Its planning state still exists in the trace. The offline replay includes it as a separate check. No change to the guard was made.
- **HotpotQA** · `hotpotqa/dev/comparison/5a8f5a185542992414482a71`. The first four requests remain silent. The fifth follows the two relevant articles. The format hint contains no answer, document ID or article name. The placeholder requests the actual copied answer. At the 30-token limit, a 24-token alternative keeps the exact phrase, hyphenated modifier and no-explanation instructions.
- **ALFWorld** · All 46 saved inputs retained the v1.2 and v1.3 text and reference IDs. The planner also preserved all v1.3 triggers and retrieval calls, including the period-three reminders at 9, 15, 21, 27, 33, 39 and 45. The separate four-action CPU diagnostic path matched its saved text, IDs and triggers. Tests cover the exception for an identical invalid action repeated in succession.

| Domain | Planning inputs | v1.3 → v1.4 nonempty hints | v1.3 → v1.4 hint tokens | Peak v1.4 tokens |
| --- | ---: | ---: | ---: | ---: |
| WebShop | 11 | 2 → 7 | 38 → 156 | 31 |
| HotpotQA | 5 | 1 → 1 | 17 → 34 | 34 |
| ALFWorld | 46 | 10 → 10 | 259 → 259 | 37 |

WebShop totals include the blocked input. For the 10 planning inputs that reached Qwen in the original run, the v1.4 replay yields six hints and 139 tokens. The tokens here measure independent instruction strings using the installed offline Qwen tokenizer.

## Verification

| Check | Evidence |
| --- | --- |
| Tests | [108 passed](tests.log), including [19 v1.4 tests](../../../tests/test_v14.py). The [test selection](offline_tests.py) excluded four legacy tests that use other retrieval thresholds. |
| Token limits | [31 distinct nonempty synthetic hints](synthetic-hints.json) and all 62 replayed planning states passed the original 72, 48 or 30 token limits. [Synthetic check](synthetic_check.py) |
| Host replay | [Recorded planning inputs](replay.json) reproduced the previous guidance and compared it with v1.4. Each of the eight changed hints had zero retrieval calls and no retrieved IDs. [Comparison by call](calls.csv) |
| Hybrid worker | [Default Docker replay](hybrid.json) with 1,000 references per domain matched all 62 host outputs and reference IDs. Identical requests returned identical responses. No fallback occurred. |
| Broader check | [18,798 public pre-action histories](public-check.json) passed. The 5,901 ALFWorld states match the v1.2 guidance digest. Public ALFWorld and WebShop demonstrations omit live menus. Saved v1.3 traces and synthetic menus test the control-dependent rules. [Script](public_check.py) |
| Docker | [Verified build](docker/build.json) over the frozen v1.3 image. [Official verify](docker/verify.log) passed isolation, four baseline protocols and recovery. [Official check](docker/check.log) passed on 50 tasks and 1,000 references for each of the three domains. [Commands and image IDs](docker/receipt.json) |
| Preservation | [Integrity results](integrity.json) confirm all 353 protected files stayed unchanged, including 15 earlier algorithm sources. All six prior checksum manifests passed. The model, tokenizer and original Docker tags were preserved. [Snapshot](before.json) · [Model digests](model-check.sha256) · [Source digests](sources.sha256) |

The [initial build](first-pass/docker/build.json) predates the extra regression for a detail page reached from a product without Buy Now. The final build repeated the tests, public checks, hybrid replay and Docker checks after that fix. Its image ID is `sha256:feb8128942367b776c07d371cf55dcaac10187f7a02b796d6ced1820cd2122a0`. The verified hybrid thresholds remain 0.24 for ALFWorld and HotpotQA and 0.55 for WebShop.

No v1.4 live rerun, Qwen generation, paid call, threshold change, threshold sweep, submission or model deletion occurred. [Checksums](SHA256SUMS)
