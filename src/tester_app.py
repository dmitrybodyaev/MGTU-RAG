"""One-click local MGTU tester: original V12 + the already-tested literal-proof suffix.

Approved base corpus first; optional lazy expanded fallback on ordinary nonanswers. No cloud inference, pull,
training, hidden evaluation data or changes to Dot's original files.
"""
import argparse
import datetime as dt
import json
import os
import pathlib
import shutil
import subprocess
import sys
import time
import uuid

import launch as L
import proof_experiment
import fallback_local

ROOT=L.ROOT
REPORTS=ROOT/"reports"
STRONG_RISKS={"secret_assignment","private_key","url_userinfo","bearer"}

def setup():
    os.environ["OLLAMA_HOST"]="127.0.0.1:11434"
    os.environ["OLLAMA_NO_CLOUD"]="1"
    os.environ["POWERSHELL_TELEMETRY_OPTOUT"]="1"
    os.environ["DOTNET_CLI_TELEMETRY_OPTOUT"]="1"
    os.chdir(L.SOURCE)
    sys.path.insert(0,str(L.TRAIN))
    import v12_local as v
    return v

def ensure_ollama(v):
    try:
        v.api("/api/tags",timeout=3)
        return
    except (OSError,ValueError,RuntimeError):
        pass
    ollama=shutil.which("ollama")
    if not ollama:
        raise RuntimeError("Ollama не найден. Нужна установленная локальная Ollama.")
    log=REPORTS/"ollama_start.log"
    with log.open("ab") as f:
        proc=subprocess.Popen([ollama,"serve"],stdout=f,stderr=f,
            env=os.environ.copy(),creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
    for _ in range(15):
        time.sleep(1)
        try:
            v.api("/api/tags",timeout=3)
            return
        except (OSError,ValueError,RuntimeError):
            if proc.poll() is not None:
                break
    raise RuntimeError("Локальная Ollama не запустилась. См. reports/ollama_start.log.")

def answer_once(v,z,model,q,fallback=None):
    risks=set(z.v.cg.risks(q))
    t=time.perf_counter()
    if risks & STRONG_RISKS:
        from v9_candidate import refusal
        sel=refusal("unsafe_query")
    else:
        sel=z.select(q,model.embed(q))
    search=round(time.perf_counter()-t,3)
    r=v.output(z,sel,q,model)
    r["search_and_embedding_seconds"]=search
    if fallback is not None:
        r=fallback.try_answer(q,r)
    # Never write possible credentials or other flagged material into the test log.
    return ("[удалено: защитная проверка]" if risks else q),r

def save(report,row):
    with report.open("a",encoding="utf-8") as f:
        f.write(json.dumps(row,ensure_ascii=False)+"\n")
        f.flush()

def display(r):
    print("\n"+r["answer"])
    for c in r.get("citations",[]):
        print("\nИсточник:",c["url"])
        print("Цитата:",c["quote"])
    s=r.get("search_and_embedding_seconds",0)
    g=r.get("completion_wall_seconds",0)
    print(f"\nСтатус: {r['status']} | поиск: {s:.2f} с | ответ: {g:.2f} с | всего: {s+g:.2f} с",flush=True)

def selftest(v):
    # Local synthetic canary. The immutable data and all Dot code hashes checked.
    v.code_check();v.check_data();v.smoke()
    from types import SimpleNamespace
    class CG:
        @staticmethod
        def risks(q):return ["secret_assignment"] if q=="test-secret" else []
    class Fake:
        v=SimpleNamespace(cg=CG())
        def select(self,q,x):
            assert q=="public-fixture" and x==123
            return dict(mode="direct",route="synthetic",provenance=[],result=dict(status="insufficient",answer="fixture",sources=[],proof=[]))
        def resolve(self,s,*_):return s["result"]
    class Model:
        calls=0
        def embed(self,q):
            self.calls+=1
            return 123
    m=Model();z=Fake()
    q,r=answer_once(v,z,m,"public-fixture")
    assert q=="public-fixture" and r["route"]=="synthetic" and m.calls==1
    q,r=answer_once(v,z,m,"test-secret")
    assert q!="test-secret" and r["route"]=="unsafe_query" and m.calls==1
    fallback_local.selftest()
    print("MGTU_TESTER_SELFTEST_OK; code/data hashes verified; synthetic routing/logging only; no model or external connection",flush=True)

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--selftest",action="store_true")
    p.add_argument("--ask",help="Optional single question")
    a=p.parse_args()
    v=setup()
    if a.selftest:
        selftest(v);return 0
    REPORTS.mkdir(exist_ok=True)
    name="TEST_"+dt.datetime.now().strftime("%Y%m%d_%H%M%S")+"_"+uuid.uuid4().hex[:6]+".jsonl"
    report=REPORTS/name
    print("МГТУ — локальный консультант",flush=True)
    print("Запускаю проверенный базовый индекс и Qwen. Подождите готовности.",flush=True)
    cfg=v.code_check();v.check_data()
    z=v.init_candidate(cfg)
    ensure_ollama(v)
    sy=(v.ROOT/"diag40/source_group/system_prompt.txt").read_bytes()
    v.need(v.sha(sy)==v.SYSTEM_SHA,"System prompt hash mismatch")
    proof_experiment.enable(v)
    model=v.OllamaPinned(cfg["ollama_qwen_tag"],cfg["ollama_giga_tag"],sy.decode("utf-8"))
    fallback=fallback_local.LazyExpandedFallback(z,model,cfg)
    save(report,dict(type="session",profile="V12_BASE_LITERAL_PROOF_CASCADE",local_only=True,expanded_fallback=True,started=dt.datetime.now().isoformat()))
    print("Готово. Задавайте вопросы об университете.",flush=True)
    print("Вопросы и подтвержденные ответы записываются локально. Не вводите личные данные и пароли.",flush=True)
    print("Отчет:",report,flush=True)
    n=0
    while True:
        try:
            q=a.ask if a.ask is not None else input("\nВопрос (пусто — выход): ")
        except (EOFError,KeyboardInterrupt):
            break
        q=q.strip()
        if not q:break
        n+=1
        print("Ищу и проверяю источники...",flush=True)
        try:
            safe_question,r=answer_once(v,z,model,q,fallback)
            save(report,dict(type="result",number=n,question=safe_question,**r))
            display(r)
        except (RuntimeError,ValueError,OSError,KeyError) as exc:
            save(report,dict(type="technical_error",number=n,error_type=type(exc).__name__))
            print("Техническая ошибка. Ответ не подтвержден; можно задать другой вопрос.",flush=True)
        if a.ask is not None:break
    print("\nОтчет для тестировщика:",report,flush=True)
    return 0
if __name__=="__main__":
    try:raise SystemExit(main())
    except (RuntimeError,OSError,ValueError,KeyError,ImportError) as e:
        print("Ошибка запуска:",str(e),file=sys.stderr,flush=True)
        raise SystemExit(2)
