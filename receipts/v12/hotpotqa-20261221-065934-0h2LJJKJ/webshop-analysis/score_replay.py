"""Replay exactly the recorded development actions in the pinned offline evaluator.
Only terminal score components and consistency checks leave the evaluator.
"""
import json, hashlib, sys
from pathlib import Path
from environments.webshop import Adapter
request=json.load(sys.stdin)
root=Path("/app/data/webshop")
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
for name,expected in request["pins"].items():
    assert sha(Path("/app/third_party/webshop")/name)==expected
assert sha(Path("/app/environments/webshop.py"))==request["adapter_sha256"]
assert sha(Path("/app/environments/__init__.py"))==request["base_adapter_sha256"]
task=request["task"]
assert task.startswith("webshop/dev/")
env=Adapter(root,task,max_actions=50)
try:
    initial=env.reset()
    assert initial==request["initial"]
    checks=[]
    for i,step in enumerate(request["steps"],1):
        assert not env.done
        got=env.step(step["action"])
        assert got==step["return"],(i,"different replay fields",[k for k in set(got)|set(step["return"]) if got.get(k)!=step["return"].get(k)])
        checks.append({"call":i,"identical":True,"valid":not got.get("error")})
    assert env.done and env.submitted and env.score==request["score"]
    # Only read aggregate terminal reward information after the full recorded path matches.
    info=env.env.server.user_sessions[env.env.session]["verbose_info"]
    weights={k:info[k] for k in ("r_type","r_att","r_option","r_price","w_att","w_option","w_price") if k in info}
    agg=weights["r_type"]*sum(float(weights.get("r_"+x,0))*weights.get("w_"+x,0) for x in ("att","price","option"))
    assert abs(agg-env.score)<1e-12
    print("SCORE_AUDIT "+json.dumps({"checked_reset":True,"steps":checks,"task_id":task,"score":env.score,
          "success":env.success,"components":weights,"reconstructed_score":agg,
          "terminal_score_only":True,"model_calls":0,"network":"none","submitted_externally":False}))
finally:
    env.close()
