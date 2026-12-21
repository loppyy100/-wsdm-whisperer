# Team loop · Whisperer v1.2

WSDM Cup 2027 · Agentic Search over Instruction Trajectories

| Setting | Value |
| --- | --- |
| Image | `loop-whisperer:v1.2` |
| Method | `algorithms/methods/whisperer_v12.py` |
| Algorithm options | `{}` for ALFWorld, WebShop and HotpotQA |
| Platform | `linux/amd64`, CPU, user `10002:10002` |
| Service | `python -m algorithms.service` |

## Load or rebuild

From the unpacked archive root, load the supplied image with `docker load -i algorithm-image.tar`. Use the starter kit's official launcher with `--algorithm-image loop-whisperer:v1.2 --method algorithms/methods/whisperer_v12.py`.

The original BuildKit command was run in a clean context containing the sources and build files at this archive's root. It requires access to the public base image, Python package index and model files at build time. Proxy arguments take their values from the builder's environment when configured.

```bash
docker build --platform linux/amd64 -f docker/Dockerfile.algorithm -t loop-whisperer:v1.2 --network=host --build-arg HTTPS_PROXY --build-arg HTTP_PROXY --build-arg NO_PROXY .
```

The application runs offline. The starter kit supplies the evaluator, environment, public trajectories and task observations at evaluation time. The container uses the supplied algorithm service and protocol.

## Method

Whisperer prepares goal and step indexes over the [organizer's public trajectories](https://huggingface.co/datasets/agentic-search-review-team/agentic-search). It combines BM25 with cosine similarity on normalized embeddings by reciprocal rank fusion. Each trajectory contributes its strongest matching step. The method excludes self-retrieval and incompatible task families. The default confidence thresholds are 0.24 for ALFWorld and HotpotQA and 0.55 for WebShop. WebShop also weights matches by demonstrated purchase reward when available.

Version 1.2 uses short guidance at task starts, subgoal changes, shopping page or option changes, invalid actions and repeated cycles. Routine calls can return empty guidance. Repeated requests for the same state reuse the response. The method estimates a guidance budget of 72, 48 or 30 tokens from the visible history. The fixed agent decides what action to take. Earlier method files in this archive implement the shared retrieval and planning logic imported by v1.2.

## Models and data

The Dockerfile fetches the tokenizer and ONNX graph for each pinned BAAI model. The algorithm uses the local [BGE-base-en-v1.5](https://huggingface.co/BAAI/bge-base-en-v1.5/tree/a5beb1e3e68b9ab74eb54cfd186867f64f240e1a) revision `a5beb1e3e68b9ab74eb54cfd186867f64f240e1a` in `/opt/models/bge-base-en-v1.5`. The Dockerfile checks its graph SHA-256 and runs a CPU encoding probe. If the encoder dependency or assets are unavailable, the method logs a warning and falls back to BM25.

The starter kit's Dense Static baseline uses [BGE-small-en-v1.5](https://huggingface.co/BAAI/bge-small-en-v1.5/tree/5c38ec7c405ec4b44b94cc5a9bb96e735b38267a) revision `5c38ec7c405ec4b44b94cc5a9bb96e735b38267a`. The package includes no external training corpus, task data, answer labels, prebuilt trajectory index, distilled rules, agent model or credentials.

## Credits

We thank the [organizers](https://wsdm2027-cup.github.io/agenticsearch/) and the authors of [ALFWorld](https://github.com/alfworld/alfworld), [WebShop](https://github.com/princeton-nlp/WebShop) and [HotpotQA](https://hotpotqa.github.io/). [AdaMEM](https://github.com/yunx-z/AdaMEM), [ExpeL](https://github.com/LeapLabTHU/ExpeL), [MemP](https://github.com/zjunlp/MemP), [Agent Workflow Memory](https://arxiv.org/abs/2409.07429) and [ReasoningBank](https://arxiv.org/abs/2509.25140) informed the design. We imported no code or trajectories from these projects. Team loop specified the method and retains responsibility for review and submission. OpenAI Codex assisted with implementation, testing, documentation and packaging.
