import json,sys,zipfile,time,collections,statistics,hashlib
import numpy as np
from pathlib import Path
from v9_candidate import V9Candidate,ENC,literal_alignment,calendar_scope_complete
v9=V9Candidate()
cnt=collections.Counter();lat=collections.defaultdict(list);freeze_mismatch=0;bad=0;safe_fallback_same=0;safe_fallback_changed=0
for name,fn in [('train_pass','TRAIN160_V8_DISJOINT_OWNER_PRIVATE.zip'),('train_owner84','TRAIN84_V8_DISJOINT_OWNER_PRIVATE.zip')]:
 d=Path('experiments')/name;z=zipfile.ZipFile(d/fn);old={x['id']:x for a in ('baseline','candidate') for x in map(json.loads,z.read(a+'.jsonl').decode().splitlines())};qs=list(map(json.loads,(d/'questions.jsonl').open()));vs=np.load(d/'q480.npy');rc=json.load(open(d/'embedding_receipt.json'));assert rc['ids']==[x['id'] for x in qs] and hashlib.sha256((d/'q480.npy').read_bytes()).hexdigest()==rc['sha256']
 for q,v in zip(qs,vs):
  t0=time.perf_counter();r=v9.select(q['q'],v);lat[r['route']].append((time.perf_counter()-t0)*1000);cnt[name,r['route']]+=1
  if r['mode']=='model':
   assert r['provenance'] and not v9.cg.blocked_labels(r['evidence'])
   if r['route']=='v8_byte_preserved':
    if r['prompt']==old[q['id']]['user_prompt']:safe_fallback_same+=1
    else:safe_fallback_changed+=1
  else:
   if r['result']['status']=='answer':
    assert r['provenance'] and r['result']==v9.resolve(r)
    for p,sp in zip(r['result']['proof'],r['provenance']):assert p['quote']==sp['text']
  # all emitted evidence checked again, never print the text
  assert not v9.cg.blocked_labels(r['evidence'])
print('counts',dict(cnt)); print('safe fallback same/changed',safe_fallback_same,safe_fallback_changed)
for k,x in lat.items():print(k,'n',len(x),'median_ms',round(statistics.median(x),3),'p95_ms',round(sorted(x)[int((len(x)-1)*.95)],3))
# exact group variants, absent group and two groups, ordinary words do not trigger it
vec=np.zeros(1024,dtype=np.float32)
for q in ['АПИБ-23-1','апиб 23 1','АПИб‑23–1','AПИБ23-1','АПИБ-23-2','АПИБ-24-1','АПИБ-23-1 и АПИБ 24 1','АПИБ-99-9','АПИБ-23-1 и АПИБ 99 9']:
 r=v9.select(q,vec);assert r['route']=='group_exact' if '99' not in q else r['result']['status']=='clarify';assert not v9.cg.blocked_labels(r['evidence']);print('group',r['route'],r['mode'],len(r['evidence']))
# proof literal normalization, duplicate, fabricated
assert literal_alignment('а\nб','а б')==(0,3,'а\nб') and literal_alignment('а б, а б','а б') is None and literal_alignment('а б','а ... б') is None
a=v9.select('АПИБ-23-1',vec);ev=a['provenance'][0];quote=ev['text']
res=dict(status='answer',answer='Пример ответа.',sources=[ev['id']],proof=[dict(id=ev['id'],quote=' '.join(quote.split()))])
r=v9.resolve(a,res);assert r['status']=='answer' and r['proof'][0]['quote']==quote
res['proof'][0]['quote']='УНИКАЛЬНАЯ ВЫДУМАННАЯ ЦИТАТА';assert v9.resolve(a,res)['status']=='insufficient'
assert v9.select('password: fakesecretvalue')['route']=='unsafe_query'
print('guard group/proof tests pass')
# DPO integration must not answer a supported first clause while dropping an added question.
q='По архивному плану переподготовки ИДПО «Горизонт» за 2015–2017 годы совмещались ли по календарным периодам программы «Государственное и муниципальное управление» и ««Теория и методика профессионального образования»»? Укажи границы пересечения и объясни, можно ли установить конфликт часов занятий.'
assert calendar_scope_complete(q) and v9.select(q)['route']=='exact_calendar_intersection'
for x in [q+' Сколько стоит обучение?',q.replace('2015–2017','2025–2027'),q.replace('Укажи границы пересечения','Назови стоимость'),q.replace('Горизонт','Другой институт')]:
 # Changed institution label still syntactic, underlying guard rejects; no deterministic route.
 assert v9.select(x)['route']!='exact_calendar_intersection'
print('DPO off-template complete-question gate passes')

