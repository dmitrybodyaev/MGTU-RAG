"""V10 experimental owner-private controller; frozen V9 remains default.
Composes G3 exact evidence-only, independently checked ambiguity/calendar
direct proposals. No runtime gold, qid matching, pointer bundle, thinking,
model training, or prompt/rule rewriting. All source policy checks fail closed.
"""
import json,pathlib,re,sys
from v9_candidate import V9Candidate,ENC,H,strict_schema,refusal
ROOT=pathlib.Path(__file__).resolve().parents[2]
MANIFEST='experiments/train_pass/V10_CANDIDATE_MANIFEST.json'
ACTIVE=['V9_preserve','ambiguity_direct','calendar_direct','G3_structured_evidence_only']
DISABLED=['broad_lexical','adaptive_v1','adaptive_v2','pointer_bundle','thinking','weight_training']
# Newly composed routes remain narrow: a second unrelated domain or an
# explicit process/eligibility request needs ordinary retrieval, not a row.
EXTRA_DOMAIN=re.compile(r'\b(?:общежит\w*|стипенди\w*|отсроч\w*|военн\w*|библиотек\w*|деканат\w*|располож\w*|адрес\w*|контакт\w*|телефон\w*|психолог\w*|медицин\w*|зарплат\w*)\b|\b(?:как\s+(?:поступ\w*|перевес\w*|подать|оформ\w*|получ\w*)|какие\s+документ\w*|порядок\s+(?:поступ\w*|перевод\w*|оформ\w*)|услови\w*\s+(?:поступ\w*|перевод\w*))\b',re.I)
def verify_v10(root):
 m=json.loads((root/MANIFEST).read_text())
 if m['version']!='V10-candidate-20261228' or m['active']!=ACTIVE or m['disabled']!=DISABLED or m['scope']!='owner_private_code_only_no_reshare':raise RuntimeError('V10 manifest mismatch')
 for f,h in m['files'].items():
  if H((root/f).read_bytes())!=h:raise RuntimeError('V10 dependency pin mismatch: '+f)
class V10Candidate:
 def __init__(self,v9=None,allowed_source_ids=None):
  # Optional restrictive diagnostic scope; never expands base ACL.
  self.v=v9 or V9Candidate()
  verify_v10(self.v.root)
  self.allowed_source_ids=None if allowed_source_ids is None else frozenset(allowed_source_ids)
  for p in ('experiments/ambiguity_gate','experiments/train_pass'):
   path=str(self.v.root/p)
   if path not in sys.path:sys.path.insert(0,path)
  from general_intent_v3 import GeneralIntentV3
  from gate import AmbiguityGate
  from calendar_direct import CalendarDirect
  self.g=GeneralIntentV3(self.v);self.a=AmbiguityGate(self.v);self.c=CalendarDirect(self.v)
 def _safe(self,z,require_evidence=False):
  if not z or not isinstance(z,dict):return False
  ev=z.get('evidence',[]);pr=z.get('provenance',[])
  if len(ev)!=len(pr) or require_evidence and not pr:return False
  if self.allowed_source_ids is not None and any(x['source_id'] not in self.allowed_source_ids for x in pr):return False
  if pr:
   # Reconstruct provenance from original safe corpus; equality includes
   # label/source/revision/coordinates/hash/text and pre-existing ACL checks.
   a=self.v._anchored(ev,pr)
   if a!=pr:return False
  elif z.get('mode')=='model':return False
  if z.get('mode')=='direct':
   res=z.get('result')
   if not strict_schema(res) or self.v.cg.risks(res['answer']):return False
   if res['status']!='answer':return not res['sources'] and not res['proof']
   return bool(pr and len(res['sources'])==len(set(res['sources']))==len(pr) and set(res['sources'])=={x['id'] for x in pr} and {x['id'] for x in res['proof']}==set(res['sources']) and all(p['quote']==next(x['text'] for x in pr if x['id']==p['id']) for p in res['proof']))
  return True
 def upgrade(self,q,old):
  # Internal seam for evaluating frozen V9 selections. Old evidence must
  # satisfy same ACL before any return; missing provenance never becomes public.
  if not self._safe(old):return refusal('v10_unsafe_existing')
  if old['mode']=='direct' or old['route']=='group_exact':return old
  if old['mode']!='model' or self.v.cg.risks(q) or self.v.group_keys(q,self.v.gate.prefixes) or EXTRA_DOMAIN.search(q):return old
  p=json.loads(old['prompt'])
  if p['question']!=q or p['evidence']!=old['evidence'] or set(p)!={'question','evidence','rules_not_evidence'}:return refusal('v10_invalid_existing')
  a=self.a.propose(q);c=self.c.propose(q);g=self.g.propose(q)
  # Proposal failure on scope, ACL or exact raw coordinates is a fallback,
  # never a reason to expose residual text or silently choose another route.
  if any(z is not None and not self._safe(z,True) for z in (a,c,g)):return old
  if a is not None:
   # Missing dimension must be independently ambiguous; a simultaneous
   # evidence-only or calendar-direct proposal indicates parser disagreement.
   if c is not None or g is not None:return old
   if a['result']['status']=='clarify' and a['route'].startswith('clarify_') and a.get('missing') and a.get('options'):
    return a
   return old
  if c is not None:
   # Direct calendar is only allowed when independent G3 exact operands,
   # source spans and arithmetic agree with stricter residual grammar.
   if g is not None and g['route']=='general_calendar' and c['route']=='general_calendar_direct' and g['typed_fields']==c['typed_fields'] and g['provenance']==c['provenance'] and c['result']['status']=='answer':return c
   return old
  if g is None or not self.g.structural_sufficiency(q,g) or self.g.old_sufficient(old,g):return old
  # Same global prompt, exact unchanged rule list. Only retrieved evidence
  # is replaced; bounded structural complete data, no generated answers.
  if len(g['provenance'])>6 or sum(len(x['text']) for x in g['evidence'])>5500:return old
  p['evidence']=g['evidence']
  return {'mode':'model','route':g['route'],'prompt':ENC(p),'evidence':g['evidence'],'provenance':g['provenance']}
 def select(self,q,v=None):
  return self.upgrade(q,self.v.select(q,v))
 def resolve(self,selected,model_result=None,finish='stop'):
  if not self._safe(selected):return refusal('v10_unsafe_selected')['result']
  return self.v.resolve(selected,model_result,finish)
