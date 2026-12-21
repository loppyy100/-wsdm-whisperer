"""Reconstruct the fixed WebShop goal eligibility mask, without generating any guidance or actions."""
import hashlib, json, subprocess, pathlib
from environments import load_trajectories
from pathlib import Path
here=Path(__file__).resolve().parent
out=here.parent
def read(p):return json.loads(p.read_text())
old=out.parent/read(out/"continuation.json")["prior_run"]
ws=old/"gate2/webshop"
meta=read((ws/read(ws/"audit.json")["source"]).with_name("config.json"))
data,report=load_trajectories(Path("data/webshop"))
assert len(data)==1000 and report==meta["data_report"]["expert_corpus"]
assert hashlib.sha256(json.dumps(data,sort_keys=True,ensure_ascii=False).encode()).hexdigest()==meta["corpus_sha256"]
task=read(here/"decisions.json")
assert meta["selected_tasks"]==[task["task_id"]]
img=read(out/"build.json")["image_id"]
assert img==meta["algorithm_image"] and not meta["config"]["algorithm"]["options"]
probe=r"""
import json,sys,numpy as np
from algorithms.base import PlanningInput
from algorithms.methods import whisperer_v12 as v12
v1=v12.v1
row=json.load(sys.stdin)
method=v12.create_algorithm(dict(domain="webshop",options={}))
state=PlanningInput(row["id"],row["goal"],row["initial"],(),(),"webshop")
data=row["corpus"]
# Same goal representation, default encoder, family, lexical and demonstration-reward filters.
# No step ranking is necessary to count eligible rows. This is a separate offline diagnostic.
m=v12.v11.ShopMemory(data,"webshop",None)
m.encoder=v1.BGE(method.model_path,method.batch,method.threads)
m.episodes=v1.HybridIndex([v1.compact(r["goal"],360) for r in data],m.encoder)
m.start(state)
eligible=m.allowed & (m.confidence >= method.threshold) & (m.utility>0)
print(json.dumps({"references":len(m.ids),"eligible":int(eligible.sum()),"domain":state.domain,
 "task":state.task_id,"mode":method.mode,"options":{},"fixed_threshold":method.threshold,
 "goal_index_only":True,"qwen_calls":0,"source":"Frozen Memory.start and ShopMemory eligibility. No step rerank or threshold sweep."}))
"""
data_in=json.dumps({"id":task["task_id"],"goal":task["goal"],"initial":task["turns"][0]["pre_action_observation"],"corpus":data})
cmd=["docker","run","--rm","--pull=never","--network","none","--read-only","--cap-drop=ALL","--security-opt=no-new-privileges",
     "--tmpfs","/tmp:rw,noexec,nosuid,size=1g,mode=1777","--cpus=4","--memory=8g","--memory-swap=8g","-i",img,"python","-c",probe]
r=subprocess.run(cmd,input=data_in,text=True,stdout=subprocess.PIPE,check=True,timeout=240)
proof=json.loads(r.stdout)
proof.update(image=img,corpus_sha256=meta["corpus_sha256"],trace_sha256=task["source_sha256"])
(here/"eligibility.json").write_text(json.dumps(proof,indent=2)+"\n")
print(json.dumps(proof))
