"""Single-thread localhost transport. Never forward denied requests or credentials."""
import hashlib, http.client, http.server, json, time
from tools import local_server as srv, local_smoke as smoke
from algorithms.methods import whisperer_v12 as v12
from build_v12 import method, now, read, write, ROOT
CAP=20

def get_events(trace,name):
    return [e for e in trace if e["event"]==name]

def history(domain,trace):
    earlier=None
    attempts=[]
    for ev in trace:
        if ev["event"]=="reset":
            earlier=ev["observation"]
        elif ev["event"]=="action":
            attempts.append({**ev,"valid":not ev.get("error"),"before":earlier})
            earlier=ev["observation"]
    tracker=v12.shop.ShopHistory() if domain=="webshop" else v12.v1.History()
    tracker.update(attempts)
    return attempts,v12.cycle(tracker.rows,attempts)[0]

def verify_meta(session,domain,images,cfg):
    data=read(session/"config.json")
    c=data["config"]
    first=json.loads((ROOT/"data"/domain/"tasks.jsonl").read_text().splitlines()[0])["task_id"]
    assert data["selected_tasks"]==[first] and c["data"]["smoke"] is True
    assert c["data"]["dataset"]==domain and c["data"]["seed"]==42 and data["data_report"]["expert_corpus"]["accepted"]==1000
    assert c["algorithm"]["method"]==method and c["algorithm"]["options"]=={}
    assert data["algorithm_image"]==images["algorithm"] and c["model"]==cfg["model"]
    assert c["limits"]==cfg["limits"] and c["limits"]["max_model_calls"]==CAP
    return first

class Guard(http.server.HTTPServer):
    def __init__(self,domain,dest,images,cfg,key,proc):
        super().__init__(("127.0.0.1",0),Handler)
        self.domain,self.dest,self.images,self.cfg,self.key,self.proc=domain,dest,images,cfg,key,proc
        self.n=0
        self.halt=None
        self.blocked=0
        self.timeout=2

    def record(self,kind,**kwargs):
        row={"at":now(),"domain":self.domain,"event":kind,**kwargs}
        with (self.dest/"calls.jsonl").open("a") as f:
            f.write(json.dumps(row,ensure_ascii=False)+"\n")
        print(json.dumps(row,ensure_ascii=False),flush=True)

    def handle_body(self,body):
        if self.halt or self.n>=CAP:
            raise ValueError(self.halt or "20-call cap")
        path,=(self.dest/"official").glob("*/traces.jsonl")
        first=verify_meta(path.parent,self.domain,self.images,self.cfg)
        trace=smoke.events(path)
        if len(get_events(trace,"episode_start"))!=1 or any(e["task_id"]!=first for e in trace):
            raise ValueError("retry or unexpected task")
        attempts,period=history(self.domain,trace)
        if period:
            raise ValueError("loop period "+str(period))
        planning=get_events(trace,"planning")
        if not planning or planning[-1]["guidance"].startswith("Loop. "):
            raise ValueError("loop or missing planning event")
        if get_events(trace,"model_error") or any(r.get("failure") for r in get_events(trace,"api_response")):
            raise ValueError("prior model error")
        if self.proc.poll() is not None:
            raise RuntimeError("local Qwen process stopped")
        data=json.loads(body)
        if data.get("model")!=srv.ALIAS or data.get("stream") or data.get("chat_template_kwargs")!=srv.KWARGS or not data.get("tools"):
            raise ValueError("local model, tools or request settings mismatch")
        self.n+=1
        call=self.n
        self.record("request",call=call,sha256=hashlib.sha256(body).hexdigest(),messages=len(data["messages"]),
                    guidance=planning[-1]["guidance"],retrieved_ids=planning[-1]["retrieved_ids"],
                    previous_action=attempts[-1]["action"] if attempts else None)
        started=time.monotonic()
        conn=http.client.HTTPConnection("127.0.0.1",srv.PORT,timeout=895)
        try:
            conn.request("POST","/v1/chat/completions",body=body,headers={"Content-Type":"application/json"})
            r=conn.getresponse()
            raw=r.read()
        finally:
            conn.close()
        status=r.status
        elapsed=round(time.monotonic()-started,3)
        (self.dest/f"response-{call:02d}.json").write_bytes(raw)
        if status!=200:
            self.halt="Qwen HTTP "+str(status)
        self.record("response",call=call,http_status=status,seconds=elapsed,usage=json.loads(raw).get("usage") if status==200 else None,
                    sha256=hashlib.sha256(raw).hexdigest(),halt=self.halt)
        return status,raw

class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self,*a): pass
    def do_POST(self):
        s=self.server
        if self.path!="/v1/chat/completions" or self.headers.get("Authorization")!="Bearer "+s.key:
            self.send_error(403)
            return
        try:
            body=self.rfile.read(int(self.headers["Content-Length"]))
            code,raw=s.handle_body(body)
        except Exception as e:
            s.halt=s.halt or (type(e).__name__+" "+str(e))
            s.blocked+=1
            s.record("blocked_before_qwen",forwarded=s.n,reason=s.halt)
            code,raw=422,json.dumps({"error":{"message":"Local guard stopped this episode","type":"guard_stop","code":"guard_stop"}}).encode()
        self.send_response(code)
        self.send_header("Content-Type","application/json")
        self.send_header("Content-Length",str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)
