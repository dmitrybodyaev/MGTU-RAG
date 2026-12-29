"""V11 opt-in owner-private candidate. Frozen V10/V9 remain unchanged.
Groups: strict exact GIA direct; otherwise preserve the complete safe V8 packet.
No runtime gold, qid lookup, thinking, new rules or model weight changes.
"""
import collections,json,sys
from pathlib import Path
from v9_candidate import V9Candidate,ENC,H,refusal
from v10_candidate import V10Candidate
MANIFEST='experiments/train_pass/V11_CANDIDATE_MANIFEST.json'
FEATURES=['V10_non_group_preserved','group_canonical_exact','GIA_header_row_direct','group_additive_only']
DISABLED=['broad_lexical','adaptive_v1','adaptive_v2','pointer_bundle','thinking','weight_training','evidence_sufficiency','broad_group_replacement']
CAP=5500;BLOCKS=4
V8_BASE_ROUTES={'v8_byte_preserved','v8_guarded_repack','v8_common_filtered'}

def verify_v11(root):
 m=json.loads((root/MANIFEST).read_text())
 if m['version']!='V11-candidate-20261228' or m['scope']!='owner_private_code_only_no_reshare' or m['active']!=FEATURES or m['disabled']!=DISABLED or m['group_budget']!={'blocks':BLOCKS,'chars':CAP}:raise RuntimeError('V11 manifest mismatch')
 for f,h in m['files'].items():
  if H((root/f).read_bytes())!=h:raise RuntimeError('V11 dependency pin mismatch: '+f)

class V11Candidate:
 def __init__(self,v10=None,allowed_uids=None):
  self.v10=v10 or V10Candidate();self.v=self.v10.v;verify_v11(self.v.root)
  from pathlib import Path
  path=str(self.v.root/'experiments/group_schedule')
  if path not in sys.path:sys.path.insert(0,path)
  from group_schedule import GroupSchedule,contains
  from direct_renderer import ScheduleDirect
  self.gs=GroupSchedule(self.v);self.d=ScheduleDirect(self.v);self.contains=contains
  permitted={u for u,x in self.v.h.items() if u not in self.v.guard.blocked and (self.v10.allowed_source_ids is None or x['source_id'] in self.v10.allowed_source_ids)}
  self.allowed=frozenset(permitted if allowed_uids is None else allowed_uids)
  if not self.allowed or not self.allowed<=permitted:raise ValueError('invalid V11 allowed scope')
  by=collections.defaultdict(list)
  for u in self.allowed:
   x=self.v.h[u];by[x['source_id']].append((x['start'],x['end']))
  self.coverage={}
  for sid,arr in by.items():
   merged=[]
   for a,b in sorted(arr):
    if merged and a<=merged[-1][1]:merged[-1]=(merged[-1][0],max(b,merged[-1][1]))
    else:merged.append((a,b))
   self.coverage[sid]=tuple(merged)
 def _safe(self,z,require_evidence=False):
  if not self.v10._safe(z,require_evidence):return False
  return all(any(a<=x['start']<x['end']<=b for a,b in self.coverage.get(x['source_id'],())) for x in z.get('provenance',[]))
 def _model(self,z,q):
  if not self._safe(z,True) or z.get('mode')!='model':return False
  try:p=json.loads(z['prompt'])
  except (ValueError,TypeError,KeyError):return False
  return set(p)=={'question','evidence','rules_not_evidence'} and p['question']==q and p['evidence']==z['evidence'] and isinstance(p['rules_not_evidence'],list)
 def _keys(self,text):return set(self.v.group_keys(text,self.v.gate.prefixes))
 def _represented(self,z):return set().union(*(self._keys(x['text']) for x in z['provenance']))
 def _absence(self,q):return self.v.gate.route(q,[],self.allowed,limit=1)['missing']
 def _bounded_missing(self):
  r=refusal('v11_group_missing_bounded','clarify');r['result']['answer']='В текущем доступном индексе не найдено точное обозначение одной из указанных групп. Уточните обозначение группы.'
  return r
 def _add(self,q,base,extra,route):
  # Atomic append, no deletion/reorder/change of any original evidence or rules.
  if not self._model(base,q) or not self._safe(extra,True):return None
  ev=list(base['evidence']);pr=list(base['provenance']);labels={x['id'] for x in ev}
  for e,x in zip(extra['evidence'],extra['provenance']):
   if any(self.contains(b,x) for b in pr):continue
   lab=next((f'S{i}' for i in range(1,BLOCKS+1) if f'S{i}' not in labels),None)
   if lab is None:return None
   labels.add(lab);ev.append(dict(e,id=lab));pr.append(dict(x,id=lab))
  if len(ev)>BLOCKS or sum(len(e['text']) for e in ev)>CAP:return None
  if len(ev)==len(base['evidence']):return base
  p=json.loads(base['prompt']);p['evidence']=ev
  z=dict(mode='model',route=route,prompt=ENC(p),evidence=ev,provenance=pr)
  return z if self._model(z,q) else None
 def _group(self,q,old,baseline):
  wanted=self._keys(q)
  if self.v.cg.risks(q) and set(self.v.cg.risks(q)) & {'secret_assignment','private_key','url_userinfo','bearer'}:return refusal('unsafe_query')
  if self._absence(q):return self._bounded_missing()
  d=self.d.propose(q,self.allowed)
  if d is not None and self._safe(d,True):return d
  # Other V10 exact deterministic routes retain their own prior behavior.
  if old and old.get('mode')=='direct' and not old.get('route','').startswith('group_') and self._safe(old,True):return old
  b=baseline if self._model(baseline,q) and baseline.get('route') in V8_BASE_ROUTES else None
  if b is None and self._model(old,q) and old.get('route') in V8_BASE_ROUTES:b=old
  # No generic model packet from exact-group-only evidence can replace V8.
  if b is None:return refusal('v11_group_baseline_unavailable')
  x=self.gs.pack(q,self.allowed)
  if x and x.get('mode')=='structured_evidence_only':
   a=self._add(q,b,x,'v11_group_header_added')
   if a and wanted<=self._represented(a):return a
  if wanted<=self._represented(b):return b
  # Extra group snippets are exact literal source-bound evidence (not answer
  # sufficiency). Append only if every requested group then represented.
  if self._model(old,q) and old.get('route')=='group_exact':
   a=self._add(q,b,old,'v11_group_additive')
   if a and wanted<=self._represented(a):return a
  return refusal('v11_group_not_safely_packed')
 def upgrade(self,q,old,baseline=None):
  if self._keys(q):return self._group(q,old,baseline)
  r=self.v10.upgrade(q,old)
  return r if self._safe(r) else refusal('v11_scope')
 def _baseline(self,q,vector):
  if vector is None:return None
  for name,tag in (('base','v8_byte_preserved'),('safe','v8_guarded_repack')):
   obj=getattr(self.v,name)
   _,p,pr=obj.retrieve(q,vector);a=self.v._anchored(p['evidence'],pr['candidate'])
   z=dict(mode='model',route=tag,prompt=ENC(p),evidence=p['evidence'],provenance=a) if a else None
   if self._model(z,q):return z
  return None
 def select(self,q,v=None):
  if not self._keys(q):
   z=self.v10.select(q,v);return z if self._safe(z) else refusal('v11_scope')
  if set(self.v.cg.risks(q)) & {'secret_assignment','private_key','url_userinfo','bearer'}:return refusal('unsafe_query')
  if self._absence(q):return self._bounded_missing()
  d=self.d.propose(q,self.allowed)
  if d is not None and self._safe(d,True):return d
  b=self._baseline(q,v)
  a=self._group(q,None,b)
  if a.get('mode')=='model' or v is None or b is None:return a
  old=self.v10.select(q,v)
  return self._group(q,old,b)
 def resolve(self,selected,model_result=None,finish='stop'):
  if not self._safe(selected):return refusal('v11_unsafe_selected')['result']
  return self.v10.resolve(selected,model_result,finish)
