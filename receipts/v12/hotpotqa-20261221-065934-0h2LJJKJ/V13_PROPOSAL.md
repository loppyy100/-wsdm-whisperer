# Whisperer v1.3 proposal for WebShop

**Recommend two short hints based on the current state.** When a page change removes controls, show a valid way back. When the agent can buy, identify any missing product evidence before it commits. Keep action choice with the fixed agent. This is a design proposal. No method or threshold was changed.

## What failed in v1.2

The [recorded task](../resume-20261221-063328-E94PVI4c/gate2/webshop/calls.md) asked for a spa gift set for dry skin, without animal testing, for less than $60. The simulator accepted 9 of 11 actions. Every model request contained the current menu and search flag. Both invalid clicks used controls from the previous product page.

| Call | Recorded action | Evidence before the action | Result |
|---|---|---|---|
| 4 | `click[features]` | Description of the $28 set. Only `click[< prev]` and `click[back to search]` were available. | Rejected. The page stayed unchanged. |
| 9 | `click[buy now]` | Description of a different $30 set. The same two navigation controls were available. | Rejected. The page stayed unchanged. |
| 10 | `click[< prev]` | The agent was still on that description page. | Returned to the product page. |
| 11 | `click[buy now]` | The purchase control was now listed. The product evidence was incomplete. | The episode ended with 0.3333. |

[Trace](../resume-20261221-063328-E94PVI4c/gate2/webshop/official/20261220_223759_webshop_701adebe/traces.jsonl) lines 19–25, 49–55 and 61–67 show the state, prompt and result. [All 11 decisions](webshop-analysis/decisions.json) include the exact menus, parsed fields and guidance. Calls 4 and 9 consumed 94.5 seconds together. They cost turns and time. The scorer has no invalid-click deduction.

An [offline check of the frozen goal index](webshop-analysis/eligibility.json) found zero eligible demonstrations among 1,000 at the existing WebShop setting of 0.55. The [planner](../../../algorithms/methods/shop_v11.py) chose a verification stage before call 11. The [v1.2 method](../../../algorithms/methods/whisperer_v12.py) requires a usable demonstration path for ordinary hints, so the agent saw no hint before calls 4, 9 or 11. Calls 5 and 10 each received the same 12-token suggestion to check another listing. Neither identified a listed control.

## Why the reward was one third

The original terminal page omitted component scores. A [network-disabled replay](webshop-analysis/score.json) in the pinned official image reproduced the reset and all 11 action returns exactly. Only the completed simulator session's aggregate reward components were read for scoring analysis. No Qwen call was made.

| Official component | Observed | Contribution |
|---|---|---|
| Product type | 1.0 | Multiplier ×1 |
| Price | $30, under $60 | 1/3 |
| Attributes | 0 of 2 credited | 0/3 |
| Required options | None scored | No option weight |

**Price accounted for the entire reward.** The first product's description mentioned dry skin. The second product's title and description supported cruelty-free status, but its visible moisturizing claims did not establish suitability for dry skin. The scorer gave zero attribute credit even with the cruelty-free wording. Its matching rules use catalog attributes and phrase matching in product text. The aggregate diagnostic cannot establish which wording caused a miss. Keep evidence separate by product and distinguish a visible claim from guaranteed evaluator credit.

The inherited parser also splits “hasn't been tested on animals” into wanted words and records no exclusion. Treat this as a single requirement with its polarity intact. The replay does not establish that this parsing issue caused the purchase.

## Proposed guidance policy

1. **Check the live controls first.** At each planning call, use the latest `available_actions` and compare it with the prior menu. On a narrowed detail page, or after a rejected click, give a valid route back to the listing if available. Copy complete click strings exactly. Drop any proposed click absent from the current menu, including ones seen on a parent page. Suggest a free-text search only when search is available. Do not interpret an empty click list alone as permission to search.
2. **Check the listing before a purchase.** When the buy button first appears, returns after inspecting details, or a selected option changes, check product type, each required or excluded attribute, explicit option selections, and the displayed price against the requested operator. Track each as supported, contradicted or unknown. Ignore the echoed instruction, query text, other listings and demonstrations as proof. Preserve valid option selections on identical pages. Clear item evidence on product changes. Treat a missing price or a range crossing the cap as unresolved. For “lower than $60”, $60 fails.
3. **Recommend the next evidence check.** If evidence is incomplete, withhold the buy suggestion and name the missing condition. Prefer an unvisited, currently listed details control. If none remains, suggest returning to results or refining the search when permitted. Only suggest a conditional purchase when every check passes, the button is present and the existing purchase safeguards also pass.
4. **Keep the change local to guidance.** Give menu recovery priority over the checklist, then use ordinary v1.2 advice. Apply the menu check to every final candidate. Trigger on state changes or failures, reuse the response on duplicate requests and stay quiet on steady turns. A hint derived solely from the task and live state uses `retrieved_ids=()` and can fire with zero eligible demonstrations. Preserve the 72/48/30 token budgets with shorter complete hints. Keep the agent, tool calls, scorer, retrieval, thresholds and other domains unchanged. The hook runs before generation and cannot veto the next model action.

## Example hints on the recorded path

| Before call | Proposed wording | Qwen tokens |
|---|---|---:|
| 4 | Only `click[< prev]` or `click[back to search]`. Return to check features. | 18 |
| 9 | Dry skin unverified. Use `click[< prev]` before more checks. | 15 |
| 11 | $30 under $60. Cruelty-free stated. Dry skin unclear. Try `click[features]`. | 23 |

[Eleven manually written examples](webshop-analysis/examples.json), including shorter variants, passed menu membership, conservative token bounds and offline tokenizer checks. These examples illustrate the recorded states independently. A changed action could produce a different later state.

**Acceptance tests for a future implementation** should cover removed controls, search availability, invalid attempts, unchanged-page option selection, cross-product evidence, negation, unknown prices, strict versus inclusive ceilings, source IDs, repeated requests and all three token budgets. Replay should show no unlisted recommendations and no purchase recommendation with an unresolved requirement. A fresh controlled run would be needed to establish any effect on agent errors or reward.
