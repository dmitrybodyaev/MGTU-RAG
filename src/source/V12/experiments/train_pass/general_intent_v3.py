"""G3 experimental query decomposition, separate and OFF by default.
No deterministic direct answer for new paraphrases. Exact slot consumption,
date-role relation, safe fallback. No question IDs, gold, prompts or Qwen.
"""
import re,collections,datetime as dt
from general_intent_v1 import GeneralIntent,dates,mentions,code_near,CODE,MONTHS
def normdash(t):return t.translate(str.maketrans({'—':'-','−':'-','–':'-','‑':'-','―':'-'}))
def current_extra(t):
 return bool(re.search(r'\b(?:сейчас|сегодня|сегодняшн\w*|завтра|завтрашн\w*|действующ\w*|текущ\w*|нынешн\w*|актуальн\w*|будущ\w*|прогноз\w*|зарплат\w*|стоимост\w*|стоит|стоят|стоил\w*|цен[ауеы]|рубл\w*|оплат\w*|проходн\w*|гарант\w*|шанс\w*|зачислят|поступлю|парол\w*|логин\w*|секрет\w*|контакт\w*|телефон\w*|неизвестн\w*|другой\s+(?:профиль|код|программ\w*)|другое\s+(?:направление|название)|другую\s+программ\w*|не\s+(?:этот|эти|эту|этого|этих|ту|те)\b)\b',t) or re.search(r'\b(?:нов\w*|следующ\w*|ближайш\w*)\s+(?:набор\w*|прием\w*|кампани\w*|год\w*)\b|\bв\s+настоящ\w*\s+(?:момент|время)\b|\bна\s+данн\w*\s+момент\b|\bвместо\s+эт\w*\b',t) or t.count('?')>2)
def extract_forms(t):
 # Consume all explicit study modes. Repeated same form is fine unless
 # syntactically offered as an unresolved alternative.
 tmp=normdash(t);out=[]
 for pat,f in [(r'\bочно[- ]заоч\w*','очно-заочная'),(r'\bзаочн\w*','заочная'),(r'\bочн\w*','очная')]:
  for m in re.finditer(pat,tmp):out.append((m.start(),f,m.group()))
  tmp=re.sub(pat,lambda m:' '*len(m.group()),tmp)
 out.sort();vals=list(dict.fromkeys(f for _,f,_ in out))
 # Noncanonical mode previously silently ignored.
 if re.search(r'\b(?:смешанн\w*|вечерн\w*|дистанционн\w*|удаленн\w*)\s+(?:форма|обучен\w*)',t):return None
 for (a,f,x),(b,h,y) in zip(out,out[1:]):
  between=t[a+len(x):b]
  if re.search(r'\b(?:или|либо)\b|/',between):return None
 if out and re.search(r'форма\s+(?:или|либо)\b',t):return None
 return vals
ORD={'перв':1,'втор':2,'трет':3,'четверт':4,'пят':5,'шест':6,'седьм':7,'восьм':8,'девят':9,'десят':10}
TOKEN=r'(?:\d{1,2}(?:\s*-\s*(?:й|м|го|ому|ом|му|ых|е|ой|ая|ые))?|(?:перв|втор|трет|четверт|пят|шест|седьм|восьм|девят|десят)[а-я]+)'
SEP=r'(?:\s*(?:и|с|или|либо|,|/|либо)\s*)'
def course_int(t):
 m=re.match(r'\d+',t)
 if m:return int(m.group())
 return next((v for k,v in ORD.items() if t.startswith(k)),None)
def extract_courses(t):
 t=normdash(t)
 # No matching date/code substrings, all numeric/ordinal course-list mentions.
 pats=[r'\bкурс\w*\s*(?:№|[-:]\s*)?\s*('+TOKEN+r'(?:'+SEP+TOKEN+r')*)(?!\d|\.\d)',r'(?<![\d.\w])('+TOKEN+r'(?:'+SEP+TOKEN+r')*)\s+курс\w*',r'\bмежду\s+('+TOKEN+r'(?:'+SEP+TOKEN+r')*)\s+курс\w*']
 found=[]
 for p in pats:
  for m in re.finditer(p,t):
   for j in re.finditer(TOKEN,m[1]):
    x=course_int(j.group());found.append((m.start(1)+j.start(),x))
 if not found and re.search(r'\bкурс\w*',t):return None
 vs=list(dict.fromkeys(x for _,x in sorted(found)))
 # Independent explicit course-token check; no silently unbound second course.
 for m in re.finditer(r'\bкурс\w*\s*(?:№|[-:]\s*)?\s*(\d{1,2})(?!\d|\.\d)',t):
  if int(m[1]) not in vs:return None
 if any(not x or x>8 for x in vs):return None
 # If an explicit ordinal not bound to a course occurs in transfer query, refuse.
 for m in re.finditer(r'(?<![\d.])\d{1,2}\s*-\s*(?:й|м|го|ому|ом|му|ых|е|ой|ая)\b',t):
  if not any(abs(m.start()-j)<3 for j,_ in found):return None
 return vs
def exact_dates_positions(t):
 out=[]
 for m in re.finditer(r'(?<![\d.])([0-3]?\d)([./-])([01]?\d)\2(20\d{2})(?!\d)',t):
  try:d=dt.date(int(m[4]),int(m[3]),int(m[1])).strftime('%d.%m.%Y')
  except ValueError:return None
  out.append((m.start(),m.end(),d))
 for m in re.finditer(r'\b(\d{1,2})\s+('+'|'.join(MONTHS)+r')\s+(20\d{2})\b',t):
  try:d=dt.date(int(m[3]),MONTHS.index(m[2])+1,int(m[1])).strftime('%d.%m.%Y')
  except ValueError:return None
  out.append((m.start(),m.end(),d))
 return sorted(out)
def date_roles(t,positions):
 # Date belongs to nearest explicit role in its clause. Ambiguous ties/repeated
 # competing role/date combinations fail closed. Never infer by date ordering.
 em=r'\b(?:отчет\w*|трудоустро\w*|выпускник\w*)\b';tr=r'\b(?:таблиц\w*|перевод\w*|вакантн\w*|ваканси\w*|федеральн\w*|резерв\w*)\b'
 boundaries=[0]+[m.start() for m in re.finditer(r'[;?]|\.(?=\s+[а-я])',t)]+[len(t)]
 result=collections.defaultdict(set)
 for a,b,d in positions:
  lo=max(x for x in boundaries if x<=a);hi=min(x for x in boundaries if x>=b)
  marks=[]
  for role,pat in [('employment',em),('transfer',tr)]:
   for m in re.finditer(pat,t[lo:hi]):
    x,y=lo+m.start(),lo+m.end();gap=a-y if y<=a else x-b if x>=b else 0
    if gap<=90:marks.append((gap,role))
  if not marks:return None
  near=min(z[0] for z in marks);u={role for gap,role in marks if gap==near}
  if len(u)!=1:return None
  result[u.pop()].add(d)
 if set(result)!={'employment','transfer'} or any(len(z)!=1 for z in result.values()):return None
 return {k:next(iter(z)) for k,z in result.items()}
def labels_consumed(t,known,allowed=()):
 # Unrecognized explicit quoted entity is a conflict, not an invitation to guess.
 # Balanced nested quotes are flattened only for matching labels.
 from dpo_calendar_route import quoted_labels,label
 if '«' in t or '»' in t:
  labs=quoted_labels(t)
  if not labs:return False
  valid={label(x) for x in list(known)+list(allowed)}
  if any(label(x) not in valid for x in labs):return False
 return True
class GeneralIntentV3(GeneralIntent):
 def _propose(self,q):
  t=normdash(self.N(q));pos=exact_dates_positions(t);cs=list(dict.fromkeys(CODE.findall(t)));fs=extract_forms(t);cr=extract_courses(t)
  if pos is None or fs is None or current_extra(t) or self.v.cg.risks(q) or self.v.group_keys(q,self.v.gate.prefixes):return None
  ds=list(dict.fromkeys(x[2] for x in pos))
  scope=re.sub(r'\bне\s+(?:про|о|для)\s+перевод\w*',' ',t)
  emp=bool(re.search(r'трудоустро\w*|трудоустройств\w*',scope) and re.search(r'выпуск\w*|отчет|дол[яюие]|процент',scope))
  trans=bool(re.search(r'перевод\w*|вакантн\w*|ваканси\w*',scope) and re.search(r'бюджет\w*|договор\w*|платн\w*|вакантн\w*|ваканси\w*',scope))
  cat=bool(re.search(r'архив\w*|стар\w*|прошл\w*|прежн\w*',scope) and re.search(r'каталог\w*|карточк\w*|план\w*\s+прием\w*',scope) and re.search(r'прием\w*|мест\w*|бюджет\w*|договор\w*',scope))
  calendar=bool(re.search(r'горизонт|идпо',scope) and re.search(r'переподготов\w*|календарн\w*|план-график',scope))
  if emp and trans and not(cat or calendar):
   if len(cs)!=1 or len(ds)!=2 or len(pos)!=2 or len(fs)!=1 or cr is None or len(cr)!=1:return None
   roles=date_roles(t,pos)
   if not roles or roles['employment']==roles['transfer']:return None
   if not re.search(r'разниц\w*|без (?:записи|отметки)|не учтен\w*|вычест\w*|вычти',t) or not re.search(r'отдельн\w*|не путать|раздельн\w*|затем',t) or not re.search(r'федеральн\w*',t):return None
   ee=[x for x in self.v.guard.denom if x['kind']=='employment' and x['date']==roles['employment']];tt=[x for x in self.v.guard.denom if x['kind']=='transfer' and x['date']==roles['transfer']]
   mm=mentions(t,[x['profile'] for x in ee+tt]);names={x[2] for x in mm}
   if len(names)!=1 or not labels_consumed(t,names):return None
   a=[x for x in ee if x['profile'] in names and x['code']==cs[0]]
   b=[x for x in tt if x['profile'] in names and x['code']==cs[0] and x['numbers']['course']==cr[0] and x['numbers']['form']==fs[0]]
   if len(a)!=1 or len(b)!=1 or a[0]['source_id']==b[0]['source_id']:return None
   x,y=a[0],b[0];return self.pack('denominator',self.table_spans([x,y]),dict(graduate_minus_employed=x['numbers']['graduates']-x['numbers']['employed'],federal_vacancies=y['numbers']['federal']))
  if sum([emp,trans,cat,calendar])!=1:return None
  if cat:
   if len(cs)!=1 or len(fs)!=1 or ds or re.search(r'\b20\d{2}\b|филиал|перевод\w*',scope):return None
   if not re.search(r'бюджет\w*|платн\w*|договор\w*|контракт\w*|продолжительност\w*|срок\w*',t):return None
   code=cs[0];lev={'02':'spo','03':'bak','04':'mag','05':'spec'}.get(code.split('.')[1])
   bases=list(dict.fromkeys(re.findall(r'(?:баз[еуы]|после)\s+(\d{1,2})\s+класс',t)))
   if len(bases)>1:return None
   labels=mentions(t,[self.N(o['title']) for _,o,_ in self.tr.cats]);names={x[2] for x in labels}
   if len(names)!=1 or not labels_consumed(t,names):return None
   explicit=set(l for l,p in [('bak',r'бакалавр'),('mag',r'магистратур'),('spec',r'специалитет'),('spo',r'\bспо\b|средн\w* профессиональн')] if re.search(p,t))
   if explicit and explicit!={lev}:return None
   rr=[]
   for k,o,x in self.tr.cats:
    if o['code']!=code or o['lvl']!=lev or self.N(x['FormEd'])!=fs[0] or self.N(o['title']) not in names:continue
    b=x['Base_Level']
    if lev=='spo' and (not bases or not b or not re.search(r'на базе '+bases[0]+r' класс',self.N(b))):continue
    if lev!='spo' and bases:continue
    rr.append((k,o,x))
   if len(rr)!=1:return None
   k,o,x=rr[0];return self.pack('catalog',[self.avspan(k)],dict(budget=x['Plan_Budg'],paid=x['Plan_Comm'],duration=x['Duration']))
  if emp:
   if len(cs) not in (1,2) or len(ds)!=1 or len(pos)!=1 or fs or cr or not re.search(r'сравн\w*|сопостав\w*|больше|выше|лидер\w*|дол[яюие]|процент\w*',t):return None
   ee=[x for x in self.v.guard.denom if x['kind']=='employment' and x['date']==ds[0]]
   mm=mentions(t,[x['profile'] for x in ee]);names={x[2] for x in mm}
   if len(names)!=2 or len(mm)!=2 or not labels_consumed(t,names):return None
   rr=[]
   for m in mm:
    rows=[x for x in ee if x['profile']==m[2] and x['code'] in cs and code_near(t,m,x['code'],cs)]
    if len(rows)!=1:return None
    rr.append(rows[0])
   x,y=rr
   if set([x['code'],y['code']])!=set(cs) or x['source_id']!=y['source_id'] or min(x['numbers']['graduates'],y['numbers']['graduates'])<=0:return None
   return self.pack('employment',self.table_spans(rr),dict(operands=[x['numbers'] for x in rr]))
  if trans:
   if len(cs)!=1 or len(ds)!=1 or len(pos)!=1 or len(fs)!=1 or cr is None or not 1<=len(cr)<=2 or re.search(r'приемн\w* кампани\w*|план\w* приема|архив\w* каталог',scope):return None
   # Compare implies two courses; if parser found one despite a compare request,
   # do not silently pack only one row.
   if re.search(r'сравн\w*|сопостав\w*|между|где\s+.*больше|какой курс|курсы|курсами',t) and len(cr)!=2:return None
   tt=[x for x in self.v.guard.denom if x['kind']=='transfer' and x['date']==ds[0]]
   mm=mentions(t,[x['profile'] for x in tt]);names={x[2] for x in mm}
   if len(names)!=1 or not labels_consumed(t,names):return None
   rr=[]
   for course in cr:
    rows=[x for x in tt if x['profile'] in names and x['code']==cs[0] and x['numbers']['course']==course and x['numbers']['form']==fs[0]]
    if len(rows)!=1:return None
    rr.append(rows[0])
   if len({x['source_id'] for x in rr})!=1:return None
   return self.pack('transfer',self.table_spans(rr),dict(operands=[x['numbers'] for x in rr]))
  if cs or ds or fs or not re.search(r'2015\s*-\s*2017',t) or re.search(r'повышени\w* квалификац\w*',t) or not re.search(r'пересеч\w*|совмещ\w*|одновремен\w*|общ\w* (?:период\w*|промежут\w*|дат\w*)|перекрыва\w*|накладыва\w*|совпад\w*|в одно время|по датам\s+одновременно',t):return None
  if re.search(r'\b20\d{2}\b',re.sub(r'2015\s*-\s*2017','',t)):return None
  from dpo_calendar_route import label
  lt=label(t);mm=mentions(lt,[x['key'] for x in self.v.guard.dpo]);names={x[2] for x in mm}
  if len(names)!=2 or len(mm)!=2 or not labels_consumed(t,names,['горизонт','идпо горизонт']):return None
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
 def structural_sufficiency(self,q,r):
  t=normdash(self.N(q));f=r['typed_fields'];p=r['provenance'];kind=r['route']
  if not p or not self.v.guard.check_spans(p):return False
  if kind=='general_catalog':
   return len(p)==1 and set(f)=={'budget','paid','duration'}
  if kind=='general_employment':
   return len(f.get('operands',[]))==2 and len({x['source_id'] for x in p})==1 and len(p)>=4
  if kind=='general_denominator':
   return len({x['source_id'] for x in p})==2 and len(p)==6 and set(f)=={'graduate_minus_employed','federal_vacancies'}
  if kind=='general_calendar':
   return len(p)==3 and len({x['source_id'] for x in p})==1
  if kind=='general_transfer':
   wanted=extract_courses(t);forms=extract_forms(t);rr=f.get('operands',[])
   if wanted is None or forms is None or len(forms)!=1 or len(rr)!=len(wanted) or {x['course'] for x in rr}!=set(wanted) or any(x['form']!=forms[0] for x in rr) or len(p)<len(wanted)+2:return False
   # Independently read the exact raw row fields, not just parsed metadata.
   row_operands=[]
   for e in p:
    a=e['text'].strip().splitlines()
    if len(a)==10 and CODE.fullmatch(a[0]) and a[4].isdecimal() and all(x.isdecimal() for x in a[6:]):
     row_operands.append((int(a[4]),self.N(a[5]),*[int(x) for x in a[6:]]))
   expected={(x['course'],x['form'],x['federal'],x['regional'],x['local'],x['contract']) for x in rr}
   return len(row_operands)==len(wanted) and set(row_operands)==expected
  return False
 def propose(self,q):
  r=self._propose(q)
  return r if r and self.structural_sufficiency(q,r) else None
 @staticmethod
 def old_sufficient(old,new):
  if old.get('mode')!='model':return False
  return all(any(x['source_id']==a['source_id'] and x['revision']==a['revision'] and x['start']<=a['start']<a['end']<=x['end'] and x['text'][a['start']-x['start']:a['end']-x['start']]==a['text'] for x in old['provenance']) for a in new['provenance'])
 def apply(self,q,vec):
  old=self.v.select(q,vec)
  if old['mode']=='direct' or old['route']=='group_exact':return old
  r=self.propose(q)
  if r is None or self.old_sufficient(old,r):return old
  import json
  p=json.loads(old['prompt']);assert p['question']==q;p['evidence']=r['evidence']
  return dict(mode='model',route=r['route'],prompt=ENC(p),evidence=r['evidence'],provenance=r['provenance'])

