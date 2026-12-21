# WebShop local Qwen calls

Task `webshop/dev/beauty/00514` used 10 of 20 allowed calls. Results are unranked.

| Call | HTTP | Input | Output | Hint tokens | Seconds | Action | Valid | Period |
|---:|---:|---:|---:|---:|---:|---|:---:|---:|
| 1 | 200 | 818 | 44 | 0 | 15.008 | search[spa gift set dry skin not tested on animals under 60 dollars] | True | 0 |
| 2 | 200 | 1727 | 198 | 0 | 42.614 | click[b08c2mp6x7] | True | 0 |
| 3 | 200 | 2190 | 136 | 0 | 27.049 | click[description] | True | 0 |
| 4 | 200 | 2871 | 144 | 19 | 50.472 | click[features] | False | 0 |
| 5 | 200 | 3531 | 156 | 0 | 57.134 | click[back to search] | True | 0 |
| 6 | 200 | 3843 | 104 | 0 | 19.071 | search[spa gift set dry skin cruelty free under 60 dollars] | True | 0 |
| 7 | 200 | 4923 | 495 | 0 | 93.92 | click[b07fndxm8l] | True | 0 |
| 8 | 200 | 5686 | 150 | 0 | 30.806 | click[description] | True | 0 |
| 9 | 200 | 6428 | 234 | 19 | 91.207 | click[buy now] | False | 0 |
| 10 | 200 | 7225 | 119 | 0 | 73.053 | click[buy now] | False | 1 |

Period is the cycle length detected after the action. Zero means no cycle. Hint tokens use the installed offline Qwen tokenizer.

[Per-turn audit](audit.json) · [Request log](calls.jsonl) · [Official trace](official/20261221_112534_webshop_794023a4/traces.jsonl) · [Result](result.json)

The local guard blocked 1 request(s) before Qwen. The first reason was `ValueError loop period 1`.
