from build_v12 import *
from tools.dev import DOMAINS
from uuid import uuid4
dest=out/"gate1b"
rec=read(dest/"receipt.json")
assert rec["official_passed"] and rec["method"]==method and rec["images"]["algorithm"]==image(name)["Id"]
assert fingerprint()==read(out/"before.json")
probe="""from environments import get_environment
from environments.algorithm_client import RemoteAlgorithm
from algorithms.base import PlanningInput
from dataclasses import replace
import json,sys,os
from pathlib import Path
method,d=sys.argv[1:]
assert not Path('/run/secrets/model_key').read_bytes()
all_rows,_=get_environment(d).load_expert_corpus(Path('/app/data')/d)
corpus=all_rows[:4]
row=all_rows[4]
state=PlanningInput(row['task_id'],row['goal'],row['initial_observation'],(),(),d)
client=RemoteAlgorithm(os.environ['ALGORITHM_URL'],method,domain=d,seed=42,options={})
client.prepare(corpus)
client.reset(state,corpus)
start=client.get_guidance(state)
assert isinstance(start.text,str) and start==client.get_guidance(state)
assert set(start.retrieved_ids)<={r['task_id'] for r in corpus}
attempt={'before':state.observation,'observation':state.observation,'action':'invalid-test-action','valid':False,'error':'protocol fixture'}
failed=replace(state,history=(attempt,))
recovery=client.get_guidance(failed)
assert recovery.text.startswith('Failed. ') and not recovery.retrieved_ids and recovery==client.get_guidance(failed)
client.cancel()
print(json.dumps({'domain':d,'method':method,'options':{},'references_prepared':len(corpus),
  'initial_guidance':start.text,'synthetic_invalid_action_guidance':recovery.text,'stable_repeats':True,'passed':True}))
"""
compose=["docker","compose","--project-name","probe-v12-"+uuid4().hex[:10],"--file",str(ROOT/"docker/compose.yaml")]
with tempfile.TemporaryDirectory(dir=out) as tmp:
    s=Path(tmp)
    shutil.copytree(ROOT/"data",s/"data")
    for sub in ("resources","results"): (s/sub).mkdir()
    (s/"empty").touch()
    shutil.copyfile(ROOT/"config.yaml",s/"config.yaml")
    sp.run(["chcon","-R","--type=container_file_t",s],check=True)
    env={k:os.environ[k] for k in ("HOME","PATH","LANG","XDG_RUNTIME_DIR") if k in os.environ}
    env.update(ALGORITHM_IMAGE=rec["images"]["algorithm"],ALGORITHM_IMAGE_ID=rec["images"]["algorithm"],
               OFFICIAL_IMAGE=rec["images"]["official"],MODEL_KEY_FILE=str(s/"empty"),RUNTIME_CONFIG=str(s/"config.yaml"),
               PUBLIC_DATA=str(s/"data"),RUNTIME_RESOURCES=str(s/"resources"),RUN_OUTPUT=str(s/"results"))
    def run(*argv,**kw):
        return sp.run([*compose,*argv],env=env,cwd=ROOT,text=True,check=True,**kw)
    try:
        run("up","--no-build","--pull","never","-d","--wait","--wait-timeout","120","algorithm")
        for d in DOMAINS:
            result=run("run","--rm","--no-deps","--entrypoint","python","official","-c",probe,method,d,stdout=sp.PIPE)
            print(result.stdout,flush=True)
            detail=json.loads(result.stdout)
            assert detail["domain"]==d and detail["passed"]
            logs=run("logs","--no-color","algorithm",stdout=sp.PIPE,stderr=sp.STDOUT).stdout
            (dest/"method-worker.log").write_text(logs)
            assert "FALLING BACK TO BM25" not in logs
            rec["domains"][d]["protocol"]=detail
            write(dest/"receipt.json",rec)
    finally:
        run("down","--timeout","5","--remove-orphans")
assert fingerprint()==read(out/"before.json")
rec.update(complete=True,end=now(),fallback=False)
write(dest/"receipt.json",rec)
print("PASS Gate 1b",now())
