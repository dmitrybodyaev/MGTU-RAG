"""V9-EXPERIMENTAL G1 General-language structured evidence selection.
Separate from current candidate; NO automatic activation. Exact record binding,
semantic intent features, conservative conflicting-scope fallback. No question
IDs, prior answers, gold, network or prompt-dependent reasoning.
All new natural-language routes supply evidence ONLY; never deterministic answer.
"""
import re,collections,datetime as dt
from fractions import Fraction
from v9_candidate import ENC
MONTHS='января февраля марта апреля мая июня июля августа сентября октября ноября декабря'.split()
CODE=re.compile(r'(?<![\d.])\d{2}\.\d{2}\.\d{2}(?![\d.])')
def dates(t):
 out=[]
 for m in re.finditer(r'(?<![\d.])([0-3]?\d)([./-])([01]?\d)\2(20\d{2})(?!\d)',t):
  try:d=dt.date(int(m[4]),int(m[3]),int(m[1])).strftime('%d.%m.%Y')
  except ValueError:return None
  out.append((m.start(),d))
 for m in re.finditer(r'\b(\d{1,2})\s+('+'|'.join(MONTHS)+r')\s+(20\d{2})\b',t):
  try:d=dt.date(int(m[3]),MONTHS.index(m[2])+1,int(m[1])).strftime('%d.%m.%Y')
  except ValueError:return None
  out.append((m.start(),d))
 return [d for _,d in sorted(out)]
def forms(t):
 f=[];tmp=t
 for p,form in [(r'\bочно[- ]заоч\w*','очно-заочная'),(r'\bзаочн\w*','заочная'),(r'\bочн\w*','очная')]:
  if re.search(p,tmp):f.append(form);tmp=re.sub(p,' ',tmp)
 return f
def courses(t):
 found=[]
 pats=[r'\b([1-8])\s*(?:-\s*)?(?:й|м|го|ому|ом|му|ых|е)\s+курс\w*',r'\bкурс\w*\s*(?:№\s*)?([1-8])(?:\s*(?:и|или|либо|,|/)\s*([1-8]))?(?!\d|\.)',r'\b([1-8])\s*(?:и|с|или|либо|/)\s*([1-8])\s+курс\w*']
 for p in pats:
  for m in re.finditer(p,t):
   for j,x in enumerate(m.groups()):
    if x:found.append((m.start(j+1),int(x)))
 return list(dict.fromkeys(x for _,x in sorted(found)))
def mentions(t,names):
 # Exact normalized entity mentions; longer containing profile wins, not fuzzy match.
 spans=[]
 for n in set(names):
  if not n:continue
  for m in re.finditer(r'(?<!\w)'+re.escape(n)+r'(?!\w)',t):spans.append((m.start(),m.end(),n))
 selected=[]
 for a,b,n in sorted(spans,key=lambda x:(-(x[1]-x[0]),x[0],x[2])):
  if not any(a<z and x<b for x,z,_ in selected):selected.append((a,b,n))
 return sorted(selected)
def code_near(t,label,code,all_codes):
 if len(all_codes)<=1:return True
 a,b,_=label
 # Bind a named profile to closest explicitly written code, not just set membership.
 candidates=[]
 for m in CODE.finditer(t):
  gap=min(abs(m.end()-a),abs(m.start()-b))
  if gap<=70:candidates.append((gap,m.group()))
 if not candidates:return False
 d=min(z[0] for z in candidates)
 return {c for gap,c in candidates if gap==d}=={code}
def guard_extra(t):
 # Current/forecast, eligibility/guarantee, pricing, credentials, data outside scope.
 # Deliberately conservative; negatives require fallback even if one entity matches.
 return bool(re.search(r'\b(?:сейчас|сегодня|текущ\w*|нынешн\w*|актуальн\w*|будущ\w*|прогноз\w*|зарплат\w*|стоимост\w*|цен[ауеы]|оплат\w*|проходн\w*|гарант\w*|шанс\w*|зачислят|поступлю|парол\w*|логин\w*|секрет\w*|контакт\w*|телефон\w*)\b',t) or t.count('?')>2)
class GeneralIntent:
 def __init__(self,v9):
  self.v=v9;self.N=v9.typed.N;self.tr=v9.typed
 def pack(self,kind,spans,fields):
  # All spans are exact typed rows/headers/dates. Reserve them before any other passage.
  seen=set();ss=[]
  for p in spans:
   k=p['source_id'],p['start'],p['end']
   if k not in seen:ss.append(p);seen.add(k)
  if not ss or len(ss)>6 or sum(len(x['text']) for x in ss)>5500:return None
  e=[dict(id='S'+str(i+1),document=self.v.s[x['source_id']]['title'].split(' - ФГБОУ')[0][:160],source_path=self.v.s[x['source_id']]['url'].split('/')[-1][:115],text=x['text']) for i,x in enumerate(ss)]
  a=self.v._anchored(e,ss)
  if not a:return None
  return dict(route='general_'+kind,mode='structured_evidence_only',evidence=e,provenance=a,typed_fields=fields)
 def avspan(self,k):
  p=self.tr.av[k];lo,hi=map(int,k.split('@')[1].split(':'));return dict(source_id=p['source_id'],revision='sha256:'+self.v.s[p['source_id']]['exact_full_source_sha256'],start=lo,end=hi,text=p['text'])
 def table_spans(self,rows):
  out=[]
  for r in rows:
   for kind in ('snapshot','header','row'):
    a,b,t=r[kind];out.append(dict(source_id=r['source_id'],revision=r['revision'],start=a,end=b,text=t))
  return out
 def propose(self,q):
  t=self.N(q);ds=dates(t);cs=list(dict.fromkeys(CODE.findall(t)));fs=forms(t);cr=courses(t)
  if ds is None or guard_extra(t) or self.v.cg.risks(q) or self.v.group_keys(q,self.v.gate.prefixes):return None
  # Scope flags independent of exact templates. Remove explicit exclusion, not arbitrary negation.
  scope=re.sub(r'\bне\s+(?:про|о|для)\s+перевод\w*',' ',t)
  emp=bool(re.search(r'трудоустро\w*',scope) and re.search(r'выпуск\w*|отчет|дол[яюие]|процент',scope))
  trans=bool(re.search(r'перевод\w*|вакантн\w*',scope) and re.search(r'бюджет\w*|договор\w*|платн\w*|вакантн\w*',scope))
  cat=bool(re.search(r'архив\w*|стар\w*|прошл\w*',scope) and re.search(r'каталог\w*|карточк\w*|план\w*\s+прием\w*',scope) and re.search(r'прием\w*|мест\w*|бюджет\w*|договор\w*',scope))
  calendar=bool(re.search(r'горизонт|идпо',scope) and re.search(r'переподготов\w*|календарн\w*|план-график',scope))
  # Mixed two-source denominator only when explicitly named as distinct requested metrics.
  if emp and trans and not(cat or calendar):
   if len(cs)!=1 or len(ds)!=2 or len(set(ds))!=2 or len(fs)!=1 or len(cr)!=1:return None
   if not re.search(r'разниц\w*|без (?:записи|отметки)|не учтен\w*|вычест\w*',t) or not re.search(r'отдельн\w*|не путать|раздельн\w*',t) or not re.search(r'федеральн\w*',t):return None
   ee=[x for x in self.v.guard.denom if x['kind']=='employment' and x['code']==cs[0] and x['date'] in ds];tt=[x for x in self.v.guard.denom if x['kind']=='transfer' and x['code']==cs[0] and x['date'] in ds and x['numbers']['course']==cr[0] and x['numbers']['form']==fs[0]]
   mm=mentions(t,[x['profile'] for x in ee+tt]);names={x[2] for x in mm}
   a=[x for x in ee if x['profile'] in names];b=[x for x in tt if x['profile'] in names]
   if len(names)!=1 or len(a)!=1 or len(b)!=1 or a[0]['profile']!=b[0]['profile'] or a[0]['date']==b[0]['date'] or a[0]['source_id']==b[0]['source_id']:return None
   x,y=a[0],b[0];return self.pack('denominator',self.table_spans([x,y]),dict(graduate_minus_employed=x['numbers']['graduates']-x['numbers']['employed'],federal_vacancies=y['numbers']['federal']))
  if sum([emp,trans,cat,calendar])!=1:return None
  if cat:
   if len(cs)!=1 or len(fs)!=1 or ds or re.search(r'\b20\d{2}\b|филиал|перевод\w*',scope):return None
   if not re.search(r'бюджет\w*|платн\w*|договор\w*|продолжительност\w*|срок\w*',t):return None
   code=cs[0];lev={'02':'spo','03':'bak','04':'mag','05':'spec'}.get(code.split('.')[1])
   bases=list(dict.fromkeys(re.findall(r'(?:баз[еуы]|после)\s+(\d{1,2})\s+класс',t)))
   if len(bases)>1:return None
   all_rows=[(k,o,x) for k,o,x in self.tr.cats if o['code']==code and o['lvl']==lev and self.N(x['FormEd'])==fs[0]]
   labels=mentions(t,[self.N(o['title']) for _,o,_ in all_rows]);names={x[2] for x in labels}
   if len(names)!=1:return None
   explicit_levels=set(l for l,p in [('bak',r'бакалавр'),('mag',r'магистратур'),('spec',r'специалитет'),('spo',r'\bспо\b|средн\w* профессиональн')] if re.search(p,t))
   if explicit_levels and explicit_levels!={lev}:return None
   rr=[]
   for k,o,x in all_rows:
    if self.N(o['title']) not in names:continue
    b=x['Base_Level']
    if lev=='spo' and (not bases or not b or not re.search(r'на базе '+bases[0]+r' класс',self.N(b))):continue
    if lev!='spo' and bases:continue
    rr.append((k,o,x))
   if len(rr)!=1:return None
   k,o,x=rr[0];return self.pack('catalog',[self.avspan(k)],dict(budget=x['Plan_Budg'],paid=x['Plan_Comm'],duration=x['Duration']))
  if emp:
   if len(cs) not in (1,2) or len(ds)!=1 or fs or cr or not re.search(r'сравн\w*|больше|выше|лидер\w*|дол[яюие]|процент\w*',t):return None
   ee=[x for x in self.v.guard.denom if x['kind']=='employment' and x['date']==ds[0] and x['code'] in cs]
   mm=mentions(t,[x['profile'] for x in ee]);names={x[2] for x in mm}
   if len(names)!=2 or len(mm)!=2:return None
   rr=[]
   for m in mm:
    rows=[x for x in ee if x['profile']==m[2] and code_near(t,m,x['code'],cs)]
    if len(rows)!=1:return None
    rr.append(rows[0])
   x,y=rr
   if set([x['code'],y['code']])!=set(cs) or x['source_id']!=y['source_id'] or min(x['numbers']['graduates'],y['numbers']['graduates'])<=0:return None
   a,b=x['numbers'],y['numbers'];return self.pack('employment',self.table_spans(rr),dict(operands=[a,b]))
  if trans:
   if len(cs)!=1 or len(ds)!=1 or len(fs)!=1 or not 1<=len(cr)<=2 or re.search(r'приемн\w* кампани\w*|план\w* приема|архив\w* каталог',scope):return None
   tt=[x for x in self.v.guard.denom if x['kind']=='transfer' and x['date']==ds[0] and x['code']==cs[0] and x['numbers']['form']==fs[0] and x['numbers']['course'] in cr]
   mm=mentions(t,[x['profile'] for x in tt]);names={x[2] for x in mm}
   if len(names)!=1:return None
   rr=[]
   for course in cr:
    rows=[x for x in tt if x['profile'] in names and x['numbers']['course']==course]
    if len(rows)!=1:return None
    rr.append(rows[0])
   if len({x['source_id'] for x in rr})!=1:return None
   return self.pack('transfer',self.table_spans(rr),dict(operands=[x['numbers'] for x in rr]))
  # DPO: exact programme labels from verified table; explicit archive years and period comparison.
  if cs or ds or fs or cr or not re.search(r'2015\s*[-–—]\s*2017',t) or not re.search(r'пересеч\w*|совмещ\w*|одновремен\w*|общ\w* период\w*|перекрыва\w*|совпад\w*',t):return None
  # label() strips nested outer quotation, matching known programs by longest string.
  from dpo_calendar_route import label
  lt=label(t);mm=mentions(lt,[x['key'] for x in self.v.guard.dpo]);names={x[2] for x in mm}
  if len(names)!=2 or len(mm)!=2:return None
  rr=[]
  for m in mm:
   rows=[x for x in self.v.guard.dpo if x['key']==m[2]]
   if len(rows)!=1:return None
   rr.append(rows[0])
  a,b=rr
  if (a['source_id'],a['revision'])!=(b['source_id'],b['revision']):return None
  lo=max(a['start'],b['start']);hi=min(a['end'],b['end'])
  spans=[dict(source_id=a['source_id'],revision=a['revision'],start=a['header_offset'],end=a['header_stop'],text=a['header']),*[dict(source_id=x['source_id'],revision=x['revision'],start=x['offset'],end=x['stop'],text=x['quote']) for x in rr]]
  return self.pack('calendar',spans,dict(overlap=lo<=hi,start=lo.isoformat() if lo<=hi else None,end=hi.isoformat() if lo<=hi else None))
 def apply(self,q,v):
  # Experimental only: old exact direct routes and exact groups remain authoritative.
  old=self.v.select(q,v)
  if old['mode']=='direct' or old['route']=='group_exact':return old
  r=self.propose(q)
  if r is None:return old
  import json
  p=json.loads(old['prompt']);assert p['question']==q;p['evidence']=r['evidence']
  return dict(mode='model',route=r['route'],prompt=ENC(p),evidence=r['evidence'],provenance=r['provenance'])

