"""V9 owner-private conditional candidate; no model/network, no runtime gold or qid.

Run in the existing verified owner workspace root. Only active paths:
credential quarantine, guarded DPO/denominator, typed archive, exact group,
unchanged audited V8 fallback. Broad/adaptive lexical variants disabled.
"""
from pathlib import Path
import sys,json,re,hashlib,time,copy
H=lambda x:hashlib.sha256(x if isinstance(x,bytes) else x.encode()).hexdigest()
ENC=lambda x:json.dumps(x,ensure_ascii=False,separators=(',',':'))
PINS={
 'experiments/v8_integrated/pipeline.py':'63bf3826214cbe090000d6170f604d7ed076aa82f88784d2d2c95c68de3fec5c',
 'experiments/verified_rows/rows.py':'c4be413ac2cd7695d195e50d7087565a1edd96da5e99e1285777b2a393b6e3a8',
 'experiments/verified_rows/route.py':'b5122bc892a1ce99849e61b5f9aba16c136bfe0b03985ed1e6450155396df4f9',
 'diag40/source_group/retrieval.py':'afdd43a3a287ba7a26ed012bda81a1fc4c17ab2e51d18b44a30d3aae0be1620c',
 'diag40/source_group/selected_config.json':'ad6b5a836032ff53618bfd4c91c27068dde538fd6090b30bb6080eb5bda94da6',
 'diag40/synthetic_rules/rules.py':'0b80cc682dc40b747cb71268732a86420d8d5ffb3af84ec91ae7f9540df7bc93',
 'v7_ab_inbound/MGTU_V5/search5.py':'54977034e4b66f4f0787622fd913c5a4c49c4b772e8264caef2ddf36970e0845',
 'v7_ab_inbound/MGTU_V5/context5.py':'bc780a94284f0b974386e025272a9651ef394ad74a44893e39f6c9d579f1a74b',
 'v7_ab_inbound/MGTU_V5/mgtu_search_v4.py':'9419769bdc179a11f196754a784618651b72bd29acd04fa601e81ec71cd81a7c',
 'diag40/source_group/system_prompt.txt':'79397339969fba5a05307b72e983cb91d2111eddb4eb34d1c78293c859c167cb',
 'diag40/team_safe32/load.py':'b47f046e2091053d52a9b34ce2cc79a3a0d3ddf8d4be0b0263f733e41c7ffe47',
 'experiments/group_normalization/v5_approved.group.sqlite':'7af94d2b1277f979e91fcdec45e34a2dbfa8bf005458744ca2d3fe00ed052e70' # replaced by manifest below
}
def verify(root):
 for rel,h in PINS.items():
  if H((root/rel).read_bytes())!=h:raise RuntimeError('Pinned owner dependency changed: '+rel)
 manifest=json.loads((root/'experiments/train_pass/V9_CANDIDATE_MANIFEST.json').read_text())
 if manifest.get('scope')!='owner_private_code_only_no_reshare' or manifest.get('version')!='V9-candidate-20261228' or manifest.get('active')!=['credential_guard','guarded_deterministic','typed_archive','exact_group','fixed_v8_fallback'] or manifest.get('disabled')!=['broad_lexical','adaptive_v1','adaptive_v2','thinking','weight_training']:raise RuntimeError('V9 manifest scope/config mismatch')
 for rel,h in manifest['component_sha256'].items():
  if H((root/rel).read_bytes())!=h:raise RuntimeError('V9 component changed: '+rel)
def refusal(reason,status='insufficient'):
 return {'mode':'direct','route':reason,'result':dict(status=status,answer='Не могу подтвердить ответ по доступным безопасным источникам.' if status=='insufficient' else 'Уточните группу или обозначение: для всех указанных групп не найдены подтверждённые отрывки.',sources=[],proof=[]),'evidence':[],'provenance':[]}
def literal_alignment(raw,quote):
 # Unique contiguous raw substring with whitespace-only normalization.
 def canonmap(t):
  chars=[];pos=[];pending=None
  for i,ch in enumerate(t):
   if ch.isspace():
    if chars and pending is None:pending=i
   else:
    if pending is not None:chars.append(' ');pos.append(pending);pending=None
    chars.append(ch);pos.append(i)
  return ''.join(chars),pos
 q=' '.join(quote.split())
 if not q or not re.search(r'\w',q):return None
 t,m=canonmap(raw);start=t.find(q)
 if start<0 or t.find(q,start+1)>=0:return None
 a,b=m[start],m[start+len(q)-1]+1
 return a,b,raw[a:b]
def calendar_scope_complete(question):
 # Full supported two-program calendar question; balanced nested title quotes.
 x=[];depth=0
 for c in question.casefold().replace('ё','е'):
  if c=='«':
   if depth==0:x.append('<label>')
   depth+=1
  elif c=='»':
   if depth==0:return False
   depth-=1
  elif depth==0:x.append(c)
 if depth:return False
 t=' '.join(''.join(x).split())
 return bool(re.fullmatch(r'по архивному плану переподготовки идпо <label> за 2015\s*[-–—]\s*2017 годы совмещались ли по календарным периодам программы <label> и <label>\? укажи границы пересечения и объясни, можно ли (?:из этого утверждать конфликт часов конкретных занятий|установить конфликт часов занятий)\.',t))
def strict_schema(r):
 return (type(r)==dict and set(r)=={'status','answer','sources','proof'} and type(r['status']) is str and r['status'] in {'answer','insufficient','clarify'} and type(r['answer']) is str and bool(r['answer'].strip()) and type(r['sources']) is list and all(type(x) is str for x in r['sources']) and type(r['proof']) is list and all(type(x) is dict and set(x)=={'id','quote'} and type(x['id']) is str and type(x['quote']) is str for x in r['proof']))
class V9Candidate:
 def __init__(self,root='.'):
  self.root=Path(root).resolve()
  if self.root!=Path.cwd().resolve():raise ValueError('Run from existing owner workspace root')
  verify(self.root)
  # Package modules may be adjacent; verified owner dependencies retain exact paths.
  for p in ('experiments/v8_integrated','experiments/verified_rows','experiments/team_train44','experiments/group_normalization','experiments/train_pass'):
   sys.path.insert(0,str(self.root/p))
  from pipeline import Integrated
  from rows import corpus,segments
  from guarded_deterministic import GuardedDeterministic
  import typed_route as typed
  import credential_guard as cg
  from v7_group_adapter import ScopeGate,scope_rank,grounded_group_records
  from lexical_augment import group_keys
  self.Integrated=Integrated;self.typed=typed;self.cg=cg;self.group_keys=group_keys;self.scope_rank=scope_rank;self.group_records=grounded_group_records
  self.s,self.h,d=corpus();self.guard=GuardedDeterministic(self.s,self.h,d,segments);self._base=None;self._safe=None
  self.gate=ScopeGate(self.root/'experiments/group_normalization/v5_approved.group.sqlite')
  if self.gate.metadata.get('scope')!='approved_8222' or self.gate.metadata.get('rows')!='8222':raise RuntimeError('Wrong group scope')
 @property
 def base(self):
  if self._base is None:self._base=self.Integrated()
  return self._base
 @property
 def safe(self):
  if self._safe is None:
   # Fresh object only, no mutation of frozen V8 artifacts or original index.
   self._safe=self.Integrated();self.guard.patch_index(self._safe.idx,self._safe.gr)
  return self._safe
 def _anchored(self,e,spans):
  if len(e)!=len(spans) or not e or not self.guard.check_spans(spans) or self.cg.blocked_labels(e):return None
  out=[]
  for x,p in zip(e,spans):
   if x['text']!=p['text'] and ' '.join(x['text'].split())!=' '.join(p['text'].split()):return None
   sid=p.get('source_id',p.get('sid'));m=self.s[sid]
   if self.cg.risks(m['url']) or self.cg.risks(x.get('document','')) or self.cg.risks(x.get('source_path','')):return None
   out.append(dict(id=x['id'],source_id=sid,revision='sha256:'+m['exact_full_source_sha256'],url=m['url'],start=p['start'],end=p['end'],text=p['text'],sha256=H(p['text'])))
  if len({x['id'] for x in out})!=len(out):return None
  return out
 def _direct(self,route,result,evidence,spans):
  anchors=self._anchored(evidence,spans)
  if anchors is None or not strict_schema(result) or self.cg.risks(result['answer']):return None
  # Ensure every deterministic quote is literal raw and corresponds to its exact source span.
  if set(result['sources'])!={x['id'] for x in anchors} or len(result['sources'])!=len(set(result['sources'])) or {x['id'] for x in result['proof']}!=set(result['sources']):return None
  by={x['id']:x for x in anchors}
  if any(p['quote']!=by[p['id']]['text'] for p in result['proof']):return None
  return dict(mode='direct',route=route,result=result,evidence=evidence,provenance=anchors)
 def _typed_direct(self,q,r):
  spans=[]
  for x,p in zip(r['evidence'],r['provenance']):
   v=self.typed.av[p['span_id']]
   if H(x['text'])!=v['span_sha256'] or x['text']!=v['text']:return None
   sid=p['source_id'];spans.append(dict(source_id=sid,revision='sha256:'+self.s[sid]['exact_full_source_sha256'],start=p['original_start'],end=p['original_end'],text=x['text']))
  a=r['answer'];kind=r['route'];t=self.typed.N(q)
  if kind=='catalog':
   if a[0]=='duration_budget':ans=f'Срок: {a[1]}; бюджетных мест: {a[2]}.'
   elif a[0]=='counts':ans=f'Бюджетных мест: {a[1]}; платных: {a[2]}.'
   else:
    delta=a[3];leader='Бюджетных больше' if delta>0 else 'Платных больше' if delta<0 else 'Количество мест одинаково'
    ans=f'Бюджетных мест: {a[1]}; платных: {a[2]}. '+(f'{leader} на {abs(delta)}.' if delta else leader+'.')
   ans+=' Это архивная карточка, а не актуальные квоты.'
  elif kind=='employment':
   prof=re.findall(r'«([^»]+)»',q)
   if len(prof)!=2:return None
   _,g1,e1,g2,e2,sg1,sg2=a;pick=lambda s:prof[0] if s>0 else prof[1] if s<0 else 'равенство'
   ans=f'«{prof[0]}»: {e1} из {g1}; «{prof[1]}»: {e2} из {g2}. По числу трудоустроенных: {pick(sg1)}. По доле: {e1}/{g1} и {e2}/{g2}; {pick(sg2)}. '+('Результаты сравнений совпадают.' if sg1==sg2 else 'Результаты сравнений различаются.')
  else:
   _,c1,b1,p1,c2,b2,p2,sg=a
   # Literal raw rows also show individual budget operands, not only total.
   r1=r['evidence'][-2]['text'].strip().splitlines();r2=r['evidence'][-1]['text'].strip().splitlines()
   if len(r1)!=10 or len(r2)!=10:return None
   x,y=map(int,r1[6:9]),map(int,r2[6:9]);x=list(x);y=list(y)
   if sum(x)!=b1 or sum(y)!=b2:return None
   ans=f'{c1}-й курс: бюджет {b1} ({"+".join(map(str,x))}), платных {p1}. {c2}-й курс: бюджет {b2} ({"+".join(map(str,y))}), платных {p2}. '+(f'Больший бюджетный резерв у {c1 if sg>0 else c2}-го курса.' if sg else 'По бюджету курсы равны.')+' Архивные сведения о вакансиях не гарантируют перевод.'
  res=dict(status='answer',answer=ans,sources=[x['id'] for x in r['evidence']],proof=r['proof'])
  return self._direct('typed_'+kind,res,r['evidence'],spans)
 def select(self,q,v=None):
  # Never send suspected credential values in query text to a model.
  if set(self.cg.risks(q)) & {'secret_assignment','private_key','url_userinfo','bearer'}:return refusal('unsafe_query')
  det=self.guard.route(q);typed=self.typed.route(q)
  if det and det['status']=='exact_calendar_intersection' and not calendar_scope_complete(q):det=None
  # Competing exact routes are ambiguous. No deterministic answer.
  if bool(det)+bool(typed)==1:
   out=self._direct(det['status'],det['result'],det['evidence'],det['evidence']) if det else self._typed_direct(q,typed)
   if out:return out
  # Group route only exact known key; never broad lexical variants.
  if self.group_keys(q,self.gate.prefixes):
   # Scope from pre-quarantined index; no unapproved rows before rank/pack.
   import search5
   i=self.safe.idx
   if v is None:return refusal('group_vector_missing')
   sim=v@i.mat.T;rank=i.lanes(q,sim,'full',i.lexical(q),depth=60)['rrf']
   rr,missing=self.scope_rank(i,self.gate,q,rank,'full')
   rec=self.group_records(i,self.gate,q,rr,blocks=4,cap=5500)
   if missing or not rec:return refusal('group_missing_or_unpacked','clarify')
   ev=[dict(id=x['label'],document=x['title'],source_path=x['source'].split('/')[-1][:115],text=x['text']) for x in rec]
   spans=[dict(sid=search5.sid(x['uid']),start=x['begin'],end=x['end'],text=x['text']) for x in rec]
   anchors=self._anchored(ev,spans)
   if anchors is None:return refusal('group_unsafe_evidence')
   p=dict(question=q,evidence=ev,rules_not_evidence=[dict(id=x['id'],procedure=x['procedure']) for x in self.safe.rules.search(q,k=2)])
   return dict(mode='model',route='group_exact',prompt=ENC(p),evidence=ev,provenance=anchors)
  if v is None:return refusal('query_vector_missing')
  # Frozen V8 selection only in owner-process memory. Never dispatch or log it
  # until exact source spans and credential risks are checked. Safe prompt bytes
  # stay intact. For unsafe candidates rebuild using pre-quarantined rank/pack.
  for obj,tag in [(self.base,'v8_byte_preserved')]:
   _,p,pr=obj.retrieve(q,v);anchors=self._anchored(p['evidence'],pr['candidate'])
   if anchors:return dict(mode='model',route=tag,prompt=ENC(p),evidence=p['evidence'],provenance=anchors)
  _,p,pr=self.safe.retrieve(q,v);anchors=self._anchored(p['evidence'],pr['candidate'])
  if anchors:return dict(mode='model',route='v8_guarded_repack',prompt=ENC(p),evidence=p['evidence'],provenance=anchors)
  return refusal('v8_unsafe_unrecoverable')
 def resolve(self,selected,model_result=None,finish='stop'):
  if selected['mode']=='direct':return selected['result']
  if selected['mode']!='model' or finish!='stop' or not strict_schema(model_result) or self.cg.risks(model_result['answer']):return refusal('invalid_model_result')['result']
  r=copy.deepcopy(model_result);by={x['id']:x for x in selected['provenance']}
  if r['status']!='answer':
   return r if not r['sources'] and not r['proof'] and r['answer'].strip().casefold() not in {'insufficient','clarify','answer'} else refusal('nonanswer_contract')['result']
  if not r['sources'] or len(r['sources'])!=len(set(r['sources'])) or set(r['sources'])-set(by) or {x['id'] for x in r['proof']}!=set(r['sources']):return refusal('source_contract')['result']
  for p in r['proof']:
   if self.cg.risks(p['quote']):return refusal('unsafe_model_quote')['result']
   a=literal_alignment(by[p['id']]['text'],p['quote'])
   if a is None:return refusal('nonliteral_or_ambiguous_proof')['result']
   # Mechanical raw quote alignment, never rewrite the model's answer.
   p['quote']=a[2]
  return r
 def answer(self,q,v=None,completion=None):
  selected=self.select(q,v)
  if selected['mode']=='direct':return selected['result'],selected
  if completion is None:return None,selected
  raw=completion(selected['prompt'])
  if type(raw)==tuple:raw,finish=raw
  else:finish='stop'
  return self.resolve(selected,raw,finish),selected

