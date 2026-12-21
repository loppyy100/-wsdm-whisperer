# WSDM Whisperer v1.2 receipts

21 December 2026 · Local development · Unranked

**Gate 1b passed. Gate 2 stopped after WebShop.** The official evaluator completed a single task and returned partial credit with `success=false`. HotpotQA was held under the stop-on-failure rule.

| Stage | Result | Qwen calls | Evidence |
|---|---|---:|---|
| Build | Pass | 0 | [loop-whisperer:v1.2](build.json) · [Docker build log](build.log) |
| Gate 1b · Docker | Pass | 0 | [Isolation, four baselines and recovery](gate1b/verify.log) · [Launch record](gate1b/verify/containers_7db77d3345/launch.json) |
| Gate 1b · ALFWorld | Pass | 0 | [50 tasks and 1,000 references](gate1b/check.log) · [v1.2 protocol](gate1b/method-probe.log) |
| Gate 1b · WebShop | Pass | 0 | [50 tasks and 1,000 references](gate1b/check.log) · [v1.2 protocol](gate1b/method-probe.log) |
| Gate 1b · HotpotQA | Pass | 0 | [50 tasks and 1,000 references](gate1b/check.log) · [v1.2 protocol](gate1b/method-probe.log) |
| Gate 2 · WebShop | Failed · 0.3333 | 11/20 | [Official score](gate2/webshop/official/20261220_223759_webshop_701adebe/summary.json) · [Per-call table](gate2/webshop/calls.md) · [Result](gate2/webshop/result.json) |
| Gate 2 · HotpotQA | Held · unscored | 0/20 | [Stop decision](summary.json) |

## WebShop

The simulator accepted 9 of 11 actions on `webshop/dev/beauty/00514`. On description pages, the agent tried unavailable controls on calls 4 and 9. Calls 5 and 10 each received a 12-token recovery hint. The final simulated purchase on call 11 ended the episode. The environment supplied no breakdown of the partial reward.

The [audit](gate2/webshop/audit.json) matched 11 local responses to 11 official requests and responses. All returned HTTP 200. There were no retries, repeated cycles or retrieval fallbacks. Prompt usage totaled 45,676 tokens, generation totaled 1,964, and the largest prompt used 7,578 of 16,384 tokens. Both hints appeared in the actual system messages.

[Official trace](gate2/webshop/official/20261220_223759_webshop_701adebe/traces.jsonl) · [Local call log](gate2/webshop/calls.jsonl) · [Runtime config](gate2/webshop/config.local.yaml) · [Docker command](gate2/webshop/command.json) · [Local Qwen server](gate2/webshop/server.json)

## Scope and preservation

The build used the unchanged `docker/Dockerfile.algorithm` in a temporary context that added `algorithms/methods/whisperer_v12.py` to the allowlist. Image ID `sha256:a07e6beb32df0d2d28cd60f38ec6532f61be811b0aea66a45c3bf18e6609e7dd`.

The official launcher ran `verify` and `check` with `--dataset all`. Its protocol tests exercise baselines. A separate two-container probe used the official client with v1.2, four public references per domain, a held-out start, duplicate requests and a synthetic invalid action. These probes made no Qwen calls. See the [Gate 1b receipt](gate1b/receipt.json).

Gate 2 used the official `run.py --smoke 1` and isolated v1.2 worker with all 1,000 WebShop references. The only changes to the previous local Qwen runtime configuration were the call cap and a loopback port for the [request guard](call_guard.py). The server used Qwen3.5-9B Q4_K_M. It stopped after WebShop. The model hash was reverified.

All 22 tracked inputs matched the [checkpoint](checkpoint.json). The [before](before.json) and [after](after.json) records match, including the v1 and v1.1 files, v1.1 image, launcher, official image and default configuration. Thresholds stayed at 0.24 for ALFWorld and HotpotQA and 0.55 for WebShop. No paid calls, submissions or model deletions occurred.

[Machine-readable summary](summary.json) · [File checksums](SHA256SUMS)
