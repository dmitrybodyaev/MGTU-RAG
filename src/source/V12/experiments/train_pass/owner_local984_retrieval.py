"""Cloud-owner-local query-only retrieval diagnostic for 984 frozen questions.
No gold imported, no model calls, no network. Output contains metadata only.
"""
import argparse,collections,concurrent.futures as cf,hashlib,json,os,sqlite3,sys,time
from pathlib import Path
os.environ.update(OPENBLAS_NUM_THREADS='1',OMP_NUM_THREADS='1',MKL_NUM_THREADS='1')
R=Path(__file__).resolve().parents[2];P=R/'experiments/train_pass';L=R/'experiments/local_train548';S=R/'experiments/local_recovered409';C=R/'experiments/local_catalog27'
sys.path.insert(0,str(L))
import mgtu_search_v3 as v3
from credential_guard import local_lexical_guard,blocked_labels
from guarded_local_delta import apply_delta
J=lambda x:json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':'))
H=lambda x:hashlib.sha256(x if isinstance(x,bytes) else x.encode()).hexdigest()
def fh(p):
    h=hashlib.sha256()
    with Path(p).open('rb') as f:
        for b in iter(lambda:f.read(2**20),b''):h.update(b)
    return h.hexdigest()
def readj(p):
    with Path(p).open(encoding='utf-8') as f:return [json.loads(x) for x in f if x.strip()]
def memory_available_mib():
    try:
        for line in Path('/proc/meminfo').read_text().splitlines():
            if line.startswith('MemAvailable:'):return int(line.split()[1])//1024
    except OSError:pass
    return None
BASE=R/'team5_restore/local_mgtu_search_mvp/smoke/full_public_v3test.sqlite'
def get_questions():
    rows=[];receipts={}
    for folder,n in [(L,548),(S,409),(C,27)]:
        receipt=json.loads((folder/'corpus_receipt.json').read_text())
        assert receipt['scope']=='owner_local_only_no_reshare'
        qf=folder/'questions.jsonl';assert fh(qf)==receipt['question_file_sha256']
        q=readj(qf);assert len(q)==len({r['id'] for r in q})==n
        assert all(set(r)=={'id','q'} and type(r['id']) is str and type(r['q']) is str and r['q'].strip() for r in q)
        rows.extend(dict(id=r['id'],q=r['q'],cohort=folder.name) for r in q);receipts[folder.name]=receipt['question_file_sha256']
    assert len(rows)==len({r['id'] for r in rows})==984
    # Deterministic interleave, so early partial progress is not just one cohort.
    rows.sort(key=lambda r:H('owner984-retrieval-v1:'+r['id']))
    return rows,receipts
def attach_acl(db,allow,meta):
    c=v3.connect(db);assert v3.dbmeta(c)==meta
    c.execute('PRAGMA temp_store=MEMORY');c.execute('CREATE TEMP TABLE allowed(uid TEXT PRIMARY KEY,canonical_sha TEXT NOT NULL)')
    c.executemany('INSERT INTO allowed VALUES (?,?)',((k,v[0]) for k,v in allow.items()))
    assert c.execute('SELECT count(*) FROM allowed JOIN chunks USING(uid) WHERE h=canonical_sha').fetchone()[0]==len(allow)
    return c
def fts_candidates(c,match,k,query_years=(),metadata_only=False):
    if not match:return []
    base='SELECT chunks.*,bm25(fts,3.8,12.0,1.0,0.75) score FROM fts JOIN chunks ON chunks.id=fts.rowid JOIN allowed ON allowed.uid=chunks.uid AND allowed.canonical_sha=chunks.h WHERE fts MATCH ?';params=[match]
    if metadata_only and query_years:base+=' AND ('+' OR '.join('(instr(chunks.source,?)>0 OR instr(chunks.location,?)>0)' for _ in query_years)+')';params.extend(y for y in query_years for _ in range(2))
    return c.execute(base+' ORDER BY score LIMIT ?',params+[k]).fetchall()
_base=_supp=_allow=None
def init_worker():
    global _base,_supp,_allow
    meta=json.loads((L/'corpus_receipt.json').read_text());allowfile=L/'allowlist.owner.jsonl'
    assert fh(allowfile)==meta['allowlist_sha256'];a={r[0]:r[1:] for r in readj(allowfile)};assert len(a)==55031
    _base=attach_acl(BASE,a,meta['dbmeta'])
    a,gr=apply_delta(_base,a,allowfile,P/'credential_guard_delta.owner.json',P/'credential_guard.py');assert gr['allowed_after']==54994
    rc=json.loads((S/'supplement_receipt.json').read_text());assert rc['scope']=='owner_local_only_no_reshare'
    sf=S/'supplement.owner.sqlite';sl=S/'supplement_allowlist.owner.jsonl';sp=S/'supplement_provenance.owner.jsonl'
    assert fh(sf)==rc['db_sha256'] and fh(sl)==rc['allow_sha256'] and fh(sp)==rc['provenance_sha256']
    sa={r[0]:r[1:] for r in readj(sl)};assert len(sa)==395 and not set(sa)&set(a)
    _supp=attach_acl(sf,sa,rc['meta'])
    bad=local_lexical_guard(_supp,sa);assert len(bad)==16
    _supp.executemany('DELETE FROM temp.allowed WHERE uid=?',((u,) for u in bad));sa={u:r for u,r in sa.items() if u not in bad};assert len(sa)==379
    _allow={**a,**sa};v3.fts_candidates=fts_candidates
def retrieval(r):
    """Only receives the query and public metadata. No evaluation answer/anchor argument."""
    m=memory_available_mib()
    if m is not None and m<1024:raise MemoryError('Cloud memory guard activated')
    t=time.monotonic();q=r['q'];t0=time.monotonic()
    b=v3.lexical(_base,q,60);bt=time.monotonic()-t0;t1=time.monotonic()
    s=v3.lexical(_supp,q,60);st=time.monotonic()-t1;rank=collections.Counter();records={}
    for lane in (b,s):
        for i,x in enumerate(lane,1):
            u=x['uid'];assert u in _allow and x['h']==_allow[u][0] and H(x['text'])==_allow[u][1]
            rank[u]+=1/(60+i);records[u]=x
    order=sorted(rank,key=lambda u:(-rank[u],u))[:60]
    evidence=v3.excerpts([records[u] for u in order[:40]],q,4,5500)
    spans=[]
    for e in evidence:
        u=e['id'];x=records[u];a,b=e['local_start'],e['local_end'];quote=e['quote'];off=int(u.rsplit('-',1)[1])
        assert x['text'][a:b]==quote and u in _allow
        spans.append(dict(uid=u,source_id=_allow[u][2],local_start=a,local_end=b,start=off+a,end=off+b,quote_sha256=H(quote),quote_chars=len(quote),text=quote))
    bad=blocked_labels(spans)
    final=[{k:v for k,v in x.items() if k!='text'} for i,x in enumerate(spans) if i not in bad]
    return dict(id=r['id'],cohort=r['cohort'],question_sha256=H(q),ranked_uids=order,packed=final,credential_blocks_dropped=len(bad),base_s=round(bt,4),supplement_s=round(st,4),search_s=round(time.monotonic()-t,4),corpus='full_local_acl_plus_supplement_rrf_lexical_only',qwen_called=False)

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--out',required=True,type=Path);ap.add_argument('--workers',type=int,default=3);ap.add_argument('--limit',type=int,default=0);args=ap.parse_args()
    assert 1<=args.workers<=4 and args.limit>=0
    try:os.nice(10)
    except OSError:pass
    qs,q_shas=get_questions()
    config=dict(scope='owner_cloud_local_cpu_only_no_reshare',method='v3_strict_lexical_60+60_RRF60_top40_pack4_5500',question_sha256=q_shas,base_db_sha256=fh(BASE),base_allowlist_sha256=fh(L/'allowlist.owner.jsonl'),guard_delta_sha256=fh(P/'credential_guard_delta.owner.json'),guard_sha256=fh(P/'credential_guard.py'),supplement_db_sha256=fh(S/'supplement.owner.sqlite'),supplement_allowlist_sha256=fh(S/'supplement_allowlist.owner.jsonl'),supplement_provenance_sha256=fh(S/'supplement_provenance.owner.jsonl'),search_engine_sha256=fh(L/'mgtu_search_v3.py'),runner_sha256=fh(__file__),dense=False,qwen=False,base_allowed=54994,supplement_allowed=379,expected=984)
    runid=H(J(config));args.out.parent.mkdir(parents=True,exist_ok=True)
    out=sqlite3.connect(args.out,timeout=60);out.executescript('CREATE TABLE IF NOT EXISTS runs(runid TEXT PRIMARY KEY,config TEXT);CREATE TABLE IF NOT EXISTS rows(runid TEXT,id TEXT,record TEXT,record_sha256 TEXT,PRIMARY KEY(runid,id));')
    out.execute('INSERT OR IGNORE INTO runs VALUES (?,?)',(runid,J(config)));out.commit()
    expect={q['id']:q for q in qs};done=set()
    for uid,data,digest in out.execute('SELECT id,record,record_sha256 FROM rows WHERE runid=?',(runid,)):
        r=json.loads(data);assert H(data)==digest and uid in expect and r['id']==uid and r['question_sha256']==H(expect[uid]['q']) and not r['qwen_called'];done.add(uid)
    todo=[q for q in qs if q['id'] not in done];todo=todo[:args.limit] if args.limit else todo
    m=memory_available_mib();assert m is None or m>=2048
    print('runid',runid,'pid',os.getpid(),'resume',len(done),'remaining requested',len(todo),'workers',args.workers,'available_mib',m,flush=True)
    t=time.monotonic();n=0
    pool=cf.ProcessPoolExecutor(max_workers=args.workers,initializer=init_worker);pending=set();it=iter(todo)
    def queue_one():
        q=next(it,None)
        if q is not None:pending.add(pool.submit(retrieval,q))
    try:
        for _ in range(args.workers*2):queue_one()
        while pending:
            ready,pending=cf.wait(pending,return_when=cf.FIRST_COMPLETED)
            for f in ready:
                r=f.result();d=J(r);out.execute('INSERT INTO rows VALUES (?,?,?,?)',(runid,r['id'],d,H(d)));out.commit();n+=1
                if n==1 or n%20==0:print('done',len(done)+n,'/984','elapsed_s',round(time.monotonic()-t,1),'mean_wall_s',round((time.monotonic()-t)/n,3),'available_mib',memory_available_mib(),flush=True)
                queue_one()
    except BaseException as e:
        for f in pending:f.cancel()
        print('stopped',type(e).__name__,'checkpoint_rows',len(done)+n,flush=True)
        raise
    finally:pool.shutdown(wait=True,cancel_futures=True)
    total=out.execute('SELECT count(*) FROM rows WHERE runid=?',(runid,)).fetchone()[0];assert total==len(done)+n
    print('complete',total,'/984','elapsed_s',round(time.monotonic()-t,1),'runid',runid,flush=True);out.close()

if __name__=='__main__':main()
