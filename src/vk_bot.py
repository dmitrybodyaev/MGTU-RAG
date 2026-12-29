"""Private, paired VK community pilot for the exact local MGTU V12 cascade."""
from __future__ import annotations
import argparse,collections,datetime as dt,hashlib,json,os,queue,re,secrets,threading,time
import urllib.error,urllib.parse,urllib.request
from pathlib import Path
import vk_secrets

GROUP_ID=int(os.environ.get("MGTU_VK_GROUP_ID", "0"))
VERSION="5.199"
METHODS={"groups.getLongPollServer","messages.send"}
MAX_TESTERS=5
MAX_TEXT=1600
MAX_QUEUE=5

class VKError(RuntimeError):
    def __init__(self,code):
        self.code=code
        super().__init__(f"VK API error {code}")

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*a,**k):
        raise RuntimeError("Unexpected HTTP redirect rejected")

class VKTransport:
    def __init__(self,token):
        self.token=token
        self.opener=urllib.request.build_opener(NoRedirect())
    def read_json(self,request,timeout):
        # TLS verification is the standard urllib default. Never print the URL/key.
        with self.opener.open(request,timeout=timeout) as f:
            raw=f.read(2*1024*1024+1)
        if len(raw)>2*1024*1024:raise RuntimeError("VK response exceeds limit")
        r=json.loads(raw)
        if not isinstance(r,dict):raise RuntimeError("Unexpected VK response")
        return r
    def call(self,method,**params):
        if method not in METHODS:raise ValueError("Method not permitted")
        body=urllib.parse.urlencode({**params,"v":VERSION,"access_token":self.token}).encode()
        req=urllib.request.Request("https://api.vk.com/method/"+method,data=body,
            headers={"Content-Type":"application/x-www-form-urlencoded"},method="POST")
        r=self.read_json(req,20)
        if "error" in r:raise VKError(r["error"].get("error_code","unknown"))
        if "response" not in r:raise RuntimeError("VK response missing")
        return r["response"]
    def server(self):
        r=self.call("groups.getLongPollServer",group_id=GROUP_ID)
        server=validate_poll_server(r["server"])
        return server,str(r["key"]),str(r["ts"])
    def poll(self,server,key,ts):
        server=validate_poll_server(server)
        url=server+"?"+urllib.parse.urlencode(dict(act="a_check",key=key,ts=ts,wait=25))
        return self.read_json(urllib.request.Request(url,method="GET"),35)
    def send(self,peer,text,event_key,role,session_secret):
        if not (isinstance(peer,int) and 0<peer<2_000_000_000):raise ValueError("Only individual test messages permitted")
        # No duplicate messages on transport retry.
        chunks=split_message(text)
        for j,chunk in enumerate(chunks):
            rid=random_id(session_secret,event_key,f"{role}:{j}")
            for retry in range(2):
                try:
                    self.call("messages.send",peer_id=peer,message=chunk,random_id=rid)
                    break
                except (OSError,ValueError,VKError,RuntimeError) as exc:
                    if retry or (isinstance(exc,VKError) and exc.code not in {6,10}):raise
                    time.sleep(1.0)

def validate_poll_server(server):
    u=urllib.parse.urlsplit(server)
    h=(u.hostname or "").lower()
    if (u.scheme!="https" or not (h in {"vk.com","vk.ru"} or h.endswith((".vk.com",".vk.ru"))) or
        u.username or u.password or u.port not in (None,443) or u.query or u.fragment):
        raise ValueError("Untrusted long poll endpoint")
    return server

def random_id(secret,event,role):
    h=hashlib.sha256((secret+"|"+event+"|"+role).encode()).digest()
    return int.from_bytes(h[:4],"big")%2147483646+1

def split_message(s,limit=3500):
    out=[]
    while len(s)>limit:
        pos=s.rfind("\n",0,limit)
        if pos<100:pos=limit
        out.append(s[:pos]);s=s[pos:].lstrip("\n")
    if s:out.append(s)
    return out or ["Ответ не подтвержден."]

def unpack(event):
    if event.get("type")!="message_new" or event.get("group_id",GROUP_ID)!=GROUP_ID:return None
    obj=event.get("object") or {};m=obj.get("message") or obj
    if not isinstance(m,dict) or m.get("out"):return None
    peer=m.get("peer_id");sender=m.get("from_id")
    # Only direct messages from individual testers; never a group chat or bot.
    if not isinstance(peer,int) or peer!=sender or not 0<peer<2_000_000_000:return None
    q=str(m.get("text") or "").strip()
    if not q:return None
    key=str(event.get("event_id") or f"{peer}:{m.get('id',m.get('conversation_message_id','unknown'))}")
    return peer,q,key

# The project is local and owner-only. VK receives an answer and public official
# source URLs, never original passages, proof text, index files, token, or logs.
PRIVATE_PATTERN=re.compile(
    r"(?i)vk1\.a\.[A-Za-z0-9._-]{20,}|\b(?:password|passwd|пароль|токен|bearer)\s*[:=]\s*\S+|"
    r"\b[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}\b|(?<!\d)(?:\+7|8)[\s(\-]*\d{3}[\s)\-]*\d{3}[\s\-]*\d{2}[\s\-]*\d{2}(?!\d)|"
    r"\b\d{3}-\d{3}-\d{3}\s\d{2}\b|\b(?:паспорт|снилс)\s*[:№]?\s*\d{4,}"
)
def public_url(s):
    try:
        u=urllib.parse.urlsplit(s)
        return bool(u.scheme in {"http","https"} and u.hostname in {"magtu.ru","www.magtu.ru"}
            and not u.username and not u.password and not u.query and not u.fragment)
    except ValueError:return False

def format_result(r):
    status=r.get("status")
    if status not in {"answer","clarify"}:
        return "Не могу подтвердить ответ по доступным проверенным источникам."
    answer=str(r.get("answer","")).strip()
    if not answer or PRIVATE_PATTERN.search(answer):return "Ответ содержит сведения, которые нельзя отправить в тестовый чат. Обратитесь в университет."
    # Guard against model-supplied links: the only outgoing links are verified citations.
    if re.search(r"https?://",answer,re.I):return "Ответ требует дополнительной проверки ссылок."
    if status=="clarify":return answer
    urls=list(dict.fromkeys(str(c.get("url") or c.get("source_url") or "") for c in r.get("citations",[])))
    if not urls or not all(public_url(x) for x in urls):
        return "Не могу подтвердить ответ по источникам, разрешенным для этого тестового чата."
    return answer+"\n\nИсточники:\n"+"\n".join(urls)

class Rag:
    def __init__(self):
        # Importing/initializing local project only after bot token has been removed from env.
        import tester_app as t
        import fallback_local
        self.t=t;self.v=t.setup()
        v=self.v
        self.cfg=v.code_check();v.check_data()
        self.z=v.init_candidate(self.cfg)
        t.REPORTS.mkdir(exist_ok=True);t.ensure_ollama(v)
        sy=(v.ROOT/"diag40/source_group/system_prompt.txt").read_bytes()
        v.need(v.sha(sy)==v.SYSTEM_SHA,"System prompt hash mismatch")
        t.proof_experiment.enable(v)
        self.model=v.OllamaPinned(self.cfg["ollama_qwen_tag"],self.cfg["ollama_giga_tag"],sy.decode("utf-8"))
        self.fallback=fallback_local.LazyExpandedFallback(self.z,self.model,self.cfg)
    def answer(self,q):
        if PRIVATE_PATTERN.search(q) or self.z.v.cg.risks(q):
            return "Пожалуйста, задайте общий вопрос без паролей, контактов и личных данных.",{"status":"blocked_query","route":"privacy"}
        _,r=self.t.answer_once(self.v,self.z,self.model,q,self.fallback)
        # No user text, IDs, answers, raw evidence, citations, or tokens in the VK log.
        row={k:r.get(k) for k in ("status","route","execution","search_and_embedding_seconds","completion_wall_seconds","fallback_attempted","fallback_outcome")}
        row["model"]=self.model.qwen
        return format_result(r),row

class Bot:
    def __init__(self,transport,rag):
        self.vk=transport;self.rag=rag;self.sid=secrets.token_hex(16)
        self.allowed=set();self.pending=set();self.lock=threading.Lock()
        self.seen=collections.OrderedDict();self.q=queue.Queue(MAX_QUEUE)
        self.log=Path(__file__).resolve().parent/"reports"/("VK_"+dt.datetime.now().strftime("%Y%m%d_%H%M%S")+".jsonl")
    def send(self,peer,text,key,role):
        try:self.vk.send(peer,text,key,role,self.sid)
        except Exception as e:print("VK send failure:",type(e).__name__,getattr(e,"code",""),flush=True)
    def on_event(self,event):
        x=unpack(event)
        if x is None:return
        peer,q,key=x
        if key in self.seen:return
        self.seen[key]=True
        while len(self.seen)>4096:self.seen.popitem(last=False)
        if peer not in self.allowed:
            # Do not reply to unsolicited community messages except explicit pairing.
            if q=="/start" or q.startswith("/start "):
                if len(self.allowed)<MAX_TESTERS:
                    self.allowed.add(peer)
                    self.send(peer,"Доступ к тестовому помощнику открыт. Задайте общий вопрос об МГТУ.",key,"paired")
                else:self.send(peer,"Лимит тестеров исчерпан.",key,"pair")
            return
        if q.startswith("/start"):
            self.send(peer,"Доступ уже открыт. Задайте вопрос об МГТУ.",key,"paired-again");return
        if q=="/help":
            self.send(peer,"Задайте общий вопрос об МГТУ. Не вводите личные данные. Один запрос за раз.",key,"help");return
        if len(q)>160000 or len([x for x in q.split(chr(63)) if x.strip()])>100 or any(len(x.strip())>MAX_TEXT-1 for x in q.split(chr(63))):
            self.send(peer,"Сократите вопрос до 1600 символов.",key,"length");return
        with self.lock:
            busy=peer in self.pending
            full=self.q.full()
            if not busy and not full:
                self.pending.add(peer)
                self.q.put_nowait((peer,q,key))
        if busy:self.send(peer,"Предыдущий вопрос еще обрабатывается.",key,"busy")
        elif full:self.send(peer,"Очередь заполнена. Повторите запрос немного позже.",key,"full")
        else:self.send(peer,"Принял вопрос. Ищу и проверяю источники; локальный ответ может занять минуту или больше.",key,"ack")
    def answer_batch(self,peer,q,key):
        parts=[x.strip() for x in q.split(chr(63)) if x.strip()]
        if len(parts)<=1:
            return self.rag.answer(q)
        total=len(parts)
        counts=collections.Counter()
        for i,part in enumerate(parts,1):
            question=part+chr(63)
            started=time.perf_counter()
            try:
                reply,row=self.rag.answer(question)
            except Exception as e:
                reply="Technical error: "+type(e).__name__
                row=dict(status="technical_error")
            row["batch_index"]=i
            row["batch_total"]=total
            row["wall_seconds"]=round(time.perf_counter()-started,3)
            counts[str(row.get("status"))]+=1
            self.send(peer,f"[{i}/{total}] ({row[chr(119)+chr(97)+chr(108)+chr(108)+chr(95)+chr(115)+chr(101)+chr(99)+chr(111)+chr(110)+chr(100)+chr(115)]} s)\n\n"+reply,key,f"batch:{i}")
            with self.log.open("a",encoding="utf-8") as f:
                f.write(json.dumps(row,ensure_ascii=False)+chr(10))
            print(f"Batch: {i}/{total}",flush=True)
        return f"Batch completed: {total}/{total}\n"+str(dict(counts)),dict(status="batch_completed",total=total)
    def worker(self):
        while True:
            peer,q,key=self.q.get()
            t=time.perf_counter()
            try:
                reply,row=self.answer_batch(peer,q,key)
            except Exception as e:
                reply="Техническая ошибка обработки. Попробуйте позже."
                row=dict(status="technical_error",error_type=type(e).__name__)
            try:
                self.send(peer,reply,key,"answer")
                row["wall_seconds"]=round(time.perf_counter()-t,3)
                with self.log.open("a",encoding="utf-8") as f:f.write(json.dumps(row,ensure_ascii=False)+"\n")
                print("Request finished:",row.get("status"),row.get("route",""),row["wall_seconds"],"s",flush=True)
            finally:
                with self.lock:self.pending.discard(peer)
                self.q.task_done()
    def run(self,poll_info):
        server,key,ts=poll_info
        threading.Thread(target=self.worker,daemon=True,name="rag-worker").start()
        print("VK BOT READY — community",GROUP_ID,flush=True)
        print("Send /start (no code required)",flush=True)
        print("Pilot: up to 5 testers. Ctrl+C to stop.",flush=True)
        delay=1
        while True:
            try:
                r=self.vk.poll(server,key,ts)
                fail=r.get("failed")
                if fail==1:ts=str(r["ts"])
                elif fail in {2,3}:
                    s,k,new_ts=self.vk.server()
                    server,key=s,k
                    if fail==3:ts=new_ts
                elif fail:raise RuntimeError("Unexpected long poll failure")
                else:
                    ts=str(r["ts"])
                    for e in r.get("updates",[]):self.on_event(e)
                delay=1
            except (OSError,VKError,ValueError,RuntimeError,KeyError) as e:
                print("VK polling interrupted:",type(e).__name__,getattr(e,"code",""),flush=True)
                time.sleep(delay);delay=min(30,delay*2)

def selftest():
    from types import SimpleNamespace
    vk_secrets.selftest()
    assert validate_poll_server("https://lp.vk.com/wh1")
    try:validate_poll_server("https://vk.com.evil.example/poll");raise AssertionError
    except ValueError:pass
    assert random_id("a","b","c")==random_id("a","b","c")
    assert unpack(dict(type="message_new",group_id=GROUP_ID,object={"message":{"from_id":12,"peer_id":12,"id":2,"text":"fixture"}}))==(12,"fixture","12:2")
    assert unpack(dict(type="message_new",object={"message":{"from_id":12,"peer_id":2000000001,"text":"x"}})) is None
    good=format_result(dict(status="answer",answer="Проверенный ответ.",citations=[{"url":"https://magtu.ru/example","quote":"SECRET_RAW"}]))
    assert "https://magtu.ru/example" in good and "SECRET_RAW" not in good
    assert "огранич" not in good
    assert "разрешенным" in format_result(dict(status="answer",answer="fixture",citations=[{"url":"https://newlms.magtu.ru/private"}]))
    assert "нельзя отправить" in format_result(dict(status="answer",answer="example@example.com",citations=[{"url":"https://magtu.ru/example"}]))
    sent=[]
    fake=SimpleNamespace(send=lambda *a:sent.append(a))
    b=Bot(fake,None)
    event=lambda p,t,i:dict(type="message_new",group_id=GROUP_ID,event_id=str(i),object=dict(message=dict(from_id=p,peer_id=p,id=i,text=t)))
    b.on_event(event(10,"private unpaired question",1));assert not sent and b.q.empty()
    b.on_event(event(10,"/start",2));assert 10 in b.allowed
    b.on_event(event(10,"public fixture",3));assert b.q.qsize()==1
    b.on_event(event(10,"public fixture",3));assert b.q.qsize()==1
    assert 20 not in b.allowed
    for peer in range(21,26): b.on_event(event(peer,"/start",peer))
    assert len(b.allowed)==MAX_TESTERS and 25 not in b.allowed
    b.on_event(event(25,"private unpaired question",26));assert b.q.qsize()==1
    print("VK_BOT_SELFTEST_OK: pairing, deduplication, DM only, queue, public links and no raw proof; no network",flush=True)

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--configure",action="store_true")
    p.add_argument("--selftest",action="store_true")
    p.add_argument("--check",action="store_true",help="Verify Long Poll server without initializing RAG")
    a=p.parse_args()
    if a.selftest:selftest();return 0
    if a.configure:vk_secrets.configure();return 0
    token=vk_secrets.load()
    vk=VKTransport(token)
    poll_info=vk.server()
    print("VK community Long Poll connection ready.",flush=True)
    if a.check:return 0
    print("Loading local V12 index and Qwen...",flush=True)
    rag=Rag()
    Bot(vk,rag).run(poll_info)
    return 0
if __name__=="__main__":
    try:raise SystemExit(main())
    except KeyboardInterrupt:print("VK bot stopped.",flush=True)
    except Exception as exc:
        # Never output token, Long Poll key, HTTP URL containing a key, or remote payload.
        print("VK bot startup failed:",type(exc).__name__,getattr(exc,"code",""),flush=True)
        raise SystemExit(2)
