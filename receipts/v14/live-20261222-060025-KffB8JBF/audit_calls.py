"""Check each actual Qwen call against the recorded worker turn. Offline analysis only."""
from gate2 import *
from tools.replay_v12 import TOKENIZER, MODEL, token_counts
from algorithms.base import PlanningInput
from algorithms.methods import whisperer_v12 as v12, whisperer_v14 as v14
import hashlib

def audit(domain):
    dest=base/domain
    result=read(dest/"result.json")
    session,=(dest/"official").glob("*/config.json")
    folder=session.parent
    cfg=yaml.safe_load((dest/"config.local.yaml").read_text())
    task=verify_meta(folder,domain,images,cfg)
    meta=read(session)
    command=read(dest/"command.json")
    assert command["guard_sha256"]==digest(out/"call_guard.py") and command["runner_sha256"]==digest(out/"gate2.py")
    assert digest(dest/"config.local.yaml")==command["config_sha256"]
    assert result["traces_sha256"]==digest(folder/"traces.jsonl") and result["prior_gate_sha256"]==digest(out/"gate1b/receipt.json")
    assert meta["data_report"]["expert_corpus"]["corpus_sha256"]==digest(ROOT/"data"/domain/"trajectories.jsonl")
    trace=local.events(folder/"traces.jsonl")
    assert all(e["task_id"]==task for e in trace)
    logged=local.events(dest/"calls.jsonl")
    sent=get_events(logged,"request")
    replies=get_events(logged,"response")
    blocked=get_events(logged,"blocked_before_qwen")
    n=len(sent)
    assert n==result["calls"] and n<=CAP
    assert len(blocked)==result["blocked_before_qwen"]
    if blocked: assert logged[-1]==blocked[-1] and all(e["forwarded"]==n for e in blocked)
    plans=get_events(trace,"planning")
    hints=[e["guidance"] for e in sent]
    token_map=token_counts(hints,TOKENIZER,MODEL) if hints else {}
    known={json.loads(line)["task_id"] for line in (ROOT/"data"/domain/"trajectories.jsonl").read_text().splitlines() if line}
    context=get_events(trace,"reset")[0]
    goal=context["goal"]
    turn_range=[idx for idx,e in enumerate(trace) if e["event"]=="planning"]+[len(trace)]
    records=[]
    for i,s in enumerate(sent):
        left,right=turn_range[i:i+2]
        turn=trace[left:right]
        before,_=history(domain,trace[:left])
        after,period=history(domain,trace[:right])
        assert s["call"]==i+1 and not history(domain,trace[:left])[1]
        plan=plans[i]
        hint=plan["guidance"]
        state=PlanningInput(task,goal,context["observation"],tuple(context["available_actions"]),tuple(before),domain)
        budget=v12.budget(state)
        assert s["guidance"]==hint and s["retrieved_ids"]==plan["retrieved_ids"] and set(s["retrieved_ids"])<=known
        req,=get_events(turn,"api_request")
        safe=req["request"]
        msgs=safe["messages"]
        assert hashlib.sha256(json.dumps(safe,sort_keys=True,ensure_ascii=False).encode()).hexdigest()==req["request_sha256"]
        assert safe["model"]==server.ALIAS and not safe.get("stream") and safe["extra_body"]==cfg["model"]["extra_body"]
        rendered=msgs[0]["content"].strip()
        expected=meta["system_prompt"].strip()+("\n\n"+hint if hint else "")
        assert len(msgs)==s["messages"]
        response=get_events(turn,"api_response")
        r=next((r for r in replies if r["call"]==i+1),{})
        wire={}
        if r:
            member=dest/f"response-{i+1:02d}.json"
            assert r["sha256"]==digest(member)
            wire=read(member)
        usage=wire.get("usage") or {}
        if r.get("http_status")==200:
            assert response and response[0]["request_id"]==wire["id"]
            assert usage["prompt_tokens"]==response[0]["usage"]["input_tokens"]
            assert usage["completion_tokens"]==response[0]["usage"]["output_tokens"]
        action=after[-1] if len(after)>len(before) else {}
        records.append(dict(call=i+1,started=s["at"],finished=r.get("at"),seconds=r.get("seconds"),http=r.get("http_status"),
              messages=len(msgs),prompt_tokens=usage.get("prompt_tokens"),output_tokens=usage.get("completion_tokens"),
              guidance=hint,guidance_tokens=token_map[hint],token_bound=v14.token_bound(hint),guidance_budget=budget,
              hint_within_budget=token_map[hint]<=v14.token_bound(hint)<=budget,system_matches=rendered==expected,
              retrieved_ids=s["retrieved_ids"],action=action.get("action"),valid=action.get("valid"),
              score=action.get("score"),success=action.get("success"),cycle_period=period,
              request_trace_sha256=req["request_sha256"],trace_lines=[left+1,right]))
        if action: context=action
    totals={"domain":domain,"task_id":task,"rankable":False,"calls":n,"cap":CAP,
            "actions":sum(r["action"] is not None for r in records),"valid":sum(bool(r["valid"]) for r in records),
            "input_tokens":sum(r["prompt_tokens"] or 0 for r in records),"output_tokens":sum(r["output_tokens"] or 0 for r in records),
            "max_input_tokens":max((r["prompt_tokens"] or 0 for r in records),default=0),
            "nonempty_guidance":sum(bool(h) for h in hints),"guidance_tokens":sum(r["guidance_tokens"] for r in records),
            "http_400":sum(r["http"]==400 for r in records),"cycle_period":result["loop_period"],
            "trace_requests":len(get_events(trace,"api_request")),"blocked_before_qwen":len(blocked),
            "all_guidance_within_budget":all(r["hint_within_budget"] for r in records),
            "all_system_messages_match":all(r["system_matches"] for r in records),
            "all_calls_reconciled":len(sent)==len(replies)==len(records) and len(sent)+len(blocked)==len(get_events(trace,"api_request")),
            "first_attempt_only":len(get_events(trace,"episode_start"))==1,
            "source":str((folder/"traces.jsonl").relative_to(dest))}
    write(dest/"audit.json",{**totals,"turns":records,"guard_blocks":blocked})
    def val(x):
        return "—" if x is None else str(x).replace("|","&#124;").replace("\n"," ")
    lines=["# "+({"webshop":"WebShop","hotpotqa":"HotpotQA"}[domain])+" local Qwen calls","",
           f"Task `{task}` used {n} of {CAP} allowed calls. Results are unranked.","",
           "| Call | HTTP | Input | Output | Hint tokens | Seconds | Action | Valid | Period |",
           "|---:|---:|---:|---:|---:|---:|---|:---:|---:|"]
    for row in records:
        lines.append("| "+" | ".join(val(row[k]) for k in ("call","http","prompt_tokens","output_tokens","guidance_tokens",
                   "seconds","action","valid","cycle_period"))+" |")
    lines.extend(["","Period is the cycle length detected after the action. Zero means no cycle. Hint tokens use the installed offline Qwen tokenizer.","",
          "[Per-turn audit](audit.json) · [Request log](calls.jsonl) · [Official trace]("+totals["source"]+") · [Result](result.json)"])
    if blocked: lines+=["",f"The local guard blocked {len(blocked)} request(s) before Qwen. The first reason was `{blocked[0]['reason']}`."]
    (dest/"calls.md").write_text("\n".join(lines)+"\n")
    print(json.dumps(totals,indent=2))
    return totals
if __name__=="__main__":
    audit(sys.argv[1])
