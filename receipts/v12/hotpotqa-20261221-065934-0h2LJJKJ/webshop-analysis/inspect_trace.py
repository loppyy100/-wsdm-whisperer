"""Compare menus and planner candidates with the model messages on the recorded path."""
from pathlib import Path
import json,hashlib
from algorithms.methods import whisperer_v12 as v12
from algorithms.base import PlanningInput

here=Path(__file__).resolve().parent
def read(p):return json.loads(p.read_text())
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
old=here.parent.parent/read(here.parent/"continuation.json")["prior_run"]
ws=old/"gate2/webshop"
source=ws/read(ws/"audit.json")["source"]
result=read(ws/"result.json")
assert sha(source)==result["traces_sha256"]
events=[json.loads(line) for line in source.read_text().splitlines()]
def outputs(kind): return [(n,r) for n,r in enumerate(events,1) if r["event"]==kind]
(line,reset),=outputs("reset")
goal=reset["goal"]
history=[]
tracker=v12.shop.ShopHistory()
rows=[]
prior=reset
prior_stage=None
prior_obs=None
prior_menu=[]
for i,((pno,p),(qno,q),(ano,a)) in enumerate(zip(outputs("planning"),outputs("api_request"),outputs("action"),strict=True),1):
    assert line<pno<qno<ano and a["action"]==result["actions"][i-1]
    msg=q["request"]["messages"][-1]
    last=json.loads(msg["content"])
    assert all(last[k]==prior[k] for k in ("observation","available_actions","search_available"))
    menu=prior["available_actions"]
    action=a["action"]
    click=action.startswith("click[")
    allowed=action in menu if click else prior["search_available"] and action.startswith("search[")
    valid=not a.get("error")
    assert allowed==valid
    if not valid: assert prior["environment_steps"]==a["environment_steps"] and prior["observation"]==a["observation"] and menu==a["available_actions"]
    state=PlanningInput(reset["task_id"],goal,prior["observation"],tuple(menu),tuple(history),"webshop")
    flags=tracker.update(history)
    plan=v12.shop.shop_plan(state,tracker)
    stage=(plan.stage,plan.focus)
    previous=tracker.rows[-1].op if tracker.rows else "start"
    period,_=v12.cycle(tracker.rows,history)
    assert not period
    first=i==1
    changed=stage!=prior_stage
    page=not first and previous!="option" and state.observation!=prior_obs and (plan.results_page or previous in {"page","search","inspect"})
    failed=bool(tracker.rows and tracker.rows[-1].failed)
    trigger=("invalid" if failed else "start" if first else "subgoal" if changed else "page" if page else "option" if "option" in flags else "steady")
    bound=v12.budget(state)
    candidates=list(v12.choices(state,tracker,plan,failed,0))
    fits=any(v12.token_bound(("Failed. " if failed else "")+x)<=bound for x in candidates)
    current_hint=p["guidance"]
    if current_hint: assert current_hint in q["request"]["messages"][0]["content"]
    why=("emitted" if current_hint else "steady" if trigger=="steady" else "no usable demonstration path" if fits and not failed else "no fitting text")
    title,groups,price=v12.shop.product_fields(state.observation) if "click[buy now]" in menu else ("",{},"")
    rows.append({"call":i,"lines":{"pre_action_state":line,"planning":pno,"request":qno,"action_result":ano},
                 "current_menu":menu,"search_available":prior["search_available"],"model_received_current_menu":True,
                 "pre_action_observation":state.observation,"action":action,"valid":valid,"error":a.get("error"),
                 "listed_one_page_earlier":action in prior_menu if click else None,"page_unchanged":prior["observation"]==a["observation"],
                 "hint":current_hint,"retrieved_ids":p["retrieved_ids"],"computed_stage":plan.stage,"computed_focus":plan.focus,
                 "computed_trigger":trigger,"fits_budget_without_example":fits,"hint_budget":bound,"inferred_hint_outcome":why,
                 "displayed_title":title,"price_field":price,"price_ok":v12.shop.Request(goal).price_ok(price) if price else None})
    history.append({**a,"before":prior["observation"],"valid":valid})
    prior_menu,prior_stage,prior_obs=menu,stage,prior["observation"]
    line,prior=ano,a
assert len(rows)==11 and sum(not r["valid"] for r in rows)==2
request=v12.shop.Request(goal)
record={"source_sha256":sha(source),"goal":goal,"task_id":reset["task_id"],
        "parser":{"wanted":request.wanted,"prohibited":sorted(request.prohibited),"uncertain":request.uncertain,
                  "limits":[[op,str(n)] for op,n in request.limits]},
        "note":"Menu and guidance are observations. Trigger and path outcome are inferred from the frozen planner, transition logic and budget; no retrieval scores were logged.",
        "turns":rows}
(here/"decisions.json").write_text(json.dumps(record,indent=2,ensure_ascii=False)+"\n")
print(goal,record["parser"])
for row in rows:
    print(row["call"],row["computed_stage"],row["computed_trigger"],row["hint_budget"],row["inferred_hint_outcome"],row["action"],row["valid"],row["price_field"])
    if row["call"] in (3,4,8,9,11):print(row["current_menu"],row["pre_action_observation"])
