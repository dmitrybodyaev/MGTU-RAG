"""V12 owner-private opt-in candidate: immutable V11 then Scope V3.
V9/V10/V11 stay separately frozen. No pointer bundle, Qwen thinking, weight
training, gold, query ID, or prompt rewriting in this module.
"""
import datetime as dt,json,pathlib,re
from v9_candidate import H,refusal
from v11_candidate import V11Candidate
from evidence_scope_guard_v3 import EvidenceScopeGuardV3
MANIFEST='experiments/train_pass/V12_CANDIDATE_MANIFEST.json'
ACTIVE=['V11_exact_and_group_preserved','scope_v3_verified_direct_only']
DISABLED=['broad_lexical','adaptive_v1','adaptive_v2','pointer_bundle','thinking','weight_training','broad_group_replacement','scope_v1','scope_v2']
def verify_v12(root):
 m=json.loads((root/MANIFEST).read_text())
 if m['version']!='V12-candidate-20261228' or m['active']!=ACTIVE or m['disabled']!=DISABLED or m['scope']!='owner_private_code_only_no_reshare':raise RuntimeError('V12 manifest mismatch')
 for path,digest in m['files'].items():
  if H((root/path).read_bytes())!=digest:raise RuntimeError('V12 dependency mismatch: '+path)
class V12Candidate:
 def __init__(self,v11=None,as_of=None):
  self.v11=v11 or V11Candidate();self.v=self.v11.v;verify_v12(self.v.root)
  # Date belongs to snapshot config, not wall-clock guess.
  if not isinstance(as_of,dt.date):raise TypeError('explicit snapshot date required')
  # Scope V3 makes statements about the complete source snapshot. It may
  # only inspect source content whose exact *entire* raw span is covered
  # by V11's allowed chunk union; partial-source coverage is not enough.
  full=set()
  for sid,cov in self.v11.coverage.items():
   seg=self.v.guard.safe_segments.get(sid,[])
   if len(seg)!=1:continue
   a,b,_,_=seg[0]
   if a==0 and any(lo==0 and b<=hi for lo,hi in cov):full.add(sid)
  self.scope=EvidenceScopeGuardV3(self.v,as_of,full)
  self.full_scope_sources=frozenset(full)
 def after_v11(self,q,z):
  if not self.v11._safe(z):return refusal('v12_unsafe_selection')
  # Preserve previously verified deterministic answers and exact group
  # routes. New clarification never replaces their prior result.
  if z.get('mode')!='model' or self.v11._keys(q):return z
  proposed=self.scope.propose(q,z)
  if proposed is None:
   # For an explicit schedule query, a retrieved unrelated partial source
   # must not veto an independently complete schedule table. Do not ignore
   # partial potentially competing schedule/GIA sources and do not change
   # the actual model packet. The scope view contains only eligible spans.
   pr=z.get('provenance',[])
   partial=[a for a in pr if a['source_id'] not in self.full_scope_sources]
   eligible=[a for a in pr if a['source_id'] in self.full_scope_sources]
   if partial and eligible and re.search(r'\bгиа\b',q,re.I) and re.search(r'расписани\w*',q,re.I) and not any(re.search(r'гиа|расписани\w*|государственн\w*\s+аттестаци\w*',self.v.s[a['source_id']]['title'],re.I) for a in partial):
    trial=self.scope.propose(q,{'mode':'model','route':z['route'],'provenance':eligible})
    if trial and trial['route']=='scope_schedule_group':proposed=trial
  # Scope gate may return only direct source-backed output, never alter
  # a model prompt or add arbitrary retrieval. Competing/absent -> fallback.
  if not proposed or proposed.get('mode')!='direct' or not self.v11._safe(proposed,True):return z
  if any(a['source_id'] not in self.full_scope_sources for a in proposed['provenance']):return z
  return proposed
 def upgrade(self,q,old,baseline=None):
  return self.after_v11(q,self.v11.upgrade(q,old,baseline))
 def select(self,q,v=None):
  return self.after_v11(q,self.v11.select(q,v))
 def resolve(self,selected,model_result=None,finish='stop'):
  if not self.v11._safe(selected):return refusal('v12_unsafe_selected')['result']
  return self.v11.resolve(selected,model_result,finish)
