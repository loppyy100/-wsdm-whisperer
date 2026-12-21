"""Validate the wording of the proposed examples against recorded menus and token budgets.
These are manually written design examples, not a deployed or executable policy.
"""
import json,re
from pathlib import Path
from algorithms.methods.whisperer_v12 import token_bound
from tools.replay_v12 import token_counts,TOKENIZER,MODEL
here=Path(__file__).resolve().parent
states=json.loads((here/"decisions.json").read_text())["turns"]
examples=[
    (3,72,"Under $60. Check dry skin and cruelty-free before buying."),
    (4,72,"Only click[< prev] or click[back to search]. Return to check features."),
    (5,72,"That control is absent. Try click[< prev]."),
    (8,72,"Under $60. Cruelty-free stated. Verify dry skin before buying."),
    (9,72,"Dry skin unverified. Use click[< prev] before more checks."),
    (10,72,"Use click[< prev] to return. Dry skin still unverified."),
    (11,72,"$30 under $60. Cruelty-free stated. Dry skin unclear. Try click[features]."),
    (4,48,"Only click[< prev] or click[back to search]."),
    (9,30,"Try click[< prev]."),
    (11,48,"Hold off. Check dry skin with click[features]."),
    (11,30,"Hold off. Verify dry skin.")]
counts=token_counts([text for _,_,text in examples],TOKENIZER,MODEL)
checks=[]
for i,limit,text in examples:
    row=states[i-1]
    cmds=re.findall(r'click\[[^\]]+\]',text)
    assert len(cmds)==text.count("click[")
    assert all(a in row["current_menu"] and a!="click[buy now]" for a in cmds)
    assert counts[text]<=token_bound(text)<=limit<=row["hint_budget"]
    checks.append({"call":i,"example":text,"menu_checked_commands":cmds,"qwen_tokens":counts[text],
                   "bound":token_bound(text),"limit":limit,"shorter_budget_example":limit<row["hint_budget"]})
print("Verified",len(checks),"design examples. No inference.")
for c in checks: print(c["call"],c["qwen_tokens"],c["bound"],c["limit"],c["example"])
(here/"examples.json").write_text(json.dumps({"scope":"Proposed wording on fixed WebShop states. Manual examples, no agent execution.",
    "tokenizer":TOKENIZER.name,"gguf":MODEL.name,"qwen_generation_calls":0,"examples":checks},indent=2)+"\n")
