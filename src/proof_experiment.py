"""Explicit local literal-proof generation experiment; no pinned Dot files changed."""
import argparse, os, sys
from contextlib import nullcontext
import launch as L

# The original model, system prompt, options, evidence and rules are still checked.
# Only this separately named experiment appends a procedural instruction.
PROOF_SUFFIX = """
Дополнительное требование к полю proof: каждая quote должна быть короткой непрерывной ДОСЛОВНОЙ подстрокой text соответствующего evidence, скопированной без изменений. Никогда не сокращай цитату многоточием, не склеивай разнесённые места и не перефразируй. Для нескольких отдельных утверждений верни несколько элементов proof, даже с одним и тем же id. Сохрани в цитате необходимые условия, исключения и ограничения. Перед возвратом JSON проверь, что каждый quote целиком есть в одном фрагменте. При недостаточных доказательствах соблюдай исходный запрет на домыслы.
"""

def enable(v12):
    original=v12.OllamaPinned.generate
    def generate(self,prompt,system=None):
        # The schema smoke uses an explicit system; do not alter it.
        if system is not None:
            return original(self,prompt,system)
        return original(self,prompt,self.system+PROOF_SUFFIX)
    v12.OllamaPinned.generate=generate

def main():
    p=argparse.ArgumentParser(description="Explicit local literal-proof experiment (not original Dot benchmark)")
    p.add_argument("command",choices=["ask","chat"])
    p.add_argument("question",nargs="?")
    p.add_argument("--expanded",action="store_true")
    p.add_argument("--json",action="store_true")
    a=p.parse_args()
    if a.command=="ask" and not a.question: p.error("ask needs a question")
    os.environ["OLLAMA_HOST"]="127.0.0.1:11434"
    os.environ["OLLAMA_NO_CLOUD"]="1"
    os.chdir(L.SOURCE)
    sys.path.insert(0,str(L.TRAIN))
    import v12_local
    enable(v12_local)
    print("EXPERIMENT: local literal-proof suffix enabled; original Dot validator unchanged",flush=True)
    arg=["--interactive"] if a.command=="chat" else ["--query",a.question]
    if a.json:arg.append("--json")
    if a.expanded:
        # CPU mode is a separate local adapter, not the pinned Linux binary.
        # The three original reference probes and thresholds remain unchanged.
        import expanded_query_encoder as enc
        original_api=enc.api
        def cpu_api(route,body=None,timeout=240):
            if route=="/api/embed":
                body={**body,"options":{**body["options"],"num_gpu":0}}
            return original_api(route,body,timeout)
        enc.api=cpu_api
        class CPUCalibratedEncoder(enc.CalibratedExpandedEncoder):
            def __init__(self,*args,**kwargs):
                super().__init__(*args,**kwargs)
                self.backend_fingerprint=enc.sha(enc.canon({
                    "verified_ollama_backend":self.backend_fingerprint,
                    "embedding_options":{"num_ctx":2048,"num_gpu":0}
                }))
                print("Giga CPU calibration:",enc.canon(self.calibration),flush=True)
        enc.CalibratedExpandedEncoder=CPUCalibratedEncoder
        import expanded_hybrid_local as mod
        print("EXPERIMENT: expanded full corpus, CPU-only Giga with original calibration thresholds",flush=True)
        arg=["--experimental-expanded",*L.expanded_args(),*arg]
    else:
        mod=v12_local
        arg=["--experimental-v12",*arg]
    sys.argv=[mod.__file__,*arg]
    with L.snapshot_read_only() if a.expanded else nullcontext():
        mod.main()
if __name__=="__main__":
    main()
