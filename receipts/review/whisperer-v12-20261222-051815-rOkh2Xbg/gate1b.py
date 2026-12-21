from build_v12 import *
from tools.fedora_verify import stage
from tools.dev import DOMAINS
import re,sys
dest=out/"gate1b"
dest.mkdir()
b=read(out/"build.json")
orig=read(out/"before.json")
images={"algorithm":b["image_id"],"official":orig["official"]}
assert b["complete"] and image(name)["Id"]==b["image_id"] and fingerprint()==orig
receipt={"method":method,"images":images,"method_sha256":digest(ROOT/method),"start":now(),"complete":False,
         "model_calls":0,"dataset":"all","checks":{},"domains":{}}
def save():
    write(dest/"receipt.json",receipt)
save()
with tempfile.TemporaryDirectory(prefix="stage-",dir=out) as tmp:
    folder=Path(tmp)
    stage(folder)
    env={k:os.environ[k] for k in ("HOME","PATH","LANG","XDG_RUNTIME_DIR") if k in os.environ}
    env["TMPDIR"]=str(folder/"tmp")
    for operation in ("verify","check"):
        target=folder/"results"/operation
        cmd=[sys.executable,"-B","docker/launch.py",operation,"--dataset","all","--method",method,
             "--algorithm-image",name,"--official-image",official,"--config",str(ROOT/"config.yaml"),
             "--data",str(folder/"data"),"--resources",str(folder/"resources"),"--output",str(target)]
        print(now(),shlex.join(cmd),flush=True)
        rec=receipt["checks"][operation]={"command":cmd,"start":now()}
        save()
        with (dest/(operation+".log")).open("x") as f:
            p=sp.run(cmd,cwd=ROOT,env=env,stdout=f,stderr=sp.STDOUT)
        logs=(dest/(operation+".log")).read_text()
        print(logs,flush=True)
        rec.update(returncode=p.returncode,end=now())
        for meta in target.glob("containers_*/*.json"):
            saved=dest/operation/meta.parent.name
            saved.mkdir(parents=True,exist_ok=True)
            shutil.copyfile(meta,saved/meta.name)
        save()
        p.check_returncode()
        launch,=(dest/operation).glob("*/launch.json")
        meta=read(launch)
        assert meta["method"]==method and meta["images"]==images and meta["command"]==operation
        assert not (launch.parent/"launch_error.json").exists()
        if operation=="verify":
            assert read(launch.parent/"host_isolation_check.json")["passed"]
            assert "Algorithm filesystem, identity, capability and egress probes passed." in logs
            assert all("PASS two-container protocol: "+x in logs for x in ("no_retrieval","random","bm25","dense_static"))
            assert "PASS trusted-host algorithm-container replacement and recovery" in logs
        else:
            for d in DOMAINS:
                assert d+": 50 tasks; 1000 loaded references; checks passed. No model calls." in logs
                receipt["domains"][d]={"tasks":50,"loaded_references":1000,"check":True}
        rec["passed"]=True
        save()
assert fingerprint()==orig
receipt.update(official_passed=True,official_end=now())
save()
print("Official launcher verify and check passed. Pending v1.2 protocol probes.")
