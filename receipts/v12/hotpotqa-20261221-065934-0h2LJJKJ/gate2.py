"""Local-only, single public development task. Run once per approved domain."""
from build_v12 import *
import contextlib, http.client, secrets, socket, sys, threading, time, yaml
from tools import fedora_verify, local_server as server, local_smoke as local, local_fetch
from call_guard import Guard, CAP, history, verify_meta, get_events
from run import validate_config

base=out/"gate2"
gate=read(out/"gate1b/receipt.json")
images=gate["images"]

def precheck(domain):
    assert __debug__ and domain in ("webshop","hotpotqa")
    assert gate["complete"] and gate["official_passed"] and gate["method"]==method
    assert set(gate["domains"])=={"alfworld","webshop","hotpotqa"} and not gate["fallback"]
    assert all(e["protocol"]["passed"] and e["check"] for e in gate["domains"].values())
    assert all(gate["checks"][c]["returncode"]==0 for c in ("verify","check"))
    assert fingerprint()==read(out/"before.json")
    assert images["algorithm"]==image(name)["Id"]==read(out/"build.json")["image_id"]
    assert images["official"]==image(official)["Id"]
    # The user explicitly requested an independent HotpotQA run after the WebShop result.
    prior=out.parent/"resume-20261221-063328-E94PVI4c"
    assert domain=="hotpotqa" and CAP==20
    ws=read(prior/"gate2/webshop/result.json")
    assert ws["calls"]==11 and ws["images"]==images and ws["method"]==method and ws["official_summary"]["complete"]
    assert digest(out/"gate1b/receipt.json")==ws["prior_gate_sha256"]==digest(prior/"gate1b/receipt.json")
    assert read(prior/"summary.json")["gate2"]["hotpotqa"]["calls"]==0
    assert not (prior/"gate2/hotpotqa").exists()
    local.check_images(images)
    assert local_fetch.MODEL.is_file() and server.PREFIX.is_dir()
    assert server.HOST=="127.0.0.1" and server.PORT==18081
    assert server.CTX==16384 and server.KWARGS=={"enable_thinking":False}
    assert read(local_fetch.OUT/"download.json")["verified"]
    local_fetch.validate(local_fetch.MODEL)

@contextlib.contextmanager
def qwen(dest):
    exe,install=server.install()
    device=server.detect(exe,dest)
    cmd=server.arguments(exe,device)
    with socket.socket() as sock:
        sock.bind((server.HOST,server.PORT))
    log=dest/"llama.log"
    rec=dict(install=install,model=local_fetch.source(),argv=cmd,device=device,started=now(),ready=False,probe_completions=0)
    write(dest/"server.json",rec)
    with log.open("x") as f:
        proc=sp.Popen(cmd,env=server.server_env(exe),stdout=f,stderr=sp.STDOUT)
        try:
            end=time.monotonic()+300
            while proc.poll() is None and time.monotonic()<end:
                try:
                    if server.local_json("/health",timeout=3).get("status")=="ok": break
                except (OSError,ValueError,http.client.HTTPException):
                    pass
                time.sleep(1)
            else:
                raise RuntimeError("Local server startup failed")
            props=server.local_json("/props")
            assert server.ALIAS in [r["id"] for r in server.local_json("/v1/models")["data"]]
            assert "tool" in props["chat_template"]
            assert props["default_generation_settings"].get("n_ctx",server.CTX)==server.CTX
            rec.update(ready=True,ctx=server.CTX,alias=server.ALIAS,model_verified=True)
            write(dest/"server.json",rec)
            print(now(),"Qwen ready on loopback, no generation preflight",flush=True)
            yield proc
        finally:
            if proc.poll() is None:
                rec["memory_mib"]=server.memory(proc.pid)
                proc.terminate()
                try: proc.wait(20)
                except sp.TimeoutExpired:
                    proc.kill()
                    proc.wait()
            rec.update(stopped=True,end=now(),log_summary=server.log_summary(log.read_text(errors="replace")))
            write(dest/"server.json",rec)

def run(domain):
    precheck(domain)
    dest=base/domain
    dest.mkdir(parents=True,exist_ok=False)
    raw=dest/"official"
    raw.mkdir()
    raw.chmod(0o777)
    sp.run(["chcon","--type=container_file_t",str(raw)],check=True)
    summary=dict(label=local.LABEL,domain=domain,started=now(),method=method,images=images,cap=CAP,passed=False,
                 calls=0,paid_calls=0,submissions=0,rankable=False,prior_gate_sha256=digest(out/"gate1b/receipt.json"))
    write(dest/"result.json",summary)
    guard=None
    try:
        with tempfile.TemporaryDirectory(dir=out,prefix="stage-"+domain+"-") as tmp:
            stage=Path(tmp)
            fedora_verify.stage(stage)
            with qwen(dest) as proc,local.algorithm(images["algorithm"],dest) as endpoint:
                local.evaluator_preflight(images,endpoint,dest)
                key=secrets.token_hex(24)
                cfg=local.config()
                with Guard(domain,dest,images,cfg,key,proc) as guard:
                    cfg["limits"]["max_model_calls"]=CAP
                    cfg["model"]["base_url"]="http://127.0.0.1:"+str(guard.server_port)+"/v1"
                    assert cfg["algorithm"]["options"]=={} and cfg["model"]["api_key_env"]==local.LOCAL_VAR
                    validate_config(cfg)
                    configfile=stage/"config.yaml"
                    configfile.write_text(yaml.safe_dump(cfg,sort_keys=False))
                    configfile.chmod(0o444)
                    shutil.copyfile(configfile,dest/"config.local.yaml")
                    cmd=local.official_args(images,domain,stage,raw,endpoint)
                    cmd[cmd.index("--method")+1]=method
                    assert cmd[-7:]==["run.py","--dataset",domain,"--method",method,"--smoke","1"]
                    write(dest/"command.json",{"argv":["docker",*cmd],"config_sha256":digest(configfile),"local_only":True,
                          "method_sha256":digest(ROOT/method),"guard_sha256":digest(out/"call_guard.py"),"runner_sha256":digest(out/"gate2.py")})
                    env={k:os.environ[k] for k in ("HOME","PATH","LANG","XDG_RUNTIME_DIR") if k in os.environ}
                    env[local.LOCAL_VAR]=key
                    thread=threading.Thread(target=guard.serve_forever,daemon=True)
                    thread.start()
                    print(now(),domain,"--smoke 1 preparing 1000 references, max 20 local calls",flush=True)
                    try:
                        with (dest/"official.log").open("x") as log:
                            rc=local.docker(cmd,env=env,capture=False,stdout=log,stderr=sp.STDOUT,check=False).returncode
                    finally:
                        guard.shutdown()
                        thread.join()
                    summary.update(official_exit=rc,server_alive=proc.poll() is None)
        session,=raw.glob("*/config.json")
        folder=session.parent
        first=verify_meta(folder,domain,images,cfg)
        trace=local.events(folder/"traces.jsonl")
        episodes=local.events(folder/"episodes.jsonl")
        attempts=local.events(folder/"attempts.jsonl")
        actions,period=history(domain,trace)
        rows=local.events(dest/"calls.jsonl")
        hints=get_events(trace,"planning")
        responses=get_events(trace,"api_response")
        http_status=[e["http_status"] for e in get_events(rows,"response")]
        fallback="FALLING BACK TO BM25" in (dest/"algorithm.log").read_text()
        ep=episodes[0] if episodes else {}
        final=read(folder/"summary.json") if (folder/"summary.json").is_file() else {}
        controls=all(not e["request"].get("stream") and e["request"].get("tools") and e["request"]["model"]==server.ALIAS and
                     e["request"].get("extra_body")==cfg["model"]["extra_body"] for e in get_events(trace,"api_request"))
        visible=any(local.thinking_visible(e.get("response")) for e in get_events(trace,"model"))
        counts_ok=guard.n==len(get_events(rows,"request"))==len(http_status)==len(hints)==len(responses)==len(get_events(trace,"api_request"))==ep.get("llm_requests")
        summary.update(task_id=first,success=ep.get("success",False),status=ep.get("status"),score=final.get("score"),
                       official_termination=ep.get("termination_reason"),error=ep.get("error"),loop_period=period,calls=guard.n,
                       termination=("loop" if period else guard.halt or ep.get("termination_reason")),http_status=http_status,
                       actions=[x["action"] for x in actions],valid_actions=sum(x["valid"] for x in actions),fallback=fallback,
                       invalid_actions=sum(not x["valid"] for x in actions),input_tokens=ep.get("input_tokens"),
                       output_tokens=ep.get("output_tokens"),reasoning_tokens=ep.get("reasoning_tokens"),thinking_visible=visible,
                       guidance_nonempty=sum(bool(e["guidance"]) for e in hints),guidance_rendered=local.guidance_matches(trace),
                       official_requests=len(get_events(trace,"api_request")),official_responses=len(responses),attempts=len(attempts),controls_ok=bool(controls),
                       preparation_seconds=read(folder/"preparation.json")["seconds"],episode_seconds=ep.get("elapsed_seconds"),
                       traces_sha256=digest(folder/"traces.jsonl"),official_summary=final)
        summary["passed"]=bool(rc==0 and final.get("complete") and final.get("rankable") is False and len(attempts)==len(episodes)==1
                and ep.get("task_id")==first and ep.get("status")=="success" and ep.get("success") and ep.get("termination_reason")=="environment_finished"
                and not period and not guard.halt and 0<guard.n<=CAP and counts_ok and controls and not fallback and summary["server_alive"]
                and summary["valid_actions"] and not visible and not ep.get("reasoning_tokens") and not ep.get("model_failures")
                and all(x==200 for x in http_status) and not any(e.get("failure") for e in responses))
    except BaseException as exc:
        summary.update(failure=type(exc).__name__+" "+str(exc),passed=False)
        raise
    finally:
        if guard:
            summary.update(calls=guard.n,guard_stop=guard.halt,blocked_before_qwen=guard.blocked)
        summary.update(finished=now())
        write(dest/"result.json",summary)
        print(json.dumps(summary,indent=2),flush=True)
    return summary["passed"]

if __name__=="__main__":
    sys.exit(0 if run(sys.argv[1]) else 1)
