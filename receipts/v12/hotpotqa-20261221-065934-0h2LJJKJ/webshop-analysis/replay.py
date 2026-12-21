"""Offline replay of the recorded WebShop simulator path. Run from the starter kit."""
import json, pathlib, tempfile, subprocess as sp, hashlib
from pathlib import Path
root=Path.cwd()
here=Path(__file__).resolve().parent
out=here.parent
def read(p):return json.loads(p.read_text())
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def save(p,obj):p.write_text(json.dumps(obj,ensure_ascii=False,indent=2)+"\n")
old=out.parent/read(out/"continuation.json")["prior_run"]
ws=old/"gate2/webshop"
source=ws/read(ws/"audit.json")["source"]
result=read(ws/"result.json")
assert sha(source)==result["traces_sha256"]
events=[json.loads(x) for x in source.read_text().splitlines()]
assert all(r["task_id"]==result["task_id"] for r in events)
reset,=[r for r in events if r["event"]=="reset"]
actions=[r for r in events if r["event"]=="action"]
assert [r["action"] for r in actions]==result["actions"] and len(actions)==11
def snap(r): return {k:v for k,v in r.items() if k not in {"event","task_id","goal","time","action"}}
lock=read(root/"docker/source-lock.json")["webshop"]
pins={f:lock["files"][f] for f in ["web_agent_site/engine/goal.py","web_agent_site/envs/web_agent_text_env.py"]}
req=dict(task=result["task_id"],score=result["score"],initial=snap(reset),steps=[dict(action=r["action"],**{"return":snap(r)}) for r in actions],
         pins=pins,adapter_sha256=sha(root/"environments/webshop.py"),base_adapter_sha256=sha(root/"environments/__init__.py"))
image=read(out/"gate1b/receipt.json")["images"]["official"]
assert image==result["images"]["official"]
with tempfile.TemporaryDirectory(prefix="score-stage-",dir=out) as scratch:
    folder=Path(scratch)
    for sub in ("data","resources"):
        (folder/sub).mkdir()
        src=root/sub/"webshop"
        assert not src.is_symlink() and not any(f.is_symlink() for f in src.rglob("*"))
        sp.run(["cp","--recursive","--reflink=always","--",src,folder/sub],check=True)
    sp.run(["chcon","--recursive","--no-dereference","--type=container_file_t",folder],check=True)
    cmd=["docker","run","--rm","--pull=never","--network","none","--read-only","--user","10001:10001",
         "--cap-drop=ALL","--security-opt=no-new-privileges","--pids-limit=512","--tmpfs","/tmp:rw,exec,nosuid,size=4g,mode=1777",
         "--volume",str(folder/"data")+":/app/data:ro","--volume",str(folder/"resources")+":/app/resources:ro",
         "-i","--entrypoint","python",image,"-c",(here/"score_replay.py").read_text()]
    proc=sp.run(cmd,input=json.dumps(req),text=True,stdout=sp.PIPE,stderr=sp.STDOUT,timeout=240)
    (here/"replay.log").write_text(proc.stdout)
    print(proc.stdout,flush=True)
    proc.check_returncode()
    proof,=[json.loads(l.split(" ",1)[1]) for l in proc.stdout.splitlines() if l.startswith("SCORE_AUDIT ")]
    proof.update(official_image=image,source_trace=str(source.relative_to(out.parent)),trace_sha256=sha(source),
                 engine_commit=lock["commit"],source_pins=pins,adapter_sha256=req["adapter_sha256"],
                 base_adapter_sha256=req["base_adapter_sha256"],script_sha256=sha(here/"score_replay.py"))
    save(here/"score.json",proof)
