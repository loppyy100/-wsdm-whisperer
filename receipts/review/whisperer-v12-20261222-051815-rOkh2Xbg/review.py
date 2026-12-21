"""Local review of the archived v1.2 image, with no portal or generation calls."""
from pathlib import Path
import datetime as dt
import hashlib
import json
import os
import re
import shlex
import shutil
import subprocess as sp
import sys
import tarfile
import tempfile
from zipfile import ZipFile, ZIP_DEFLATED
from tools import package
from tools.dev import ROOT, digest, read, write
from tools.verify_v13 import image, PROBE

out = Path(__file__).resolve().parent
original = read(out / "build.json")
tag = original["tag"]
tar_name = package.TAR
method = "algorithms/methods/whisperer_v12.py"
source = out / "rebuild-context"
rebuilt = tag + "-review-" + out.name.split("-")[-1].lower()
filenames = original["context_files"]
context = {**filenames, "README.md": digest(out / "package-README.md")}
delivery = ROOT / "submission.zip"
digest_file = ROOT / "submission.zip.sha256"


def check_context():
    assert __debug__ and tag == "loop-whisperer:v1.2"
    assert len(context) == 17 and set(context) == set(original["image_checks"]["files"]) | {
        "README.md", ".dockerignore", *package.DOCKERFILES}
    assert not any("v13" in name or "v14" in name for name in context)
    assert {str(p.relative_to(source)) for p in source.rglob("*") if p.is_file()} == set(context)
    for name, sha in context.items():
        path = source / name
        assert path.resolve() == path and digest(path) == sha
        if name not in {".dockerignore", "README.md"}:
            assert digest(ROOT / name) == sha
    text = (source / "README.md").read_text()
    assert method in text and tag in text and shlex.join(original["command"]) in text
    assert "!" + method in (source / ".dockerignore").read_text().splitlines()
    assert image(tag)["Id"] == original["image_id"]


def stage_sources():
    source.mkdir()
    for name in context:
        path = {".dockerignore": out / "context.dockerignore",
                "README.md": out / "package-README.md"}.get(name, ROOT / name)
        assert path.resolve() == path and path.is_file()
        dest = source / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, dest)
    assert not (ROOT / "submission.zip").exists()
    print("Staged", len(context), "source and build files")


def probe(ref):
    inspected = image(ref)
    config = inspected["Config"]
    assert (inspected["Os"], inspected["Architecture"]) == ("linux", "amd64")
    assert (config["Cmd"], config["User"]) == (["python", "-m", "algorithms.service"], "10002:10002")
    assert not config.get("Volumes") and not config.get("ExposedPorts")
    python = PROBE.replace("whisperer_v13", "whisperer_v12")
    python = python.replace("instances = {}", """
assert not any(Path("/app", n).exists() for n in ["results","resources","data",".git",".env","config.yaml","run.py","environments"])
assert not list(Path("/opt/models").rglob("*.gguf"))
p = Path("/opt/models/bge-base-en-v1.5/onnx/model.onnx")
assert hashlib.file_digest(p.open("rb"), "sha256").hexdigest() == "9bc579acdba21c253c62a9bf866891355a63ffa3442b52c8a37d75b2ccb91848"
instances = {}""")
    details = json.loads(sp.check_output(["docker", "run", "--rm", "--pull=never", "--network=none",
        "--read-only", "--cap-drop=ALL", "--security-opt=no-new-privileges",
        inspected["Id"], "python", "-c", python]))
    assert details == original["image_checks"]
    return dict(tag=ref, image_id=inspected["Id"], platform="linux/amd64", image_bytes=inspected["Size"],
                rootfs=inspected["RootFS"]["Layers"], checks=details, config=config, bge_hash_ok=True)


def rebuild():
    check_context()
    command = list(original["command"])
    command[command.index("-t") + 1] = rebuilt
    env = {k: os.environ[k] for k in ("HOME", "PATH", "LANG", "XDG_RUNTIME_DIR") if k in os.environ}
    env.update(DOCKER_BUILDKIT="1", BUILDKIT_PROGRESS="plain", HTTP_PROXY="http://127.0.0.1:7890",
               HTTPS_PROXY="http://127.0.0.1:7890", NO_PROXY="127.0.0.1,localhost")
    print("Verifying the packaged sources under a separate local tag", shlex.join(command),flush=True)
    sp.run(command, cwd=source, env=env, check=True)
    current, new = probe(tag), probe(rebuilt)
    assert new["config"] == current["config"] and new["checks"] == current["checks"]
    result = dict(recorded=original["command"], command=command, registry_push=False, files=context,
                  original=current, rebuilt=new, equivalent_config=True, equivalent_sources=True,
                  identical_rootfs=current["rootfs"] == new["rootfs"], verified=True)
    check_context()
    write(out / "build-check.json", result)
    print("Image rebuild verified", new["image_id"], "identical layer hashes", result["identical_rootfs"])


def export():
    check_context()
    assert not delivery.exists() and not digest_file.exists()
    gate = read(out / "gate1b/receipt.json")
    rebuild = read(out / "build-check.json")
    assert rebuild["verified"] and rebuild["files"] == context and image(rebuilt)["Id"] == rebuild["rebuilt"]["image_id"]
    assert gate["complete"] and gate["method"] == method and gate["method_sha256"] == context[method]
    assert gate["model_calls"] == 0 and gate["images"]["algorithm"] == original["image_id"]
    assert all(gate["checks"][check]["passed"] for check in ("verify", "check"))
    assert all(gate["domains"][d]["protocol"]["passed"] for d in ("alfworld", "webshop", "hotpotqa"))
    with tempfile.TemporaryDirectory(dir=out, prefix="export-") as scratch:
        tar = Path(scratch) / tar_name
        sp.run(["docker", "image", "save", "--output", str(tar), tag], check=True)
        # Use the starter kit's read-only integrity verifier with the v1.2 tag.
        package.IMAGE = tag
        checked = package.verify_export(tar, original["image_id"])
        with tarfile.open(tar, mode="r:") as archive:
            manifest, = json.load(archive.extractfile("manifest.json"))
            assert manifest["RepoTags"] == [tag]
            cfg = json.load(archive.extractfile(manifest["Config"]))
            assert cfg["rootfs"]["diff_ids"] == rebuild["original"]["rootfs"]
            assert cfg["config"]["Cmd"] == ["python", "-m", "algorithms.service"]
            # Python's base image supplies a public signing key fingerprint.
            # Reject any extra environment fields, including credentials.
            env = dict(s.split("=", 1) for s in cfg["config"]["Env"])
            assert cfg["config"]["Env"] == rebuild["original"]["config"]["Env"]
            assert set(env) == {"PATH", "LANG", "GPG_KEY", "PYTHON_VERSION", "PYTHON_SHA256",
                                "PYTHONUNBUFFERED", "PYTHONDONTWRITEBYTECODE", "HOME", "HF_HOME",
                                "HF_HUB_OFFLINE", "TOKENIZERS_PARALLELISM", "OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS"}
            assert re.fullmatch("[0-9A-F]{40}", env["GPG_KEY"])
            checked["environment_keys"] = sorted(env)
            assert cfg["config"]["User"] == "10002:10002"
            checked.update(repo_tags=manifest["RepoTags"], config_user=cfg["config"]["User"],
                           command=cfg["config"]["Cmd"], rootfs_verified=True)
        print("Verified tagged Docker save", checked, flush=True)
        expected = {**context, tar_name: digest(tar)}
        pending = Path(scratch) / delivery.name
        with ZipFile(pending, "x", compression=ZIP_DEFLATED, compresslevel=3, allowZip64=True) as bundle:
            for name in sorted(expected):
                bundle.write(tar if name == tar_name else source / name, name)
        members = []
        with ZipFile(pending) as bundle:
            assert sorted(bundle.namelist()) == sorted(expected)
            roots = sorted({name.split("/")[0] for name in bundle.namelist()})
            assert roots == [".dockerignore", "README.md", tar_name, "algorithms", "docker"]
            for entry in bundle.infolist():
                name = entry.filename
                with bundle.open(entry) as stream:
                    sha = hashlib.file_digest(stream, "sha256").hexdigest()
                assert sha == expected[name]
                members.append(dict(name=name, sha256=sha, bytes=entry.file_size, stored_bytes=entry.compress_size))
        check_context()
        sha = digest(pending)
        info = dict(archive=delivery.name, zip_bytes=pending.stat().st_size, zip_sha256=sha,
                    method=method, image_id=original["image_id"], docker_export=checked,
                    top_level=roots, member_count=len(members), members=members, digest_verified=True,
                    official_verified=True, all_domain_probes=True, full_dev_run=False, local_only=True,
                    paid_calls=0, model_calls=0, submissions=0, threshold_changes=0, model_deletions=0,
                    approval="Awaiting Tobi review", created=dt.datetime.now().astimezone().isoformat())
        # Exclusive creation. Never overwrite a pre-existing review package.
        os.link(pending, delivery)
        with digest_file.open("x") as checksum:
            checksum.write(f"{sha}  {delivery.name}\n")
        write(out / "contents.json", info)
        print("Local review only", sha, delivery, info["zip_bytes"], "bytes", flush=True)


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Checks must be enabled")
    {"stage":stage_sources, "rebuild":rebuild, "export":export}[sys.argv[1]]()
