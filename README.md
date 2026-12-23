# Team loop · Whisperer v1.2

WSDM Cup 2027 · Agentic Search over Instruction Trajectories

| Setting | Value |
| --- | --- |
| Image | `loop-whisperer:v1.2-indexed4-xv03natl` |
| Method | `algorithms/methods/whisperer_v12.py` |
| Algorithm options | `{}` for ALFWorld, WebShop and HotpotQA |
| Platform | `linux/amd64`, CPU, user `10002:10002` |
| Service | `python -m algorithms.service` |

## Load or rebuild

From the unpacked archive root, load the supplied image with `docker load -i algorithm-image.tar`. Use the starter kit's official launcher with `--algorithm-image loop-whisperer:v1.2-indexed4-xv03natl --method algorithms/methods/whisperer_v12.py`.

The packaged image was built offline on the team's frozen v1.2 image `sha256:a07e6beb32df0d2d28cd60f38ec6532f61be811b0aea66a45c3bf18e6609e7dd` with the following command in this directory.

```bash
docker build --platform=linux/amd64 --network=none --pull=false --progress=plain -t loop-whisperer:v1.2-indexed4-xv03natl -f - . <<'EOF'
FROM loop-whisperer:v1.2
COPY algorithms/ algorithms/
EOF
```

To rebuild independently, use the complete supplied Dockerfile below. It requires access to the public base image, Python package index and model files at build time. Proxy arguments take their values from the builder's environment when configured.

```bash
docker build --platform linux/amd64 -f docker/Dockerfile.algorithm -t loop-whisperer:v1.2-indexed4-xv03natl --network=host --build-arg HTTPS_PROXY --build-arg HTTP_PROXY --build-arg NO_PROXY .
```

The application runs offline. The starter kit supplies the evaluator, environment, public trajectories and task observations at evaluation time. The container uses the supplied algorithm service and protocol.

## Method

Whisperer prepares goal and step indexes over the [organizer's public trajectories](https://huggingface.co/datasets/agentic-search-review-team/agentic-search). It combines BM25 with cosine similarity on normalized embeddings by reciprocal rank fusion. Each trajectory contributes its strongest matching step. The method excludes self-retrieval and incompatible task families. The default confidence thresholds are 0.24 for ALFWorld and HotpotQA and 0.55 for WebShop. WebShop also weights matches by demonstrated purchase reward when available.

Version 1.2 uses short guidance at task starts, subgoal changes, shopping page or option changes, invalid actions and repeated cycles. Routine calls can return empty guidance. Repeated requests for the same state reuse the response. The method estimates a guidance budget of 72, 48 or 30 tokens from the visible history. The fixed agent decides what action to take. Earlier method files in this archive implement the shared retrieval and planning logic imported by v1.2.

## Models and data

The Dockerfile fetches the tokenizer and ONNX graph for each pinned BAAI model. The algorithm uses the local [BGE-base-en-v1.5](https://huggingface.co/BAAI/bge-base-en-v1.5/tree/a5beb1e3e68b9ab74eb54cfd186867f64f240e1a) revision `a5beb1e3e68b9ab74eb54cfd186867f64f240e1a` in `/opt/models/bge-base-en-v1.5`. The Dockerfile checks its graph SHA-256 and runs a CPU encoding probe. If the encoder dependency or assets are unavailable, the method logs a warning and falls back to BM25.

The starter kit's Dense Static baseline uses [BGE-small-en-v1.5](https://huggingface.co/BAAI/bge-small-en-v1.5/tree/5c38ec7c405ec4b44b94cc5a9bb96e735b38267a) revision `5c38ec7c405ec4b44b94cc5a9bb96e735b38267a`. The package includes no external training corpus, task data, answer labels, distilled rules, agent model or credentials.

The six FP32 NumPy matrices under `algorithms/methods/v12_index/` contain normalized goal and step vectors for the public trajectory collection linked above. They were generated in the frozen image by BGE-base using batches of 16, two intra-op threads and the existing 128-token limit. Each filename is the SHA-256 of the compact UTF-8 JSON array of distinct texts in original length-sorted order. The manifest checks each matrix. Missing or mismatched tables trigger local encoding of the supplied corpus. Both BM25 indexes and dense row mappings are built from the evaluator's corpus. Runtime ONNX uses 4 intra-op threads and one inter-op thread with intra-op spinning enabled.

## Credits

We thank the [organizers](https://wsdm2027-cup.github.io/agenticsearch/) and the authors of [ALFWorld](https://github.com/alfworld/alfworld), [WebShop](https://github.com/princeton-nlp/WebShop) and [HotpotQA](https://hotpotqa.github.io/). [AdaMEM](https://github.com/yunx-z/AdaMEM), [ExpeL](https://github.com/LeapLabTHU/ExpeL), [MemP](https://github.com/zjunlp/MemP), [Agent Workflow Memory](https://arxiv.org/abs/2409.07429) and [ReasoningBank](https://arxiv.org/abs/2509.25140) informed the design. We imported no code or trajectories from these projects. Team loop specified the method and retains responsibility for review and submission. OpenAI Codex assisted with implementation, testing, documentation and packaging.

## Rebuild public matrices

After loading the image, run `python3 regenerate.py new_index` from the starter kit. Hashes cover trajectories.jsonl.

```python
"""Run with Python 3.11+ from the starter-kit root after loading algorithm-image.tar."""
from pathlib import Path
import base64
import hashlib
import json
import subprocess
import sys

sys.path.insert(0, str(Path.cwd()))
from environments import load_trajectories

IMAGE = 'loop-whisperer:v1.2-indexed4-xv03natl'
INPUTS = {
    'webshop': 'c982eec7e6add4759c817545d48be6d86e1f7cb9e0c3d6ba875211c87f3c1f9f',
    'hotpotqa': '00da6060fdc2cb152fda7bec3b17e840306006651dd542f230b170164d974dbb',
    'alfworld': 'e3a8e7310475a1e76c454a99c1647603fc3e7d1bd791d0ce60505944fe097abb'
}
PROBE = """
import json, io, base64, hashlib, sys
from algorithms import create_algorithm
from algorithms.methods import whisperer as w
from pathlib import Path
import numpy as np

def sha(data):
    return hashlib.sha256(data).hexdigest()

manifest = json.loads(Path(w.__file__).with_name('v12_index').joinpath('sha256.json').read_text())
read_table = w.corpus_vectors
def generate(encoder, texts):
    key = sha(json.dumps(texts, ensure_ascii=False, separators=(',', ':')).encode())
    array = read_table(encoder, texts) if sys.argv[2] == 'verify' else encoder.encode(texts)
    f = io.BytesIO()
    np.save(f, array, allow_pickle=False)
    data = f.getvalue()
    assert sha(data) == manifest[key]
    print(key, manifest[key], base64.b64encode(data).decode(), flush=True)
    return array

w.corpus_vectors = generate
agent = create_algorithm('algorithms/methods/whisperer_v12.py', domain=sys.argv[1], options={'threads': 2})
agent.prepare(json.load(sys.stdin))
assert agent.mode == 'hybrid'
"""
if __name__ == '__main__':
    dest = Path(sys.argv[1])
    mode = 'verify' if sys.argv[2:] == ['--verify'] else 'regenerate'
    dest.mkdir(parents=True, exist_ok=False)
    manifest = {}
    for domain, expected in INPUTS.items():
        corpus, meta = load_trajectories(Path('data') / domain)
        assert meta['corpus_sha256'] == expected and len(corpus) == 1000
        cmd = ['docker', 'run', '--rm', '-i', '--pull=never', '--network=none',
               '--cpus=4', '--memory=8g', '--memory-swap=8g', '--read-only',
               IMAGE, 'python', '-B', '-c', PROBE, domain, mode]
        result = subprocess.check_output(cmd, input=json.dumps(corpus).encode())
        assert len(result.splitlines()) == 2
        for line in result.decode().splitlines():
            key, checksum, encoded = line.split()
            data = base64.b64decode(encoded, validate=True)
            assert hashlib.sha256(data).hexdigest() == checksum
            (dest / (key + '.npy')).write_bytes(data)
            manifest[key] = checksum
        print(domain, mode, 'verified', flush=True)
    assert len(manifest) == 6
    (dest / 'sha256.json').write_text(json.dumps(manifest, indent=2) + chr(10))
```
