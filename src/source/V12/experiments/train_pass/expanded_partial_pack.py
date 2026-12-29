"""Explicit owner-pinned committed-vector checkpoint, never the default core.

No active DB inspection or checkpoint creation here. Caller supplies trusted
owner receipt SHA out-of-band. Missing target rows are not represented in
the dense matrix; the sanitized lexical projection still covers all rows.
"""
import hashlib,json,pathlib,re,sqlite3

DB='GIGA480_FULL_SAFE_EXTENSION_OWNER.sqlite'
RECEIPT='PACKAGE_RECEIPT.owner.json'
TARGET=55373
NON_TARGET_CONTRACT_SHA='b53edd12e7ffa69ea5e66fe8e9512f807e2873c1674234edc4e290079b2b43cb'
RUN='d2467bbb198ce9c4705d6621eceebda753b88c1c107d239dc2a4257056698f32'
COORD='89a24886cd8c86b9b20d6e583e2ffb1d025038c851de8420651a47045b717f06'
PROJ='dfba01d58dded3bfaa07404c2d4eaf8536c4a85c2dcbb0c8edaa9c0b7b6e11d6'

def req(v,m):
 if not v:raise RuntimeError(m)

def sha(b):return hashlib.sha256(b).hexdigest()

def sha_file(p):
 h=hashlib.sha256()
 with p.open('rb') as f:
  for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
 return h.hexdigest()

def canonical(x):return json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode('utf-8')

def issha(x):return isinstance(x,str) and re.fullmatch('[a-f0-9]{64}',x) is not None

def validate_partial_receipt(r):
 req(r.get('schema')=='portable_guarded_vector_checkpoint_v1' and r.get('scope')=='owner_local_only_no_reshare' and r.get('target_scope')=='full_safe' and r.get('partial_scope') is True and r.get('all_rows_encoded') is False and r.get('entire_guarded_corpus') is False and r.get('raw_source_bytes_in_archive') is False and r.get('integrity_verified') is True,'Partial receipt scope mismatch')
 req(r.get('target_rows')==TARGET and r.get('projection_receipt_sha256')==PROJ,'Partial target/projection mismatch')
 n,s,m=(r.get(k) for k in ('actual_vector_rows','skipped','remaining_unprocessed'))
 req(all(type(x)==int for x in (n,s,m)) and 0<n<TARGET and 0<=s<TARGET and 0<=m<TARGET and n+s+m==TARGET and r.get('missing_vector_rows')==TARGET-n and r.get('target_accounted') is (m==0),'Invalid committed/skipped/remaining counts')
 c=r['contract'];req(c.get('target_scope')=='full_safe' and c.get('target_rows')==TARGET and c.get('target_new_rows')+c.get('safe_old_rows')==TARGET and c.get('target_sha256')==COORD,'Partial full target contract mismatch')
 req(sha(canonical({k:v for k,v in c.items() if not k.startswith('target_')}))==NON_TARGET_CONTRACT_SHA,'Partial original model/source contract changed')
 req(sha(canonical(c))==r.get('run_id')==RUN,'Partial target contract/run mismatch')
 req(issha(r.get('package_files_sha256',{}).get(DB)) and r.get('vector_db_sha256')==r['package_files_sha256'][DB] and issha(r.get('vector_manifest_sha256')),'Missing exact partial vector file/manifest SHA')
 return n,s,m

def verify_partial_pack(directory,expected_receipt_sha):
 p=pathlib.Path(directory).resolve();rp=p/RECEIPT;db=p/DB
 req(issha(expected_receipt_sha) and rp.is_file() and sha_file(rp)==expected_receipt_sha,'Untrusted/missing partial receipt SHA')
 r=json.loads(rp.read_bytes());validate_partial_receipt(r)
 req(db.is_file() and sha_file(db)==r['package_files_sha256'][DB],'Missing or changed committed vector snapshot')
 for suffix in ('-wal','-shm','-journal'):
  x=pathlib.Path(str(db)+suffix);req(not x.exists() or x.stat().st_size==0,'Active or unclean partial DB sidecar; closed owner snapshot required')
 return db,rp

def load_partial_giga(giga_cls,db,router,receipt_path):
 r=json.loads(pathlib.Path(receipt_path).read_bytes());n,s,m=validate_partial_receipt(r)
 # ProjectionGiga verifies every target coordinate against the exact sanitized
 # ACL (raw SHA/offset/revision/source), checks full coordinate manifest, and
 # every committed row's actual finite normalized vector bytes/hash/dimension.
 g=giga_cls(db,router,vector_receipt_path=receipt_path,allow_partial=True)
 cov=g.coverage
 req(cov['rows']==n and cov['target']==cov['guarded_total']==TARGET and cov['target_scope']=='full_safe' and cov['target_complete'] is (m==0) and cov['skipped']==s and cov['partial_corpus'] is True,'Partial loaded coverage mismatch')
 req(len(g.ids)==n==len(set(g.ids)) and g.mat.shape==(n,1024) and set(g.ids)<=set(router.allow),'Partial dense matrix contains missing or unadmitted UID')
 d=sqlite3.connect(pathlib.Path(db).resolve().as_uri()+'?mode=ro',uri=True)
 try:
  h=hashlib.sha256();seen=[]
  req(d.execute('SELECT count(*) FROM timing').fetchone()[0]==n,'Partial timing manifest count mismatch')
  for u,hs,dim,vs,origin in d.execute('SELECT v.uid,v.h,v.dim,v.vector_sha256,t.origin FROM vectors v JOIN timing t ON t.uid=v.uid ORDER BY v.uid'):
   req(u in router.allow and origin in {'old_safe_vector','benchmark','seed_extension','local_cpu_q8_giga480'},'Partial vector origin/UID mismatch')
   h.update(canonical([u,hs,router.coords[u]['text_sha256'],dim,vs,origin])+b'\n');seen.append(u)
  req(seen==g.ids and h.hexdigest()==r['vector_manifest_sha256'],'Partial vector manifest mismatch')
 finally:d.close()
 cov.update(partial_snapshot=True,remaining=m,target_accounted=(m==0),committed_rows=n,lexical_rows=TARGET,receipt_sha256=sha_file(pathlib.Path(receipt_path)),all_rows_encoded=False)
 return g

def partial_smoke():
 """Tiny artificial DB only, no owner corpus/model. Test production loader."""
 import sqlite3,tempfile,types,sys,numpy as np
 global TARGET,NON_TARGET_CONTRACT_SHA,RUN,COORD
 p0=pathlib.Path(__file__).resolve().parents[1]/'source_level_local'
 if str(p0) not in sys.path:sys.path.insert(0,str(p0))
 from projection_runtime import ProjectionGiga
 from hybrid_join import H,J,PRIORITY,MODEL_SHA,BIN_SHA
 saved=TARGET,NON_TARGET_CONTRACT_SHA,RUN,COORD;TARGET=3
 def must_reject(fn):
  try:fn()
  except (RuntimeError,ValueError,TypeError,KeyError,OSError):return
  raise RuntimeError('Partial smoke unexpectedly accepted invalid data')
 try:
  keys=('base_db_sha256','supp_db_sha256','base_allowlist_sha256','guard_sha256','guard_delta_sha256','supp_allow_sha256','supp_provenance_sha256')
  orig={k:sha(k.encode()) for k in keys};co={}
  for i in range(3):
   u='fixture-'+str(i*10);co[u]=dict(uid=u,source_id='fixture-source',h=sha(('c'+u).encode()),text_sha256=sha(('t'+u).encode()),start=i*10,end=i*10+5,chars=5,revision=None,db='base',category='ADMIN_NORM')
  allow={u:[z['h'],z['text_sha256'],z['source_id']] for u,z in co.items()};router=types.SimpleNamespace(allow=allow,coords=co,receipt={'original_hashes':orig})
  order=sorted(co,key=lambda u:(PRIORITY[co[u]['category']],H('giga-extension-owner-v1:'+u)))
  c=dict(**orig,schema='guarded-owner-local-giga-extension-v1',scope='owner_local_only_no_reshare',model_sha256=MODEL_SHA,cpu_server_sha256=BIN_SHA,dim=1024,format='float32-le-normalized',pooling='mean',quantization='Q8_0',context_tokens=2048,truncate=False,document_prefix='',query_instruction='fixture',target_scope='full_safe',target_rows=3,target_new_rows=2,safe_old_rows=1,target_sha256=H(J([(u,co[u]) for u in order])))
  NON_TARGET_CONTRACT_SHA=sha(canonical({k:v for k,v in c.items() if not k.startswith('target_')}));RUN=sha(canonical(c));COORD=c['target_sha256'];v=np.zeros(1024,dtype='<f4');v[0]=1;blob=v.tobytes()
  with tempfile.TemporaryDirectory() as td:
   p=pathlib.Path(td);db=p/DB;rp=p/RECEIPT
   with sqlite3.connect(db) as d:
    d.executescript('CREATE TABLE contract(k INTEGER PRIMARY KEY,meta TEXT);CREATE TABLE coordinates(uid TEXT PRIMARY KEY,meta TEXT);CREATE TABLE vectors(uid TEXT PRIMARY KEY,h TEXT,dim INTEGER,v BLOB,vector_sha256 TEXT);CREATE TABLE skipped(uid TEXT PRIMARY KEY,reason TEXT);CREATE TABLE timing(uid TEXT PRIMARY KEY,seconds REAL,tokens INTEGER,origin TEXT);')
    d.execute('INSERT INTO contract VALUES(1,?)',(J(c),));d.executemany('INSERT INTO coordinates VALUES(?,?)',[(u,J(z)) for u,z in co.items()]);u0='fixture-0';d.execute('INSERT INTO vectors VALUES(?,?,?,?,?)',(u0,co[u0]['h'],1024,blob,sha(blob)));d.execute('INSERT INTO skipped VALUES(?,?)',('fixture-10','token_limit_no_truncation'));d.execute('INSERT INTO timing VALUES(?,?,?,?)',(u0,0,1,'seed_extension'))
   manifest=sha(canonical([u0,co[u0]['h'],co[u0]['text_sha256'],1024,sha(blob),'seed_extension'])+b'\n')
   r=dict(schema='portable_guarded_vector_checkpoint_v1',scope='owner_local_only_no_reshare',target_scope='full_safe',partial_scope=True,all_rows_encoded=False,entire_guarded_corpus=False,raw_source_bytes_in_archive=False,integrity_verified=True,target_rows=3,projection_receipt_sha256=PROJ,actual_vector_rows=1,skipped=1,remaining_unprocessed=1,missing_vector_rows=2,target_accounted=False,contract=c,run_id=RUN,vector_manifest_sha256=manifest)
   def write_receipt():
    r['vector_db_sha256']=sha_file(db);r['package_files_sha256']={DB:r['vector_db_sha256']};rp.write_bytes(canonical(r));return sha_file(rp)
   pin=write_receipt();b,rp2=verify_partial_pack(p,pin);g=load_partial_giga(ProjectionGiga,b,router,rp2)
   req(g.ids==['fixture-0'] and g.coverage['remaining']==1 and g.mat.shape==(1,1024),'Partial dense matrix must contain committed vector only')
   must_reject(lambda:verify_partial_pack(p,'0'*64));must_reject(lambda:verify_partial_pack(p/'missing',pin))
   r['remaining_unprocessed']=0;pin=write_receipt();must_reject(lambda:verify_partial_pack(p,pin))
   # Terminal-but-not-all-encoded snapshot: two explicit skips, zero pending.
   with sqlite3.connect(db) as d:d.execute('INSERT INTO skipped VALUES (?,?)',('fixture-20','token_limit_no_truncation'))
   r.update(skipped=2,target_accounted=True);pin=write_receipt();b,rp2=verify_partial_pack(p,pin);g=load_partial_giga(ProjectionGiga,b,router,rp2)
   req(g.coverage['target_complete'] and g.coverage['target_accounted'] and g.coverage['remaining']==0 and g.coverage['partial_corpus'] and g.coverage['all_rows_encoded'] is False and g.coverage['skipped']==2,'Accounted snapshot must not claim all rows encoded')
   r['target_accounted']=False;pin=write_receipt();must_reject(lambda:verify_partial_pack(p,pin))
   with sqlite3.connect(db) as d:d.execute('DELETE FROM skipped WHERE uid=?',('fixture-20',))
   r.update(skipped=1,remaining_unprocessed=1,target_accounted=False)
   r['partial_scope']=False;pin=write_receipt();must_reject(lambda:verify_partial_pack(p,pin));r['partial_scope']=True
   r['vector_manifest_sha256']='0'*64;pin=write_receipt();b,rp2=verify_partial_pack(p,pin);must_reject(lambda:load_partial_giga(ProjectionGiga,b,router,rp2));r['vector_manifest_sha256']=manifest
   pin=write_receipt();(p/(DB+'-wal')).write_bytes(b'x');must_reject(lambda:verify_partial_pack(p,pin));(p/(DB+'-wal')).unlink()
   # Excluded vector with exact receipt hash still fails actual UID guard.
   with sqlite3.connect(db) as d:d.execute('INSERT INTO vectors VALUES(?,?,?,?,?)',('quarantine-30',co[u0]['h'],1024,blob,sha(blob)))
   pin=write_receipt();b,rp2=verify_partial_pack(p,pin);must_reject(lambda:load_partial_giga(ProjectionGiga,b,router,rp2))
   # Restore valid data, change the committed blob after receipt is pinned.
   with sqlite3.connect(db) as d:d.execute('DELETE FROM vectors WHERE uid=?',('quarantine-30',))
   pin=write_receipt()
   with sqlite3.connect(db) as d:d.execute('UPDATE vectors SET v=? WHERE uid=?',(b'0'*4096,u0))
   must_reject(lambda:verify_partial_pack(p,pin));pin=write_receipt();b,rp2=verify_partial_pack(p,pin);must_reject(lambda:load_partial_giga(ProjectionGiga,b,router,rp2))
 finally:TARGET,NON_TARGET_CONTRACT_SHA,RUN,COORD=saved
 print('PARTIAL_PACK_SMOKE_OK; one vector only; missing/skip/quarantine/tamper/scope/pin/WAL rejected; artificial DB')
