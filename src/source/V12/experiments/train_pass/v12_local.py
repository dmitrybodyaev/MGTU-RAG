#!/usr/bin/env python3
"""Local-only V12 experimental runner. No network except fixed loopback Ollama.
Run with Python -X utf8. No automatic download, training, cloud or deployment.
"""
import argparse,datetime as dt,hashlib,json,math,os,pathlib,re,shutil,sqlite3,sys,time,types,urllib.request
ROOT=pathlib.Path(__file__).resolve().parents[2]
FILES=ROOT/'V12_CODE_FILE_MANIFEST.json'
DATA=ROOT/'V12_DATA_MANIFEST.json'
CONF=ROOT/'V12_LOCAL_CONFIG.json'
SCHEMA={'type':'object','properties':{'status':{'type':'string','enum':['answer','insufficient','clarify']},'answer':{'type':'string'},'sources':{'type':'array','items':{'type':'string'}},'proof':{'type':'array','items':{'type':'object','properties':{'id':{'type':'string'},'quote':{'type':'string'}},'required':['id','quote'],'additionalProperties':False}}},'required':['status','answer','sources','proof'],'additionalProperties':False}
SCHEMA_SHA='f41d838f568bed8b34ef6b58dd5efb423784311a859d34e57b93237c823321ad'
MODEL_SHA='03b74727a860a56338e042c4420bb3f04b2fec5734175f4cb9fa853daf52b7e8'
GIGA_SHA='aefcdd69f5b5e6f27188d27fe471eba90df2168ec7653ddde8b2d16de35f69ae'
SYSTEM_SHA='79397339969fba5a05307b72e983cb91d2111eddb4eb34d1c78293c859c167cb'
QUERY_INSTRUCTION='Retrieve official university passages that directly support an answer to a student question.'
def canon(x):return json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':'))
def sha(x):return hashlib.sha256(x if isinstance(x,bytes) else x.encode()).hexdigest()
def file_sha(p):
 h=hashlib.sha256()
 with p.open('rb') as f:
  for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
 return h.hexdigest()
def need(ok,msg):
 if not ok:raise RuntimeError(msg)
def read(p):return json.loads(p.read_bytes())
def code_check():
 m=read(FILES);need(m['scope']=='owner_code_only_no_data','Invalid code manifest')
 for n,h in m['files'].items():
  p=ROOT/n;need(p.is_file() and file_sha(p)==h,'Missing or changed code: '+n)
 need(sha(canon(SCHEMA))==SCHEMA_SHA,'Schema mismatch')
 cfg=read(CONF)
 need(cfg['status']=='experimental_opt_in' and cfg['snapshot_date']=='2026-12-27' and cfg['generation']=={'num_ctx':6144,'num_predict':460,'temperature':0,'seed':42,'think':False,'stream':False,'keep_alive':0},'Pinned generation config changed')
 need(cfg['model_sha256']==MODEL_SHA and cfg['giga_sha256']==GIGA_SHA and cfg['system_prompt_sha256']==SYSTEM_SHA and cfg['decoding_schema_sha256']==SCHEMA_SHA,'Model/config pin mismatch')
 need(not any(cfg['dynamic_experiments'].values()),'Unverified dynamic experiments must remain OFF')
 need(cfg.get('local_acl')=='credential_quarantine_before_rank_and_in_memory_fts','Unsafe ACL configuration')
 return cfg
def check_data():
 m=read(DATA);missing=[];bad=[]
 for n,x in m['files'].items():
  p=ROOT/n
  if not p.is_file():missing.append(n)
  elif p.stat().st_size!=x['size'] or file_sha(p)!=x['sha256']:bad.append(n)
 if missing or bad:raise RuntimeError('Owner corpus/index missing or changed; no inference.\nMissing: '+'\n'.join(missing)+'\nWrong SHA: '+'\n'.join(bad))
 return m
def stage_data(src):
 src=pathlib.Path(src).resolve();need(src.is_dir(),'Provide an extracted owner data directory, not a URL')
 m=read(DATA)
 for n,x in m['files'].items():
  dst=ROOT/n
  if dst.is_file():
   need(file_sha(dst)==x['sha256'],'Refusing to overwrite changed file: '+n);continue
  # Exact relative path first; otherwise find exact basename+size+hash.
  candidates=[src/n] if (src/n).is_file() else list(src.rglob(pathlib.Path(n).name))
  matches=[p for p in candidates if p.is_file() and p.stat().st_size==x['size'] and file_sha(p)==x['sha256']]
  need(len(matches)==1,'Owner artifact missing/ambiguous: '+n)
  dst.parent.mkdir(parents=True,exist_ok=True);tmp=dst.with_suffix(dst.suffix+'.stage-part')
  need(not tmp.exists(),'Previous interrupted staging file: '+str(tmp))
  try:
   with matches[0].open('rb') as a,tmp.open('xb') as b:shutil.copyfileobj(a,b)
   need(file_sha(tmp)==x['sha256'],'Copy hash mismatch')
   os.replace(tmp,dst)
  finally:
   if tmp.exists():tmp.unlink()
 check_data()
def strict_shape(r):
 return isinstance(r,dict) and set(r)=={'status','answer','sources','proof'} and isinstance(r['status'],str) and r['status'] in {'answer','insufficient','clarify'} and isinstance(r['answer'],str) and bool(r['answer'].strip()) and isinstance(r['sources'],list) and all(isinstance(s,str) for s in r['sources']) and isinstance(r['proof'],list) and all(isinstance(p,dict) and set(p)=={'id','quote'} and all(isinstance(x,str) for x in p.values()) for p in r['proof'])
def decode_reply(r):
 need(not r.get('remote_model') and not r.get('remote_host'),'Remote model response forbidden')
 m=r.get('message');need(isinstance(m,dict) and not m.get('thinking'),'Unexpected thinking output')
 need(r.get('done') is True and r.get('done_reason')=='stop','Model did not finish normally')
 raw=m.get('content','');need(isinstance(raw,str) and not re.search(r'</?think>',raw,re.I),'Thinking markup or invalid response')
 a=json.loads(raw);need(strict_shape(a),'Invalid strict JSON schema')
 need(isinstance(r.get('prompt_eval_count'),int) and r['prompt_eval_count']+460<=6144,'Context accounting unavailable/overflow')
 return a
class NoRedirect(urllib.request.HTTPRedirectHandler):
 def redirect_request(self,*args,**kw):raise RuntimeError('HTTP redirect denied')
OPENER=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect())
def api(route,body=None,timeout=240):
 need(route in ('/api/tags','/api/show','/api/embed','/api/chat'),'Unexpected API route')
 u='http://127.0.0.1:11434'+route
 req=urllib.request.Request(u,data=canon(body).encode() if body is not None else None,headers={'Content-Type':'application/json'})
 with OPENER.open(req,timeout=timeout) as f:return json.load(f)
def local_tag(tag):
 need(re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.:/-]{1,120}',tag) and 'cloud' not in tag.casefold(),'Only explicit local Ollama tag allowed')
 x=[r for r in api('/api/tags',timeout=12).get('models',[]) if tag in (r.get('name'),r.get('model'))]
 need(len(x)==1,'Missing local model tag (no automatic pull): '+tag);r=x[0]
 need(not r.get('remote_host') and not r.get('remote_model') and r.get('size',0)>0 and re.fullmatch(r'(?:sha256:)?[0-9a-f]{64}',r.get('digest','')),'Not verified local model: '+tag)
 return r['digest']
def attest(tag,gguf_sha):
 digest=local_tag(tag);show=api('/api/show',{'model':tag},timeout=30)
 need(not show.get('remote_model') and not show.get('remote_host'),'Cloud model prohibited')
 m=re.search(r'(?im)^FROM\s+([^\r\n]+)',show.get('modelfile',''))
 need(m is not None,'Cannot attest local GGUF FROM path')
 val=m[1].strip().strip('"');need(not val.startswith(('\\\\','//','http:','https:')),'Remote FROM rejected')
 blob=pathlib.Path(val)
 need(blob.is_absolute() and blob.is_file(),'GGUF blob inaccessible; explicit local Ollama data required')
 need(file_sha(blob)==gguf_sha,'Wrong exact model GGUF SHA: '+tag)
 need(local_tag(tag)==digest,'Model changed during attestation')
 return digest
class OllamaPinned:
 def __init__(self,qwen,giga,system):
  self.qwen=qwen;self.giga=giga;self.system=system
  self.md=attest(qwen,MODEL_SHA);self.ed=attest(giga,GIGA_SHA)
  self.smoke()
 def request(self,system,user):
  return {'model':self.qwen,'messages':[{'role':'system','content':system},{'role':'user','content':user}],'stream':False,'think':False,'format':SCHEMA,'options':{'num_ctx':6144,'num_predict':460,'temperature':0,'seed':42},'keep_alive':0}
 def generate(self,prompt,system=None):
  need(local_tag(self.qwen)==self.md,'Qwen tag changed')
  r=api('/api/chat',self.request(system or self.system,prompt))
  need(local_tag(self.qwen)==self.md,'Qwen tag changed during generation')
  return decode_reply(r),dict(prompt_tokens=r.get('prompt_eval_count'),output_tokens=r.get('eval_count'),generation_seconds=(r.get('total_duration') or 0)/1e9,thinking_requested=False,thinking_observed=False)
 def smoke(self):
  nonce='MGTU_V12_LOCAL_SCHEMA_SMOKE'
  a,_=self.generate('Return exactly this JSON: '+canon({'status':'clarify','answer':nonce,'sources':[],'proof':[]}),system='Return exactly the requested JSON object, no reasoning.')
  need(a=={'status':'clarify','answer':nonce,'sources':[],'proof':[]},'Ollama no-thinking/schema smoke failed')
 def embed(self,q):
  import numpy as np
  need(local_tag(self.giga)==self.ed,'Giga tag changed')
  r=api('/api/embed',{'model':self.giga,'input':['Instruct: '+QUERY_INSTRUCTION+'\nQuery: '+q],'truncate':False,'options':{'num_ctx':2048},'keep_alive':0})
  need(not r.get('remote_model') and not r.get('remote_host') and local_tag(self.giga)==self.ed,'Remote or changed embedder')
  a=np.asarray(r.get('embeddings'),dtype='<f4')
  need(a.shape==(1,1024) and np.all(np.isfinite(a)) and np.allclose(np.linalg.norm(a,axis=1),1,atol=.005),'Wrong embedding dimension or norm')
  return a[0]
def guard_local_index(owner,integrated,already_guarded=False):
 # Local deployment safety seam only. Original frozen V8–V12 source
 # modules and verified data bytes remain untouched. Quarantine before
 # dense/BM25 ranking, and never write quarantined tokens into a new FTS.
 import search5
 idx=integrated.idx
 if not already_guarded:owner.guard.patch_index(idx,integrated.gr)
 admitted=frozenset(int(i) for i in idx.sets['full']);blocked={idx.byid[u] for u in owner.guard.blocked}
 need(not admitted&blocked and all(not blocked.intersection(map(int,inds)) for inds in idx.sets.values()),'Credential quarantine not retained in retrieval lanes')
 # Raw vectors remain only in the pinned owner data file; the in-memory
 # matrix cannot evaluate a potentially sensitive original vector.
 for i in blocked:idx.mat[i].fill(0)
 need(all(not idx.mat[i].any() for i in blocked),'Quarantined vector retained in active in-memory matrix')
 if idx.fts is not None:idx.fts.close();idx.fts=None
 def lexical(self,q):
  if self.fts is None:
   db=sqlite3.connect(':memory:')
   db.execute("CREATE VIRTUAL TABLE f USING fts5(title,exact,body,norm,content='',tokenize='unicode61')")
   db.executemany("INSERT INTO f(rowid,title,exact,body,norm) VALUES(?,?,?,?,?)",((i+1,self.rows[i]['location'],' '.join(search5.v4.codes(self.rows[i]['text']+' '+self.rows[i]['location'])),self.rows[i]['text'],search5.v4.normalized(self.rows[i]['text']+' '+self.rows[i]['location'])) for i in sorted(admitted)))
   db.commit()
   need(db.execute('SELECT count(*) FROM f').fetchone()[0]==len(admitted),'Guarded FTS row count mismatch')
   need(all(db.execute('SELECT count(*) FROM f WHERE rowid=?',(i+1,)).fetchone()[0]==0 for i in blocked),'Quarantined row entered FTS')
   self.fts=db
  match=search5.v4.quoted_expr(search5.v4.qterms(q))
  if not match:return []
  result=[r[0]-1 for r in self.fts.execute('SELECT rowid FROM f WHERE f MATCH ? ORDER BY bm25(f,3.8,12,1,0.75),rowid',(match,))]
  need(all(i in admitted for i in result),'Credential quarantine retrieval violation')
  return result
 idx.lexical=types.MethodType(lexical,idx)
 return admitted
def guard_typed_sidecar(candidate):
 # An approved historical view is not automatically in the current exact
 # owner corpus. Admit each typed span only if original coordinates and
 # raw text agree and the V11 allowed UID union covers the whole span.
 v=candidate.v;t=v.typed;cov=candidate.v11.coverage
 def span_ok(s):
  return v.guard.check_spans([s]) and any(lo<=s['start']<s['end']<=hi for lo,hi in cov.get(s['source_id'],()))
 original=len(t.av);allow={}
 for k,a in t.av.items():
  sid=a['source_id'];lo,hi=map(int,k.split('@')[1].split(':'))
  if sid not in v.s:continue
  s=dict(source_id=sid,revision='sha256:'+v.s[sid]['exact_full_source_sha256'],start=lo,end=hi,text=a['text'])
  if span_ok(s):allow[k]=a
 t.av=allow;t.cats=[x for x in t.cats if x[0] in allow];t.emp=[x for x in t.emp if x[0] in allow];t.tr=[x for x in t.tr if x[0] in allow]
 t.headers={sid:k for sid,k in t.headers.items() if k in allow};t.dates={sid:x for sid,x in t.dates.items() if x[1] in allow}
 # Preserve original duplicate/missing-header decisions; never reconstruct
 # a route from a rejected row. Also remove unsafe deterministic operands.
 dpo0,den0=len(v.guard.dpo),len(v.guard.denom)
 def dpo_ok(r):
  return all(span_ok(dict(source_id=r['source_id'],revision=r['revision'],start=a,end=b,text=t0)) for a,b,t0 in ((r['offset'],r['stop'],r['quote']),(r['header_offset'],r['header_stop'],r['header'])))
 def den_ok(r):
  return all(span_ok(dict(source_id=r['source_id'],revision=r['revision'],start=a,end=b,text=t0)) for a,b,t0 in (r['row'],r['header'],r['snapshot']))
 v.guard.dpo=[r for r in v.guard.dpo if dpo_ok(r)];v.guard.denom=[r for r in v.guard.denom if den_ok(r)]
 return dict(typed_original=original,typed_admitted=len(allow),typed_rejected=original-len(allow),calendar_admitted=len(v.guard.dpo),calendar_original=dpo0,denominator_admitted=len(v.guard.denom),denominator_original=den0)
def init_candidate(cfg,need_index=True):
 # Pinned code imports contain relative paths; run from immutable package root.
 os.chdir(ROOT);sys.path.insert(0,str(ROOT/'experiments/train_pass'))
 # Original pinned verified_rows.route uses file:<Path>. On Windows, use
 # explicit SQLite URI path encoding to preserve exact same read-only DB.
 if os.name=='nt':
  sys.path.insert(0,str(ROOT/'experiments/verified_rows'))
  import route
  def connect(db=None):
   path=pathlib.Path(db or route.OUT/'verified_rows.owner.sqlite').resolve()
   c=sqlite3.connect(path.as_uri()+'?mode=ro',uri=True);c.row_factory=sqlite3.Row;return c
  route.connect=connect
 from v12_candidate import V12Candidate
 z=V12Candidate(as_of=dt.date.fromisoformat(cfg['snapshot_date']))
 z.local_typed_receipt=guard_typed_sidecar(z)
 if need_index:
  need(z.v.base.idx.mat.shape==(8222,1024),'Wrong verified vector index')
  base=guard_local_index(z.v,z.v.base);safe=guard_local_index(z.v,z.v.safe,already_guarded=True)
  need(base==safe and len(base)==8222-len(z.v.guard.blocked),'Guarded index scope mismatch')
 return z
def smoke():
 import numpy as np
 c=sqlite3.connect(':memory:');c.execute('CREATE VIRTUAL TABLE f USING fts5(body)');c.execute('INSERT INTO f VALUES (?)',('тест',));need(c.execute('SELECT count(*) FROM f WHERE f MATCH ?',('тест',)).fetchone()[0]==1,'FTS5 missing');c.close()
 import v12_candidate
 a={'status':'clarify','answer':'fixture','sources':[],'proof':[]};r={'done':True,'done_reason':'stop','message':{'content':canon(a)},'prompt_eval_count':10};need(decode_reply(r)==a,'Local decoding canary')
 for key,val in [('done_reason','length'),('message',{'content':'<think>bad</think>'}),('message',{'content':canon(a),'thinking':'bad'}),('message',{'content':'{}'})]:
  try:decode_reply(dict(r,**{key:val}))
  except (RuntimeError,ValueError,TypeError,json.JSONDecodeError):pass
  else:raise RuntimeError('Invalid reply canary accepted: '+key)
 need(np.isfinite(np.array([1.0],dtype=np.float32)).all(),'NumPy canary')
 print('OFFLINE_SMOKE_OK: code hashes, NumPy, FTS5, strict JSON/no thinking rejection; no model, corpus or network.')
def acl_smoke(z):
 # Offline adversarial test: use each original quarantined vector solely as
 # a synthetic query, never expose original vector/credential text. Active
 # matrices contain zero for those rows; all ranking lanes must exclude them.
 import numpy as np
 v=z.v;blocked=set(v.guard.blocked);db=ROOT/'v7_ab_inbound/MGTU_V5/giga-480m-f5951d00f69f.sqlite'
 c=sqlite3.connect(db.resolve().as_uri()+'?mode=ro&immutable=1',uri=True)
 stress={u:np.frombuffer(c.execute('SELECT v FROM vectors WHERE uid=?',(u,)).fetchone()[0],dtype='<f4').copy() for u in blocked};c.close()
 need(not blocked&set(z.v11.allowed),'Group route still admits quarantined UID')
 tested=0
 for obj in (v.base,v.safe):
  idx=obj.idx;bi={idx.byid[u] for u in blocked};lex=idx.lexical('локальная проверка целостности')
  need(not bi.intersection(lex) and not bi.intersection(idx.sets['full']),'Blocked row in lexical/dense scope')
  for u,query in stress.items():
   i=idx.byid[u];need(not idx.mat[i].any(),'Raw blocked vector active')
   lanes=idx.lanes('локальная проверка целостности',query@idx.mat.T,'full',lex,depth=len(idx.rows))
   need(all(not bi.intersection(x) for x in lanes.values()),'Blocked row in stress ranking')
   c=v.h[u];s=dict(source_id=c['source_id'],revision='sha256:'+v.s[c['source_id']]['exact_full_source_sha256'],start=c['start'],end=c['end'],text=idx.rows[i]['text'])
   need(not v.guard.check_spans([s]),'Blocked original proof accepted');tested+=1
  need(not bi.intersection({j for arr in obj.gr.by.values() for j in arr}),'Blocked row in group retriever')
  need(all(idx.fts.execute('SELECT count(*) FROM f WHERE rowid=?',(i+1,)).fetchone()[0]==0 for i in bi),'Blocked row in FTS')
  need(idx.fts.execute('SELECT count(*) FROM f').fetchone()[0]==len(idx.sets['full']),'FTS admitted row mismatch')
 for k,a in v.typed.av.items():
  lo,hi=map(int,k.split('@')[1].split(':'));sid=a['source_id'];s=dict(source_id=sid,revision='sha256:'+v.s[sid]['exact_full_source_sha256'],start=lo,end=hi,text=a['text'])
  need(v.guard.check_spans([s]) and any(lo0<=lo<hi<=hi0 for lo0,hi0 in z.v11.coverage.get(sid,())),'Typed sidecar span outside exact scope')
 print('ACL_SMOKE_OK',dict(quarantined=len(blocked),admitted=len(v.base.idx.sets['full']),stress_rankings=tested,typed=z.local_typed_receipt),'no model called; no quarantined text or vectors printed')
def output(z,sel,q,adapter):
 started=time.perf_counter();meta={}
 if sel.get('mode')=='direct':res=z.resolve(sel);kind='deterministic_direct'
 else:
  if adapter is None:res={'status':'insufficient','answer':'Локальная модель не подключена.','sources':[],'proof':[]};kind='no_model'
  else:
   try:raw,meta=adapter.generate(sel['prompt']);res=z.resolve(sel,raw,'stop');kind='local_qwen_9b'
   except (RuntimeError,ValueError,OSError,json.JSONDecodeError):res={'status':'insufficient','answer':'Локальная модель не вернула проверяемый ответ; повторите запрос.','sources':[],'proof':[]};kind='local_qwen_rejected'
 by={p['id']:p for p in sel.get('provenance',[])}
 citations=[dict(id=p['id'],url=by[p['id']]['url'],source_id=by[p['id']]['source_id'],revision=by[p['id']]['revision'],quote=p['quote']) for p in res['proof'] if p['id'] in by]
 return dict(status=res['status'],answer=res['answer'],citations=citations,route=sel.get('route'),execution=kind,completion_wall_seconds=round(time.perf_counter()-started,3),**meta,note='Проверена механическая привязка дословной цитаты; смысловая полнота не гарантируется.')
def main():
 ap=argparse.ArgumentParser(description='Owner local experimental V12, no cloud or automatic model downloads.')
 ap.add_argument('--smoke',action='store_true');ap.add_argument('--check-data',action='store_true');ap.add_argument('--stage-data');ap.add_argument('--init',action='store_true');ap.add_argument('--acl-smoke',action='store_true');ap.add_argument('--experimental-v12',action='store_true');ap.add_argument('--query');ap.add_argument('--interactive',action='store_true');ap.add_argument('--qwen-tag');ap.add_argument('--giga-tag');ap.add_argument('--json',action='store_true');a=ap.parse_args()
 need(sys.flags.utf8_mode==1 or os.name!='nt','Run Windows Python with -X utf8')
 os.chdir(ROOT);sys.path.insert(0,str(ROOT/'experiments/train_pass'));cfg=code_check()
 if a.smoke:smoke();return
 if a.stage_data:stage_data(a.stage_data);print('OWNER_DATA_STAGED_AND_HASH_VERIFIED');return
 if a.check_data:check_data();print('OWNER_DATA_HASH_VERIFIED');return
 if a.init:
  check_data();z=init_candidate(cfg);z.v.base.idx.lexical('локальная проверка целостности');z.v.safe.idx.lexical('локальная проверка целостности');print('LOCAL_V12_INDEX_INIT_OK 8222 x 1024; admitted',len(z.v.base.idx.sets['full']),'quarantined',len(z.v.guard.blocked),'guarded in-memory FTS; typed',z.local_typed_receipt,'no model called');return
 if a.acl_smoke:check_data();acl_smoke(init_candidate(cfg));return
 need(a.experimental_v12 and (a.query or a.interactive),'V12 is experimental; use --smoke, --check-data, --init, or explicit --experimental-v12 --interactive')
 check_data();z=init_candidate(cfg);system=(ROOT/'diag40/source_group/system_prompt.txt').read_bytes();need(sha(system)==SYSTEM_SHA,'System prompt hash mismatch')
 adapter=OllamaPinned(a.qwen_tag or cfg['ollama_qwen_tag'],a.giga_tag or cfg['ollama_giga_tag'],system.decode('utf-8'))
 def answer(q):
  q=q.strip()
  if not q:return
  t=time.perf_counter()
  # Reject suspected unsafe query before it is sent to the local embedder.
  if set(z.v.cg.risks(q)) & {'secret_assignment','private_key','url_userinfo','bearer'}:
   from v9_candidate import refusal
   sel=refusal('unsafe_query')
  else:
   sel=z.select(q,adapter.embed(q))
  search_s=round(time.perf_counter()-t,3);r=output(z,sel,q,adapter);r['search_and_embedding_seconds']=search_s
  if a.json:print(json.dumps(r,ensure_ascii=False,indent=2))
  else:
   print(r['answer'])
   for c in r['citations']:print('Источник:',c['url'],'\nЦитата:',c['quote'])
   print('Маршрут:',r['route'],'Поиск:',search_s,'с; ответ:',r['completion_wall_seconds'],'с')
 if a.query:answer(a.query)
 else:
  while True:
   try:q=input('\nВопрос (пусто — выход): ').strip()
   except EOFError:break
   if not q:break
   answer(q)
if __name__=='__main__':
 try:main()
 except (RuntimeError,OSError,ValueError,KeyError,ImportError) as e:
  print('STOP: '+str(e),file=sys.stderr);raise SystemExit(2)
