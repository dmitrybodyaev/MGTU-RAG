"""V13 opt-in overlay after V12, deterministic typed arithmetic only.
V12 guard-first launcher stays unchanged. No pointer bundle, gold or Qwen.
"""
import json,pathlib
from v9_candidate import H,refusal
from v12_candidate import V12Candidate
from typed_arithmetic_v13_r4 import TypedArithmeticV13
MANIFEST='experiments/train_pass/V13_ARITHMETIC_CANDIDATE_MANIFEST.json'
ACTIVE=['V12_preserve','r4_exact_typed_arithmetic_only']
DISABLED=['thinking','weight_training','pointer_bundle','source_core','broad_lexical','adaptive_v1','adaptive_v2','dynamic_topk','dynamic_context','reranker_experiment']
def verify_v13(root):
 m=json.loads((root/MANIFEST).read_text())
 if m['version']!='V13-arithmetic-experimental-20261228' or m['scope']!='owner_private_code_only_no_reshare' or m['active']!=ACTIVE or m['disabled']!=DISABLED:raise RuntimeError('V13 manifest mismatch')
 for path,digest in m['files'].items():
  if H((root/path).read_bytes())!=digest:raise RuntimeError('V13 dependency changed: '+path)
class V13Candidate:
 def __init__(self,v12,frozen_inputs_only=False):
  if not isinstance(v12,V12Candidate):raise TypeError('Provide verified V12 instance')
  self.v12=v12;self.v=v12.v;self.v11=v12.v11;verify_v13(self.v.root)
  self.frozen_inputs_only=bool(frozen_inputs_only)
  if not self.frozen_inputs_only:
   # Live selection is allowed only on the latest guard-first local loader.
   # Frozen offline packets can instead be replayed without loading a model.
   if not getattr(v12,'local_typed_receipt',None):raise RuntimeError('Use guard-first V12 local loader before V13 live selection')
   for obj in (self.v.base,self.v.safe):
    idx=obj.idx;blocked={idx.byid[u] for u in self.v.guard.blocked}
    if any(blocked.intersection(map(int,inds)) for inds in idx.sets.values()) or any(idx.mat[i].any() for i in blocked):raise RuntimeError('V13 active quarantine check failed')
    if getattr(getattr(idx.lexical,'__func__',None),'__qualname__','')!='guard_local_index.<locals>.lexical':raise RuntimeError('V13 requires guarded in-memory FTS')
  self.arithmetic=TypedArithmeticV13(self.v,allowed_source_ids=set(self.v11.coverage),coverage=self.v11.coverage)
 def after_v12(self,q,old):
  if not self.v11._safe(old):return refusal('v13_unsafe_before')
  # Frozen V12 direct, exact group/ambiguity behavior always wins.
  if old.get('mode')!='model' or self.v11._keys(q):return old
  try:p=json.loads(old['prompt'])
  except (ValueError,TypeError,KeyError):return refusal('v13_invalid_old_packet')
  if p.get('question')!=q or p.get('evidence')!=old.get('evidence'):return refusal('v13_invalid_old_packet')
  r=self.arithmetic.propose(q)
  if not r:return old
  if r.get('mode')!='direct' or r.get('route') not in ('v13_employment_metrics','v13_transfer_metrics') or not self.v11._safe(r,True):return old
  res=r.get('result',{});sp=r.get('provenance',[])
  if res.get('status')!='answer' or len(res.get('proof',[]))!=len(sp) or not all(q0['id']==x['id'] and q0['quote']==x['text'] for q0,x in zip(res['proof'],sp)):return old
  return r
 def select(self,q,v=None):
  if self.frozen_inputs_only:raise RuntimeError('Frozen-input diagnostic forbids live selection')
  return self.after_v12(q,self.v12.select(q,v))
 def upgrade(self,q,old,baseline=None):
  return self.after_v12(q,self.v12.upgrade(q,old,baseline))
 def resolve(self,selected,model_result=None,finish='stop'):
  if not self.v11._safe(selected):return refusal('v13_unsafe_selected')['result']
  return self.v12.resolve(selected,model_result,finish)
