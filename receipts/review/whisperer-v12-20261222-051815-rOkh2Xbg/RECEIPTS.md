# Whisperer v1.2 mid-term package review

**Ready for Tobi’s local approval.** The [submission ZIP](../../../submission.zip) remains local. No portal interaction, upload or submission occurred. This review covers the package and its execution in the starter kit. It provides no new live task scores.

| Approval item | Verified value |
| --- | --- |
| Archive | `submission.zip` · 459,270,501 bytes · 437.99 MiB |
| [SHA-256](../../../submission.zip.sha256) | `3fdc09f5a94609cf8432ef8c5f7944f2b34abbc1a911e730aed5d37be9a4301f` |
| Exported tag | `loop-whisperer:v1.2` |
| Exported image ID | `sha256:a07e6beb32df0d2d28cd60f38ec6532f61be811b0aea66a45c3bf18e6609e7dd` |
| Platform | Linux amd64 · CPU · `10002:10002` · read-only application |
| Method | `algorithms/methods/whisperer_v12.py` |
| Options | `{}` for every domain |
| Frozen hybrid thresholds | ALFWorld 0.24 · WebShop 0.55 · HotpotQA 0.24 |

## Exact contents

The [starter kit’s submission instructions](../../../STARTER.md#5-submit-your-method) specify five top-level items. All 18 files below are at their required relative paths. The checksum sidecar and review receipts stay outside the ZIP.

| ZIP member | Bytes |
| --- | ---: |
| `.dockerignore` | 758 |
| `README.md` | 3,953 |
| `algorithm-image.tar` | 460,131,328 |
| `algorithms/__init__.py` | 1,143 |
| `algorithms/base.py` | 2,962 |
| `algorithms/baselines/bm25.py` | 5,455 |
| `algorithms/baselines/dense_static.py` | 10,786 |
| `algorithms/baselines/no_retrieval.py` | 679 |
| `algorithms/baselines/random.py` | 5,143 |
| `algorithms/methods/example.py` | 621 |
| `algorithms/methods/shop_v11.py` | 17,012 |
| `algorithms/methods/whisperer.py` | 31,840 |
| `algorithms/methods/whisperer_v11.py` | 9,238 |
| `algorithms/methods/whisperer_v12.py` | 9,493 |
| `algorithms/protocol.py` | 2,299 |
| `algorithms/service.py` | 6,041 |
| `docker/Dockerfile.algorithm` | 1,768 |
| `docker/requirements.algorithm.txt` | 235 |

The two earlier Whisperer modules and the WebShop helper implement code imported by v1.2. The Docker export contains one algorithm image with the pinned BGE-base and BGE-small retrieval assets. No v1.3 or v1.4 code, Qwen weights, agent image, task data, traces, credentials or local configuration were packaged. The [packaged README](package-README.md) describes the image, build command, method, empty options and model provenance. The [allowlist](context.dockerignore) matches the archived v1.2 build. The workspace README and allowlist retain their original hashes.

[All file hashes and sizes](contents.json) · [ZIP listing](zip-list.txt) · [ZIP integrity](zip-integrity.log) · [Embedded layers and application hashes](archive-audit.json)

## Evidence for approval

- **Build.** The [rebuild log](rebuild.log) records the exact original command with a separate local review tag. BuildKit reused cached layers. The rebuild's image index differs because the build attestation changed. Its Linux runtime manifest, image configuration, filesystem layers, 13 application files, retrieved model graph hash and per-domain settings match the frozen v1.2 image. The ZIP exports the original frozen tag. See the [image comparison](build-check.json) and [original build](build.json).
- **Docker verification.** [Verify](gate1b/verify.log) passed isolation, four baseline protocols and container recovery. [Check](gate1b/check.log) passed on ALFWorld, WebShop and HotpotQA with 50 tasks and 1,000 references each. [The separate v1.2 protocol probes](method-probe.log) passed in all three domains using four references per domain, an unseen initial state, an invalid-action fixture and repeated calls. There was no retrieval fallback. [Commands and image IDs](gate1b/receipt.json)
- **Archive.** The [export verifier](review.py) checked the tagged Docker manifest, OCI digests, image settings, and the size and checksum of every ZIP entry. Its initial environment-name filter flagged the Python base image's public GPG fingerprint. The final check validates all environment names, the 40-hex-digit fingerprint format and agreement with the frozen image. [Verified export](export-verified.log)
- **Independent readback.** [The archive audit](audit_archive.py) streamed the ZIP and scanned all 11 Docker layers. The files under `/app` matched the 13 packaged application sources. The readback and `unzip -t` both passed.
- **Scope.** No paid calls, new live agent runs, threshold changes, external submissions or model deletions. Existing v1.2 evidence includes [a successful ALFWorld CPU diagnostic using a substitute PDDL interpreter](../../v12/live-cpu-20261220-1954/summary.json), [WebShop partial credit](../../v12/resume-20261221-063328-E94PVI4c/RECEIPTS.md) and [a HotpotQA failure](../../v12/hotpotqa-20261221-065934-0h2LJJKJ/gate2/hotpotqa/result.json). This review establishes packaging and local protocol readiness only. No full ranked evaluation was run.

[Review file checksums](SHA256SUMS)
