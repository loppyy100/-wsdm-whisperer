from pathlib import Path
import datetime as dt, json, os, shutil, subprocess as sp, tempfile, shlex
from tools.package import sources, inspect, ROOT, BUILD, digest, read, write
out=Path(__file__).resolve().parent
name="loop-whisperer:v1.2"
method="algorithms/methods/whisperer_v12.py"
official="agentic-official:cpu"
def now(): return dt.datetime.now().astimezone().isoformat(timespec="seconds")
def image(tag):
    return json.loads(sp.check_output(["docker","image","inspect",tag]))[0]
def fingerprint():
    files={x:digest(ROOT/x) for x in ("receipts/build.json","docker/launch.py","docker/compose.yaml","config.yaml","run.py",method)}
    return {"frozen_sources":sources(),"other_files":files, "v11":inspect(),"official":image(official)['Id']}
if __name__=="__main__":
    print("Start",now(),flush=True)
    original=fingerprint()
    assert original["frozen_sources"]==read(BUILD)["files"] and original["v11"]["image_id"]==read(BUILD)["image_id"]
    assert original["other_files"][method]=="f715a85f022f258d7057161cff7eab1c958cd37b90b4f49fba07c4acbe9307eb"
    assert not sp.check_output(["docker","image","ls","--quiet",name]).strip()
    write(out/"before.json",original)
    source={**sources(),method:digest(ROOT/method)}
    command=["docker","build","--platform","linux/amd64","-f","docker/Dockerfile.algorithm","-t",name,
             "--network=host","--build-arg","HTTPS_PROXY","--build-arg","HTTP_PROXY","--build-arg","NO_PROXY","."]
    env=dict(os.environ,DOCKER_BUILDKIT="1",BUILDKIT_PROGRESS="plain",HTTP_PROXY="http://127.0.0.1:7890",
             HTTPS_PROXY="http://127.0.0.1:7890",NO_PROXY="localhost,127.0.0.1")
    with tempfile.TemporaryDirectory(dir=out,prefix="build-context-") as folder:
        stage=Path(folder)
        for filename,sha in source.items():
            p=stage/filename
            p.parent.mkdir(parents=True,exist_ok=True)
            shutil.copyfile(ROOT/filename,p)
            assert digest(p)==sha
        with (stage/".dockerignore").open("a") as f: f.write("\n!"+method+"\n")
        shutil.copyfile(stage/".dockerignore",out/"context.dockerignore")
        manifest={filename:digest(stage/filename) for filename in source}
        print(shlex.join(command),flush=True)
        sp.run(command,cwd=folder,env=env,check=True)
    img=image(name)
    assert (img["Os"],img["Architecture"],img["Config"]["User"],img["Config"]["Cmd"])==("linux","amd64","10002:10002",["python","-m","algorithms.service"])
    assert not img["Config"].get("Volumes") and img["Id"]!=original["v11"]["image_id"]
    probe="""from pathlib import Path
import sys, hashlib, json
from algorithms.methods.whisperer_v12 import create_algorithm
files={str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in Path("algorithms").rglob("*") if p.is_file()}
assert files==json.loads(sys.argv[1]),files
checks={}
for d in ("alfworld","webshop","hotpotqa"):
    obj=create_algorithm({"domain":d,"options":{}})
    assert type(obj).__module__=="algorithms.methods.whisperer_v12" and obj.mode=="hybrid" and obj.domain==d
    checks[d]={"module":type(obj).__module__,"mode":obj.mode,"threshold":obj.threshold}
print(json.dumps({"files":files, "instances":checks}))"""
    check=json.loads(sp.check_output(["docker","run","--rm","--network","none","--read-only","--cap-drop=ALL","--security-opt","no-new-privileges","--tmpfs","/tmp:rw,noexec,nosuid",img["Id"],"python","-c",probe,json.dumps({x:h for x,h in manifest.items() if x.startswith("algorithms/")})]))
    assert fingerprint()==original
    receipt={"tag":name,"image_id":img["Id"],"platform":"linux/amd64","bytes":img["Size"],"command":command,"context_files":manifest,"image_checks":check,"before_unchanged":True,"complete":True,"end":now()}
    write(out/"build.json",receipt)
    print(json.dumps({k:v for k,v in receipt.items() if k not in ("image_checks","context_files")}),check["instances"],flush=True)
