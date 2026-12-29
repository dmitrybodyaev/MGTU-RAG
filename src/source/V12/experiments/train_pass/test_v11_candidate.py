#!/usr/bin/env python3
"""Owner-only existing diagnostic packets + actual table rows, no generation."""
import collections,copy,json,pathlib,sys,zipfile,hashlib,time
P=pathlib.Path(__file__).parent;R=P.parents[1]
sys.path[:0]=[str(P),str(R/'experiments/group_schedule')]
from v9_candidate import V9Candidate,ENC,H
from v10_candidate import V10Candidate
from v11_candidate import V11Candidate
from test_group_schedule import common,load_case
from group_schedule import table_rows,contains

def load_packets(zpath,prpath):
 p=json.loads(prpath.read_text())['rows']; by={x['id']:x for x in p}; out={}
 with zipfile.ZipFile(zpath) as z:
  rc=json.loads(z.read('receipt.json'))
  for arm in ('baseline','candidate'):
   raw=z.read(arm+'.jsonl');assert H(raw)==rc[arm+'_sha256']
   for r in map(json.loads,raw.decode().splitlines()):
    p=by[r['id']]; assert H(r['user_prompt'])==r['context_id'];q=json.loads(r['user_prompt']);assert q['question']==r['question']
    route=p['old_route'] if arm=='baseline' else p['new_route'];
    out.setdefault(r['id'],{})[arm]=dict(mode='model',route=route,prompt=r['user_prompt'],evidence=q['evidence'],provenance=p[arm])
 return out

def adapt(z,q,route=None,indices=None):
 p=json.loads(z['prompt']); ev=copy.deepcopy(z['evidence']);pr=copy.deepcopy(z['provenance'])
 if indices is not None:ev=[ev[i] for i in indices];pr=[pr[i] for i in indices]
 p.update(question=q,evidence=ev)
 return dict(mode='model',route=route or z['route'],prompt=ENC(p),evidence=ev,provenance=pr)

def same_base(x,b):return x['mode']=='model' and x['evidence'][:len(b['evidence'])]==b['evidence'] and x['provenance'][:len(b['provenance'])]==b['provenance'] and json.loads(x['prompt'])['rules_not_evidence']==json.loads(b['prompt'])['rules_not_evidence']

def main():
 t=time.perf_counter();v=V9Candidate();v10=V10Candidate(v);v11=V11Candidate(v10);print('constructed')
 g3=load_packets(P/'MGTU_G3_NATURAL18_AB_OWNER_PRIVATE.zip',P/'g3_natural18_provenance.owner.json');gcnt=collections.Counter()
 for k,z in g3.items():
  b=z['baseline'];q=json.loads(b['prompt'])['question'];assert not v11._keys(q)
  old=v10.upgrade(q,b);new=v11.upgrade(q,b);gcnt['same']+=old==new;gcnt['total']+=1;gcnt['old_'+old['route']]+=1;gcnt['new_'+new['route']]+=1
 print('G3',dict(gcnt));assert gcnt['same']==18
 allowed=common(v);v10=V10Candidate(v,{v.h[u]['source_id'] for u in allowed});v11=V11Candidate(v10,allowed)
 allb=load_packets(P/'broad40_pair_inputs.owner.zip',P/'broad40_provenance.owner.json');g,prov,z=load_case();q=g['question'];out=v11.upgrade(q,z['candidate'],z['baseline']);d=v11.select(q,None)
 assert out==d and out['mode']=='direct' and out['route']=='group_schedule_deterministic' and v11._safe(out,True) and len(out['provenance'])==2
 assert all(any(contains(x,dict(a,text=a['quote'])) for x in out['provenance']) for a in g['evidence_sets'][0])
 assert out['typed_fields']['exam_date'] in out['result']['answer'] and all(x in out['result']['answer'] for x in out['typed_fields']['defense_dates'])
 print('Broad40 changed group direct exact, both proof anchors')
 gc=collections.Counter()
 for uid,r in allb.items():
  if uid=='BROAD40-025':continue
  b=r['baseline'];qq=json.loads(b['prompt'])['question'];wanted=v11._keys(qq)
  if not wanted:
   old=v10.upgrade(qq,b);new=v11.upgrade(qq,b);gc['non_group_same']+=old==new;gc['non_group_total']+=1
  else:
   # Use the frozen candidate only where it was an actual model packet.
   # For missing-control metadata, runtime sidecar checks bounded scope.
   new=v11.upgrade(qq,r['candidate'],b)
   gc['groups']+=1;gc['bounded_missing']+=new['route']=='v11_group_missing_bounded';gc['group_model_preserved']+=same_base(new,b)
   assert new['mode']!='model' or same_base(new,b) or new['mode']=='direct'
 print('Broad40 other replay',dict(gc));assert gc['non_group_same']==gc['non_group_total']
 # Six exact actual GIA rows × spelling variants, not old Broad40 case.
 target=v11._keys(q);sid=out['provenance'][0]['source_id'];variants=collections.Counter();chosen=[]
 for start,_,raw,rev in v.guard.safe_segments[sid]:
  for row in table_rows(sid,'sha256:'+rev,v.s[sid]['title'],start,raw):
   if row['group'] in target or row['group'] not in v11._keys(row['group_display']):continue
   qs=f'В летнем расписании ГИА 2026 для группы {row["group_display"]} когда госэкзамен?'
   a=v11.select(qs,None)
   if a.get('route')!='group_schedule_deterministic':continue
   for alias in (row['group_display'],row['group_display'].casefold().replace('-',' '),row['group_display'].replace('-','‑')):
    x=v11.select(qs.replace(row['group_display'],alias),None);assert x==a;variants['direct_alias_equal']+=1
   chosen.append(row)
   if len(chosen)==6:break
  if len(chosen)==6:break
 print('new GIA spelling aliases',dict(variants));assert len(chosen)==6
 # Non-schema group: preserve complete incumbent evidence, append only when
 # current packet lacks group and room permits. All snippets are real and safe;
 # changed natural question strings are diagnostic, not model results.
 row=chosen[0];display=row['group_display'];orig=out['typed_fields']
 oldq='Какие сведения доступны по группе '+display+'?'
 b=adapt(z['baseline'],oldq);oldrows=v11.gs.pack(f'В летнем расписании ГИА 2026 для группы {display} когда госэкзамен?',allowed)
 pack=dict(mode='model',route='group_exact',evidence=oldrows['evidence'],provenance=oldrows['provenance'],prompt=ENC(dict(question=oldq,evidence=oldrows['evidence'],rules_not_evidence=[])))
 assert v11._model(pack,oldq)
 # Pick one actual baseline span NOT containing desired group.
 idx=next(i for i,s in enumerate(b['provenance']) if row['group'] not in v11._keys(s['text']))
 thin=adapt(b,oldq,indices=[idx]);assert v11._model(thin,oldq)
 a=v11.upgrade(oldq,pack,thin);assert a['route']=='v11_group_additive' and same_base(a,thin) and {row['group']}<=v11._represented(a)
 restored=v11.upgrade(oldq,pack,a|{'route':'v8_byte_preserved'});assert restored==a|{'route':'v8_byte_preserved'}
 assert v11.upgrade(oldq,pack,None)['route']=='v11_group_baseline_unavailable'
 # Header+rows path (not direct): two verified groups with same table header.
 rr=[]
 for st,_,raw,rev in v.guard.safe_segments[sid]:
  rr.extend(table_rows(sid,'sha256:'+rev,v.s[sid]['title'],st,raw))
 found=None
 for x in rr:
  for y in rr:
   if x['group']==y['group'] or x['header']!=y['header'] or x['group'] in target or y['group'] in target:continue
   mq=f'В летнем расписании ГИА 2026 для групп {x["group_display"]} и {y["group_display"]} когда госэкзамен?'
   if set(v11._keys(mq))!={x['group'],y['group']}:continue
   if not v11.gs.select_rows(mq,allowed):continue
   if any(contains(thin['provenance'][0],z0) for z0 in (x['header'],x['row'],y['row'])):continue
   found=(x,y,mq);break
  if found:break
 assert found
 x,y,mq=found;assert v11.d.propose(mq,allowed) is None
 mb=adapt(thin,mq);ha=v11.upgrade(mq,None,mb)
 assert ha['route']=='v11_group_header_added' and same_base(ha,mb) and v11._keys(mq)<=v11._represented(ha)
 assert all(any(contains(a,b) for a in ha['provenance']) for b in (x['header'],x['row'],y['row']))
 print('two-group exact GIA header+both rows additive, baseline unchanged')
 # Capacity hard negative: all original offsets remain genuine; repeated
 # blocks simulate saturated packing, never released as an actual response.
 ev=[dict(thin['evidence'][0],id=f'S{i}') for i in range(1,5)];an=[dict(thin['provenance'][0],id=f'S{i}') for i in range(1,5)]
 full=dict(mode='model',route='v8_byte_preserved',evidence=ev,provenance=an,prompt=ENC(dict(question=oldq,evidence=ev,rules_not_evidence=[])))
 assert v11._model(full,oldq) and v11.upgrade(oldq,pack,full)['route']=='v11_group_not_safely_packed'
 missing=display.rsplit('-',2)[0]+'-99-9';qq=oldq.replace(display,missing);assert v11._keys(qq) and v11._absence(qq)
 x=v11.upgrade(qq,adapt(pack,qq),adapt(thin,qq));assert x['route']=='v11_group_missing_bounded' and x['result']['status']=='clarify' and not x['result']['proof'] and 'текущем доступном индексе' in x['result']['answer']
 # Scope hard negative: even a known legitimate row can be unavailable in the
 # explicit subset, and a title group alone is no answer proof.
 smaller={u for u in allowed if v.h[u]['source_id']!=sid};r11=V11Candidate(v10,smaller);assert not r11._safe(out,True)
 print('non-schema additive preserve / no replacement / saturation / missing / scope 6/6; elapsed',round(time.perf_counter()-t,2))
 if '--json' in sys.argv:
  p=P/'v11_diagnostic.owner.json';p.write_text(json.dumps(dict(scope='owner_private_not_activated',no_qwen=True,G3=dict(gcnt),Broad40=dict(gc)|{'actual_changed_prior_case_direct_exact':True},group_aliases=dict(variants),new_groups=6,multi_group_header_additive_passed=True,non_schema_controls_passed=6,non_schema_controls_total=6,elapsed_s=round(time.perf_counter()-t,3)),ensure_ascii=False,indent=2)+'\n')
if __name__=='__main__':main()
