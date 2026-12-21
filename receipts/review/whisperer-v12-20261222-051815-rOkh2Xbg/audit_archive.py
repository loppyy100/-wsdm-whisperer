"""Read the delivered ZIP and its Docker layers without loading or extracting an image."""
import hashlib
import json
from pathlib import Path
import re
import shutil
import tarfile
import tempfile
from zipfile import ZipFile

from tools.dev import ROOT, digest, read, write

out = Path(__file__).resolve().parent
receipt = read(out / "contents.json")
gate = read(out / "gate1b/receipt.json")
build = read(out / "build-check.json")
archive = ROOT / "submission.zip"
assert __debug__ and digest(archive) == receipt["zip_sha256"]
assert (ROOT / "submission.zip.sha256").read_text() == receipt["zip_sha256"] + "  submission.zip\n"
assert receipt["image_id"] == gate["images"]["algorithm"] == build["original"]["image_id"]
assert build["identical_rootfs"] and build["equivalent_config"]
expected = {r["name"]: r["sha256"] for r in receipt["members"]}
sources = build["original"]["checks"]["files"]
assert len(sources) == 13 and len(expected) == 18
assert set(expected) == set(sources) | {"README.md", ".dockerignore", "algorithm-image.tar",
                                        "docker/Dockerfile.algorithm", "docker/requirements.algorithm.txt"}
assert not any("v13" in f or "v14" in f for f in expected)
app = {}
models = []
secret_pattern = re.compile(rb"-----BEGIN [A-Z ]*PRIVATE KEY-----|sk-[A-Za-z0-9_-]{27,}|hf_[A-Za-z0-9]{30,}")
with ZipFile(archive) as package, tempfile.TemporaryFile(dir=out) as image:
    assert sorted(package.namelist()) == sorted(expected)
    for member in package.infolist():
        name = member.filename
        assert not (member.flag_bits & 1) and not member.is_dir()
        assert (member.external_attr >> 16) & 0o170000 == 0o100000
        if name == "algorithm-image.tar":
            with package.open(name) as src:
                shutil.copyfileobj(src, image, length=1 << 20)
            image.seek(0)
            assert hashlib.file_digest(image, "sha256").hexdigest() == expected[name]
            image.seek(0)
        else:
            body = package.read(name)
            assert not secret_pattern.search(body)
            assert hashlib.sha256(body).hexdigest() == expected[name] == digest(out / "rebuild-context" / name)
    with tarfile.open(fileobj=image, mode="r:") as tar:
        manifest, = json.load(tar.extractfile("manifest.json"))
        assert manifest["RepoTags"] == ["loop-whisperer:v1.2"]
        config = tar.extractfile(manifest["Config"]).read()
        assert "sha256:" + hashlib.sha256(config).hexdigest() == receipt["docker_export"]["config_digest"]
        assert not secret_pattern.search(config)
        refs = json.load(tar.extractfile("index.json"))["manifests"]
        descriptor, = refs
        assert descriptor["digest"] == receipt["image_id"]
        layer_ids = json.loads(config)["rootfs"]["diff_ids"]
        assert layer_ids == build["original"]["rootfs"]
        for layer in manifest["Layers"]:
            with tar.extractfile(layer) as src, tarfile.open(fileobj=src, mode="r|*") as filesystem:
                for member in filesystem:
                    name = member.name.removeprefix("./")
                    if member.isdir():
                        continue
                    assert not name.endswith(".gguf")
                    if name.startswith("app/"):
                        key = name[4:]
                        assert key in sources and member.isfile() and key not in app, name
                        stream = filesystem.extractfile(member)
                        app[key] = hashlib.file_digest(stream, "sha256").hexdigest()
                    if name.startswith("opt/models/") and member.isfile() and member.size > 100000:
                        models.append(dict(path=name, bytes=member.size))
assert app == sources
summary = dict(zip_sha256=receipt["zip_sha256"], checked_members=len(expected), top_level=receipt["top_level"],
               image_id=receipt["image_id"], layers_inspected=len(layer_ids), no_gguf=True,
               algorithm_image_files=app, application_matches_package=True, large_model_assets=models,
               matches_rebuild_context=True, config_and_rootfs_match=True, submitted=False)
write(out / "archive-audit.json", summary)
print("PASS",len(expected),"ZIP entries,",len(layer_ids),"image layers,",len(app),"application files")
