"""Owner-only source-first evidence architecture; no labels, gold or question ID access."""
from collections import Counter,defaultdict
from urllib.parse import urlparse,unquote
from math import log
import re,numpy as np
from search5 import sid, start, rrf, v4
from context5 import excerpt, snapshot
from pathlib import Path
def terms(s):
 return set(v4.stem(t) for t in v4.words(s) if t not in v4.STOP and len(t)>2)
class GroupRetriever:
 def __init__(self,idx):
  self.idx=idx;self.by=defaultdict(list);self.tit={};self.family={};self.df=Counter()
  for i,r in enumerate(idx.rows):self.by[sid(r['id'])].append(i)
  for u,inds in self.by.items():
   r=idx.rows[inds[0]];meta=idx.sources[u];title=meta.get('title',r['location']).split(' - ФГБОУ')[0]
   url=urlparse(r['source']);path=unquote(url.path).strip('/').split('/')
   # URL path parent and title are corpus-derived labels, not fixed topic dictionaries.
   fam=url.netloc+'/'+('/'.join(path[:-1]) if len(path)>1 else path[0]);self.family[u]=fam
   tt=terms(title+' '+(' '.join(path[-3:]).replace('-',' ')))
   self.tit[u]=tt;self.df.update(tt);inds.sort(key=lambda i:start(idx.ids[i]))
  self.idf={t:log((len(self.by)+1)/(n+1))+1 for t,n in self.df.items()}
 def _whole(self,ind,limit):
  r=self.idx.rows[ind];u=sid(r['id']);first=self.by[u][0]
  b=start(self.idx.ids[first]);end=b;raw='';parts=[]
  for j in self.by[u]:
   t=self.idx.rows[j]['text'];st=start(self.idx.ids[j])
   if st>end:return None
   overlap=end-st
   if overlap<0 or (overlap and raw[-overlap:]!=t[:overlap]):return None
   raw+=t[overlap:];end=st+len(t);parts.append(self.idx.ids[j])
   if len(raw)>limit:return None
  if len(raw)<1:return None
  return dict(uid=r['id'],parts=parts,source=r['source'],title=r['location'].split(' - ФГБОУ')[0].split(' · ')[0][:160],begin=b,end=end,text=raw)
 def span(self,i,q,width,whole_limit):
  r=self.idx.rows[i];rec=self._whole(i,whole_limit)
  if rec is not None:return rec
  raw=r['text'];st=start(r['id'])
  if len(raw)<=width:
   return dict(uid=r['id'],parts=[r['id']],source=r['source'],title=r['location'].split(' - ФГБОУ')[0].split(' · ')[0][:160],begin=st,end=st+len(raw),text=raw)
  rec=excerpt(self.idx,i,q,width,True);rec.pop('score',None)
  return rec
 def group_rank(self,q,sim,meta_weight,depth=80):
  idx=self.idx;lane=idx.lanes(q,sim,'full',idx.lexical(q),depth)
  rrank=lane['rrf'];u_lanes=[]
  for channel in ('dense','bm25'):
   # Unique source ranking controls overrepresentation of very long docs.
   u_lanes.append(list(dict.fromkeys(sid(idx.ids[i]) for i in lane[channel])))
  rs=Counter()
  for us in u_lanes:
   for j,u in enumerate(us,1):rs[u]+=1/(12+j)
  qt=terms(q);total=sum(self.idf.get(t,1) for t in qt) or 1
  topic_score={u:sum(self.idf.get(t,1) for t in qt&self.tit[u])/total for u in rs}
  # Family prior: evidence from independent channel agreement within same directory, bounded.
  fm=defaultdict(float)
  for u,r in rs.items():fm[self.family[u]]=max(fm[self.family[u]],r)
  for u in rs:rs[u]+=meta_weight*topic_score[u]+0.03*fm[self.family[u]]
  docs=sorted(rs,key=lambda u:(-rs[u],u));pools=defaultdict(list)
  for i in rrank:pools[sid(idx.ids[i])].append(i)
  return lane,docs,pools
 def pack(self,q,sim,conf):
  lane,docs,pools=self.group_rank(q,sim,conf['meta_weight'])
  # Preserve strong passage-level fallback. Source group leaders added interleaved;
  # optional same source secondary passage survives if a disjoint facet has high token coverage.
  if conf['fallback']=='single':head=lane['rrf'][:1]
  else:head=list(dict.fromkeys(lane['dense'][:1]+lane['bm25'][:1]))
  rank=list(dict.fromkeys(head+[pools[u][0] for u in docs]+lane['rrf']))
  # Precompute exact source candidates; long documents only get a window around selected chunk.
  cap=5500;budget=cap;chosen=[];qwords=terms(q);seen=set()
  for i in rank[:20]:
   if len(chosen)>=conf['blocks'] or budget<240:break
   # Two stages: initial grouped documents, plus raw fallback.
   desired=conf['widths'][min(len(chosen),len(conf['widths'])-1)]
   rec=self.span(i,q,min(desired,budget),min(conf['whole'],budget))
   if len(rec['text'])>budget:
    rec=self.span(i,q,max(200,budget-200),0)
    if len(rec['text'])>budget:continue
   if not rec['text'].strip():continue
   if any(x['source']==rec['source'] and max(0,min(x['end'],rec['end'])-max(x['begin'],rec['begin']))>.33*min(len(x['text']),len(rec['text'])) for x in chosen):continue
   if any(' '.join(x['text'].split())==' '.join(rec['text'].split()) for x in chosen):continue
   if conf['skip_same'] and rec['source'] in seen and len(chosen)<conf['blocks']-1:continue
   rec['rank']=rank.index(i)+1;rec['label']='S'+str(len(chosen)+1);chosen.append(rec);budget-=len(rec['text']);seen.add(rec['source'])
  return chosen
