# Team loop · Whisperer v1.1

WSDM Cup 2027 · Agentic Search over Instruction Trajectories

| Setting | Value |
| --- | --- |
| Image tag | `loop-whisperer:v1.1` |
| Method path | `algorithms/methods/whisperer_v11.py` |
| Frozen v1 comparison | `algorithms/methods/whisperer.py` |
| Runtime | `linux/amd64`, CPU, non-root, read-only application, offline |
| Algorithm options | `{}` for all three domains |

Build from the directory containing this file with Docker BuildKit and network access to public dependencies and models.

```bash
docker build --platform linux/amd64 -f docker/Dockerfile.algorithm -t loop-whisperer:v1.1 .
```

In the [official starter kit](https://github.com/wsdm2027-cup/wsdm2027-cup.github.io/tree/main/starter-kit), use `--algorithm-image loop-whisperer:v1.1 --method algorithms/methods/whisperer_v11.py`. The service contract, request protocol, agent and scoring code are unchanged. [The organizers specify empty method options](https://github.com/wsdm2027-cup/wsdm2027-cup.github.io/issues/8).

## What the method does

1. Each worker prepares an episode index over goals and a step index over the goal, prior operation and observation visible **before** each historical action. Both use BM25 and cosine similarity of normalized CLS embeddings. Reciprocal rank fusion combines the top 64 hits per channel with rank constant 60. A trajectory gets credit for its best matching step once.
2. Reset clears the task history and ranks goals. On each new state the method queries the step index and combines it with the goal ranking. It excludes the same identifier and incompatible task families. It never decodes a task ID. Identical calls reuse the response.
3. Confidence uses goal term coverage and scaled dense similarity. The starting thresholds are 0.24 for ALFWorld and HotpotQA and 0.55 for WebShop, which also requires overlap on two content terms when available. These are design settings awaiting development validation. A weak match yields silence or a short local warning.
4. The method turns a selected sequence of operation types into advice about the current objects, product constraints or evidence. Historical arguments, IDs and answers never fill in those slots. It checks changes in subgoal, new product results, invalid or repeated commands and repeated action–observation pairs. Between triggers the same text and the same public source ID stay together.
5. WebShop multiplies the combined retrieval score by the historical episode reward when present. Zero-reward demonstrations are excluded and an unknown reward leaves the rank unchanged. The reward never enters the indexed text or advice. The planner tracks option clicks by product and group even when the rendered page stays identical. It checks whole labels, exclusions and decimal price bounds. A purchase hint requires affirmative evidence from this item's title, price, listed actions and explicit option history. Ambiguous constraints can lead to abstention.
6. ALFWorld checks each heat, clean, cool and lamp operation against the observation, including object and device numbers. Lamp examples put pickup before any instruction that presupposes holding the object. HotpotQA retains v1 behavior.

No cross-encoder, online learning, external model service, GPU, training corpus, task-answer database or private data is needed. The algorithm uses only the organizer-supplied [public trajectory library](https://huggingface.co/datasets/agentic-search-review-team/agentic-search) at evaluation. The local development tools can mine optional operation-only rules from this same library. The base configuration ships without any mined rules. If present, `algorithms/methods/loop_rules.json` contains only a domain, rule type and short sequences from a fixed vocabulary. Unverified terminal answers and purchases do not count as positive training labels.

## Model provenance

Both retrieval models come from BAAI. The Docker build downloads only the tokenizer and ONNX graph from each pinned revision. The build checks the base graph checksum and runs a CPU encoding probe with networking disabled. The algorithm reads local files in `/opt/models/bge-base-en-v1.5` and makes no download requests.

If a BGE asset or encoder dependency is missing at initialization, v1.1 logs a warning and builds both indexes using BM25. The frozen v1 retains its original behavior. Malformed public inputs and incompatible embedding shapes still fail validation. A fallback run provides no dense performance evidence.

- [BGE-base-en-v1.5](https://huggingface.co/BAAI/bge-base-en-v1.5/tree/a5beb1e3e68b9ab74eb54cfd186867f64f240e1a) supplies the method's 768-dimensional embeddings. The query instruction is applied only to queries.
- [BGE-small-en-v1.5](https://huggingface.co/BAAI/bge-small-en-v1.5/tree/5c38ec7c405ec4b44b94cc5a9bb96e735b38267a) supports the starter kit's Dense Static baseline and its verification command.

## Credits and AI assistance

This design draws on [AdaMEM's conditional refresh](https://github.com/yunx-z/AdaMEM/blob/main/examples/prompt_agent/gpt4o_webshop.py#L816-L938) (Apache-2.0). The original agent can ask to refresh a strategy. Here the fixed agent stays untouched and task events drive refresh. [ExpeL's comparisons](https://github.com/LeapLabTHU/ExpeL/blob/main/agent/expel.py#L269-L369) inspired separate trial checks. [MemP's workflow construction](https://github.com/zjunlp/MemP/blob/main/ProcedureMem/memory.py#L190-L246) and [Agent Workflow Memory](https://arxiv.org/abs/2409.07429) informed the short procedure format. [ReasoningBank](https://arxiv.org/abs/2509.25140) inspired failure reminders. We independently wrote the method and imported no code or trajectories from these projects.

The historical library has no structured step outcome fields. WebShop embeds a numeric reward in terminal text. This is evidence about a whole historical purchase. It cannot label an individual click as a success or failure. No distilled rule is active.

We thank the organizers for the [starter kit and data](https://wsdm2027-cup.github.io/agenticsearch/), and the authors of [ALFWorld](https://github.com/alfworld/alfworld), [WebShop](https://github.com/princeton-nlp/WebShop) and [HotpotQA](https://hotpotqa.github.io/). Team loop specified the method. OpenAI Codex assisted with implementation, tests, packaging and documentation. Team loop retains responsibility for review and submission.
