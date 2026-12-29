"""Opt-in projected hybrid evidence adapter over frozen V12/V13 guard-first.
No Qwen/model calls in this module. Direct/group/typed routes stay upstream.
Expanded base proofs bind original snapshot + raw chunk SHA/offset, NOT a
full source revision where unavailable. No runtime gold or query IDs.
"""
import json,pathlib,sys,hashlib,time,collections
from v9_candidate import ENC,H,strict_schema,literal_alignment,refusal
from credential_guard import blocked_labels,risks
ROOT=pathlib.Path(__file__).resolve().parents[2]
MANIFEST=ROOT/'V12_EXPANDED_DATA_MANIFEST.json'
PROJ_RECEIPT_SHA='dfba01d58dded3bfaa07404c2d4eaf8536c4a85c2dcbb0c8edaa9c0b7b6e11d6'
CORE_RECEIPT_SHA='1778fa6d9f921112ba5ffe8baf6aa835cae9f76018e3315296aa25a35a6ba964'
CORE_DB_SHA='d163c5cbcc674175e4100167952edd0b6634cd577f7f1d765a326fe5d97c7642'
# Only ordinary V8 lexical/dense evidence is eligible for experimental
# replacement; existing typed or special scope routes are preserved exactly.
ORDINARY={'v8_byte_preserved','v8_guarded_repack','v8_common_filtered'}
def file_sha(p):
 h=hashlib.sha256()
 with pathlib.Path(p).open('rb') as f:
  for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
 return h.hexdigest()
def ck(v,m):
 if not v:raise RuntimeError(m)
def verify_expanded_inputs(projection,core,*,partial_receipt_sha=None):
 p=pathlib.Path(projection).resolve();c=pathlib.Path(core).resolve();manifest=json.loads(MANIFEST.read_bytes())
 for folder,key in ((p,'projection_files'),) if partial_receipt_sha is not None else ((p,'projection_files'),(c,'core_files')):
  for n,m in manifest[key].items():
   f=folder/n;ck(f.is_file() and f.stat().st_size==m['size'] and file_sha(f)==m['sha256'],'Missing/changed exact expanded dependency: '+n)
 ck(file_sha(p/'PROJECTION_RECEIPT.owner.json')==PROJ_RECEIPT_SHA,'Expanded projection receipt pin mismatch')
 if partial_receipt_sha is None:
  ck(file_sha(c/'PACKAGE_RECEIPT.owner.json')==CORE_RECEIPT_SHA and file_sha(c/'GIGA480_CORE_SUPP_EXTENSION_OWNER.sqlite')==CORE_DB_SHA,'Expanded core receipt pin mismatch')
 else:
  from expanded_partial_pack import verify_partial_pack
  verify_partial_pack(c,partial_receipt_sha)
 return p,c
def projection_api():
 path=str(ROOT/'experiments/source_level_local')
 if path not in sys.path:sys.path.insert(0,path)
 from projection_runtime import ProjectionRouter,ProjectionGiga,retrieve
 from hybrid_join import query_contract
 return ProjectionRouter,ProjectionGiga,retrieve,query_contract
class ExpandedHybrid:
 def __init__(self,upstream,projection,core,*,live=False,partial_receipt_sha=None):
  # Upstream object is V12 guard-first or V13 wrapping it.
  self.upstream=upstream;self.live=bool(live)
  if self.live:
   v12=getattr(upstream,'v12',upstream)
   ck(getattr(v12,'local_typed_receipt',None),'Live hybrid requires V12 guard-first local loader')
  p,c=verify_expanded_inputs(projection,core,partial_receipt_sha=partial_receipt_sha)
  Router,Giga,self.retrieve,self.query_contract=projection_api()
  self.router=Router(p)
  if partial_receipt_sha is None:
   self.giga=Giga(c/'GIGA480_CORE_SUPP_EXTENSION_OWNER.sqlite',self.router,vector_receipt_path=c/'PACKAGE_RECEIPT.owner.json')
   ck(self.giga.coverage['rows']==13788 and self.giga.coverage['target_complete'] and self.giga.coverage['skipped']==0 and self.giga.coverage['guarded_total']==55373,'Core extension must be completed exact snapshot')
  else:
   from expanded_partial_pack import verify_partial_pack,load_partial_giga
   db,receipt=verify_partial_pack(c,partial_receipt_sha)
   self.giga=load_partial_giga(Giga,db,self.router,receipt)
 def _old(self,q,v):
  return self.upstream.select(q,v)
 def _preserve(self,z,reason,detail=None):
  return dict(kind='upstream',selection=z,reason=reason,detail=detail,fts_statistics_changed=False)
 def _rank_identity(self,r,span):
  # Reconfirm projected source chunk, hash, and exact substring before
  # rendering or accepting a quote. Original full revision None is explicit.
  uid=span['uid'];d=self.router.chunk(uid);c=self.router.coords[uid];a,b=span['local_start'],span['local_end']
  ck(0<=a<b<=len(d['text']) and d['text'][a:b]==span['text'] and H(span['text'])==span['quote_sha256'],'Expanded span exact proof mismatch')
  ck(c['source_id']==span['source_id'] and c['start']+a==span['start'] and c['start']+b==span['end'],'Expanded source coordinate mismatch')
  ck(d['source']==span['source_url'] and d['location']==span['location'] and c['revision']==span['source_revision'],'Expanded source metadata changed')
  ck(not risks(d['text']) and not risks(d['source']+' '+d['location']),'Expanded source risk')
  return dict(id=r['id'],uid=uid,source_id=c['source_id'],source_url=d['source'],location=d['location'],source_revision=c['revision'],source_revision_status='exact_full_revision' if c['revision'] else 'bound_original_snapshot_and_raw_chunk_sha_only',source_original_db_sha256=self.router.receipt['original_hashes']['supp_db_sha256' if c['db']=='supplement' else 'base_db_sha256'],db=c['db'],raw_chunk_sha256=c['text_sha256'],canonical_chunk_sha256=c['h'],start=span['start'],end=span['end'],local_start=a,local_end=b,text=span['text'],quote_sha256=span['quote_sha256'])
 def _packet(self,q,old,retrieved):
  ev=[];pr=[];identities=collections.defaultdict(set)
  ck(retrieved['status']=='retrieved' and 1<=len(retrieved['evidence'])<=4,'No expanded verified evidence')
  for i,s in enumerate(retrieved['evidence'],1):
   label='S'+str(i);r=self._rank_identity(dict(id=label),s);pr.append(r)
   identities[r['source_id']].add((r['db'],r['source_revision'],r['source_original_db_sha256']))
   # Title/path metadata not treated as quote; explicit snapshot limitation.
   title=r['location'][:160]
   if r['source_revision'] is None:title+=' [локальный снимок; полная ревизия не установлена]'
   ev.append(dict(id=label,document=title,source_path=r['source_url'].split('/')[-1][:115],text=r['text']))
  # Do not silently mix same-source snapshots across base/supplement.
  ck(all(len(ids)==1 for ids in identities.values()),'Competing source revisions in one expanded packet')
  ck(not blocked_labels(pr) and not blocked_labels(ev),'Expanded combined source guard')
  oldp=json.loads(old['prompt']);ck(oldp['question']==q and set(oldp)=={'question','evidence','rules_not_evidence'},'Upstream prompt contract mismatch')
  ck(sum(len(x['document'])+len(x['source_path'])+len(x['text'])+70 for x in ev)<=5500,'Expanded evidence budget exceeded')
  p=dict(question=q,evidence=ev,rules_not_evidence=oldp['rules_not_evidence'])
  return dict(mode='projection_model',route='expanded_hybrid_experimental',prompt=ENC(p),evidence=ev,provenance=pr)
 def select(self,q,blob,receipt,*,calibrated=None):
  if set(risks(q))&{'secret_assignment','private_key','url_userinfo','bearer'}:return self._preserve(refusal('unsafe_query'),'unsafe_query')
  if calibrated is None:
   # Exact original Linux query receipt only, not a forged local CPU hash.
   v=self.query_contract(q,blob,receipt,self.giga.contract);dense=self.giga
   if self.live:raise RuntimeError('Live expanded hybrid requires actually calibrated local encoder')
  else:
   v=calibrated.verify(q,blob,receipt);dense=calibrated.dense_view(self.giga)
  old=self._old(q,v)
  if old.get('mode')!='model' or old.get('route') not in ORDINARY:return self._preserve(old,'existing_upstream_direct_or_typed_route')
  # If previously known or expanded-only group syntax is found, the
  # experimental corpus cannot replace existing exact-group logic.
  if self.upstream.v11._keys(q):return self._preserve(old,'existing_exact_group_route')
  t=time.monotonic()
  try:
   r=self.retrieve(self.router,q,dense=dense,blob=blob,query_receipt=receipt,include_text=True)
   if r['status']!='retrieved':return self._preserve(old,'projection_'+r['status'])
   p=self._packet(q,old,r)
  except (RuntimeError,ValueError,TypeError,KeyError,AssertionError) as e:
   # No projection text or raw exception returned; preserve exact baseline.
   return self._preserve(old,'projection_binding_failed',type(e).__name__)
  return dict(kind='expanded',selection=p,fallback=old,reason='experimental_hybrid',coverage=r['dense_coverage'],ranked_count=len(r['ranked_uids']),fts_statistics_changed=True,projection_search_seconds=round(time.monotonic()-t,3))
 def _verify_selection(self,sel):
  ck(sel['mode']=='projection_model' and sel['route']=='expanded_hybrid_experimental','Wrong expanded selection')
  ev=sel['evidence'];pr=sel['provenance'];p=json.loads(sel['prompt'])
  ck(len(ev)==len(pr) and 1<=len(ev)<=4 and p['evidence']==ev and set(p)=={'question','evidence','rules_not_evidence'},'Expanded prompt/evidence mismatch')
  ck(len({x['id'] for x in pr})==len(pr),'Duplicate expanded source label')
  identities=collections.defaultdict(set)
  for e,x in zip(ev,pr):
   d=self.router.chunk(x['uid']);c=self.router.coords[x['uid']];a,b=x['local_start'],x['local_end']
   ck(0<=a<b<=len(d['text']) and e['id']==x['id'] and e['text']==x['text'] and d['text'][a:b]==x['text'] and H(x['text'])==x['quote_sha256'],'Expanded source proof changed')
   ck(c['source_id']==x['source_id'] and c['revision']==x['source_revision'] and c['text_sha256']==x['raw_chunk_sha256'] and c['h']==x['canonical_chunk_sha256'] and (c['start']+a,c['start']+b)==(x['start'],x['end']) and d['source']==x['source_url'] and d['location']==x['location'],'Expanded proof coordinate/metadata changed')
   origin=self.router.receipt['original_hashes']['supp_db_sha256' if c['db']=='supplement' else 'base_db_sha256'];status='exact_full_revision' if c['revision'] else 'bound_original_snapshot_and_raw_chunk_sha_only'
   title=d['location'][:160]+(' [локальный снимок; полная ревизия не установлена]' if c['revision'] is None else '')
   ck(x['db']==c['db'] and x['source_original_db_sha256']==origin and x['source_revision_status']==status and e['document']==title and e['source_path']==d['source'].split('/')[-1][:115],'Expanded snapshot/title metadata changed')
   identities[x['source_id']].add((c['db'],c['revision'],origin))
  ck(all(len(ids)==1 for ids in identities.values()),'Competing expanded snapshot revisions')
  ck(not blocked_labels(pr) and not blocked_labels(ev),'Expanded selected proof risk')
  return {x['id']:x for x in pr}
 def resolve(self,wrapped,model_result=None,finish='stop'):
  if wrapped['kind']=='upstream':return self.upstream.resolve(wrapped['selection'],model_result,finish),[]
  try:
   by=self._verify_selection(wrapped['selection']);r=model_result
   ck(finish=='stop' and strict_schema(r) and not risks(r['answer']),'Invalid expanded model result')
   if r['status']!='answer':
    ck(not r['sources'] and not r['proof'],'Nonanswer citation contract')
    return r,[]
   ck(r['sources'] and len(r['sources'])==len(set(r['sources'])) and set(r['sources'])<=set(by) and {x['id'] for x in r['proof']}==set(r['sources']),'Expanded model source contract')
   proof=[];citations=[]
   for p in r['proof']:
    x=by[p['id']];a=literal_alignment(x['text'],p['quote'])
    ck(a is not None and not risks(p['quote']),'Expanded quote not unique literal raw')
    lo,hi,tx=a;proof.append(dict(id=p['id'],quote=tx));citations.append({k:x[k] for k in ('id','uid','source_id','source_url','location','source_revision','source_revision_status','source_original_db_sha256','raw_chunk_sha256','canonical_chunk_sha256','db')}|dict(start=x['start']+lo,end=x['start']+hi,quote=tx,quote_sha256=H(tx)))
   ck(not blocked_labels(citations and [dict(text=x['quote'],source_id=x['source_id']) for x in citations]),'Combined expanded citation risk')
   return {**r,'proof':proof},citations
  except (RuntimeError,ValueError,TypeError,KeyError,AssertionError):
   return refusal('expanded_result_unverified')['result'],[]
