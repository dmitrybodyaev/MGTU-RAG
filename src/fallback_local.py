"""Lazy local second-stage retrieval after an ordinary V12 nonanswer.

A validated base answer is never replaced. Protected/direct/typed/clarify routes
remain unchanged. Expanded data is read-only and CPU-calibrated at the original
thresholds. A failed expanded proof is never returned as an answer.
"""
from __future__ import annotations
import json
import time
import launch as L

ORDINARY={"v8_byte_preserved","v8_guarded_repack","v8_common_filtered"}

def should_expand(base):
    return (
        base.get("status")=="insufficient"
        and base.get("route") in ORDINARY
        and base.get("execution")=="local_qwen_9b"
    )

def merge(base,expanded,wall,search,completion,init_seconds):
    r=dict(expanded) if expanded.get("status") in {"answer","clarify"} else dict(base)
    r.update(
        fallback_attempted=True,
        fallback_outcome=expanded.get("status","insufficient"),
        base_route=base.get("route"),
        base_status=base.get("status"),
        base_search_seconds=base.get("search_and_embedding_seconds",0),
        base_completion_seconds=base.get("completion_wall_seconds",0),
        expanded_init_seconds=round(init_seconds,3),
        expanded_search_seconds=round(search,3),
        expanded_completion_seconds=round(completion,3),
        fallback_wall_seconds=round(wall,3),
        search_and_embedding_seconds=round(base.get("search_and_embedding_seconds",0)+max(0,wall-completion),3),
        completion_wall_seconds=round(base.get("completion_wall_seconds",0)+completion,3),
    )
    return r

class LazyExpandedFallback:
    def __init__(self,z,model,cfg):
        self.z=z
        self.model=model
        self.cfg=cfg
        self.hy=None
        self.enc=None
        self.disabled=None

    def _init(self):
        from expanded_hybrid_local import verify_code
        from expanded_hybrid_runtime import ExpandedHybrid
        import expanded_query_encoder as e
        verify_code()
        print("Подключаю расширенный архив (первый резервный запрос будет дольше)...",flush=True)
        self.hy=ExpandedHybrid(self.z,L.PROJECTION,L.FULL,live=True,partial_receipt_sha=L.RECEIPT_PIN)
        original_api=e.api
        def cpu_api(route,body=None,timeout=240):
            if route=="/api/embed":
                body={**body,"options":{**body["options"],"num_gpu":0}}
            return original_api(route,body,timeout)
        e.api=cpu_api
        receipt=json.loads((L.FULL/"PACKAGE_RECEIPT.owner.json").read_bytes())
        self.enc=e.CalibratedExpandedEncoder(self.cfg["ollama_giga_tag"],L.CALIBRATION,receipt["contract"])
        self.enc.backend_fingerprint=e.sha(e.canon({
            "verified_ollama_backend":self.enc.backend_fingerprint,
            "embedding_options":{"num_ctx":2048,"num_gpu":0}
        }))
        print("Расширенный архив готов.",flush=True)

    def try_answer(self,q,base):
        if not should_expand(base):
            return base
        if self.disabled:
            return dict(base,fallback_attempted=False,fallback_outcome="expanded_unavailable",fallback_error_type=self.disabled)
        print("В базовом индексе не получен подтвержденный ответ. Ищу в расширенном архиве...",flush=True)
        t0=time.perf_counter()
        init=search=completion=0.0
        try:
            with L.snapshot_read_only():
                if self.enc is None:
                    t=time.perf_counter()
                    try:
                        self._init()
                    except Exception as exc:
                        self.disabled=type(exc).__name__
                        self.hy=self.enc=None
                        raise
                    finally:
                        init=time.perf_counter()-t
                t=time.perf_counter()
                blob,receipt=self.enc.encode(q)
                wrapped=self.hy.select(q,blob,receipt,calibrated=self.enc)
                search=time.perf_counter()-t
                if wrapped["kind"]!="expanded":
                    r=merge(base,{"status":"not_retrieved"},time.perf_counter()-t0,search,0,init)
                    r["fallback_outcome"]=wrapped.get("reason","expanded_not_retrieved")
                    return r
                t=time.perf_counter()
                try:
                    raw,meta=self.model.generate(wrapped["selection"]["prompt"])
                    result,cs=self.hy.resolve(wrapped,raw,"stop")
                finally:
                    completion=time.perf_counter()-t
                # Preserve exact provenance; display() expects the 'url' alias.
                citations=[dict(c,url=c.get("source_url",c.get("url",""))) for c in cs]
                candidate=dict(
                    status=result["status"],answer=result["answer"],citations=citations,
                    route="expanded_hybrid_fallback",execution="local_qwen_9b",
                    **meta,
                    note="Дословные цитаты привязаны к проверенному локальному снимку; полнота и актуальность не гарантируются.",
                    expanded_dense_coverage=self.hy.giga.coverage,
                )
                return merge(base,candidate,time.perf_counter()-t0,search,completion,init)
        except Exception as exc:
            r=merge(base,{"status":"failed"},time.perf_counter()-t0,search,completion,init)
            r["fallback_outcome"]="expanded_failed"
            r["fallback_error_type"]=type(exc).__name__
            print("Расширенный ответ не подтвержден; сохраняю исходный отказ.",flush=True)
            return r

def selftest():
    b=dict(status="insufficient",route="v8_byte_preserved",execution="local_qwen_9b",answer="base",search_and_embedding_seconds=2.0,completion_wall_seconds=4.0)
    assert should_expand(b)
    for k,val in [("status","answer"),("status","clarify"),("execution","local_qwen_rejected"),("route","unsafe_query"),("route","group_exact"),("route","v11_group_not_safely_packed")]:
        assert not should_expand(dict(b,**{k:val}))
    a=dict(status="answer",route="expanded_hybrid_fallback",answer="fixture",citations=[])
    r=merge(b,a,10,3,5,2)
    assert r["answer"]=="fixture" and r["fallback_attempted"] and r["search_and_embedding_seconds"]==7 and r["completion_wall_seconds"]==9
    r=merge(b,{"status":"insufficient"},10,3,5,2)
    assert r["answer"]=="base" and r["fallback_outcome"]=="insufficient"
    print("CASCADE_SELFTEST_OK; base success/direct/clarify/technical failure preserved; ordinary insufficient can fall back; failed expanded result not returned",flush=True)
