"""V13 r4 independent deterministic typed table arithmetic experiment. OFF by default.
Only exact source-bound two-row employment or transfer metrics. No Qwen,
runtime gold, question IDs, pointer bundle, model training, or production edit.
"""
import re,datetime as dt
from fractions import Fraction
from decimal import Decimal,localcontext,ROUND_HALF_UP
from general_intent_v1 import mentions,code_near,CODE
from general_intent_v3 import normdash,current_extra,extract_forms,extract_courses,exact_dates_positions,labels_consumed,TOKEN,SEP,course_int
from denominator_route import norm as rownorm,DATE as SOURCE_DATE,MONTHS
from v9_candidate import strict_schema
COMMON=r'(?:а|и|или|ли|но|не|нет|да|то|это|в|во|к|ко|по|о|об|от|до|за|на|для|с|со|у|из|между|среди|их|них|них|они|кажд\w*|оба|обоих|обеих|двум\w*|два|две|двух|двое|эт\w*|указан\w*|данн\w*|назов\w*|укаж\w*|покаж\w*|выпиш\w*|привед\w*|посчит\w*|вычисл\w*|сравн\w*|сопостав\w*|каков\w*|как\w*|кой|какой|какая|какие|сколько|кто|кого|кому|кем|чей|чья|чьё|чьи|имеет|имеют|где|есть|был\w*|явля\w*|согласно|пожалуйста|точн\w*|отдельн\w*|раздельн\w*|соответственно|затем|сначал\w*|сним\w*|архив\w*|таблиц\w*|отчет\w*|документ\w*|обновлен\w*|дат\w*|состоян\w*|мгту|университет\w*|профил\w*|направлен\w*|код\w*|шифр\w*|строк\w*|столбц\w*|числ\w*|количеств\w*|значен\w*|показател\w*|исходн\w*|абсолютн\w*|относительн\w*|одинак\w*|равн\w*|ничь\w*|совпад\w*|различ\w*|разниц\w*|больш\w*|меньш\w*|выше|ниже|лидер\w*|лидир\w*|выигр\w*|итог\w*|результат\w*|факт\w*|уров\w*|бакалавриат\w*|магистратур\w*|специалитет\w*|год\w*|человек\w*)'
EMP=r'(?:общ\w*|выпуск\w*|трудоустро\w*|учтен\w*|дол[яюиеь]\w*|процент\w*|пункт\w*|отношен\w*|част\w*|отметк\w*|запис\w*|зарегистрир\w*|без|делен\w*|делить|знаменател\w*|числител\w*|ноль|нулев\w*|выч\w*)'
TRANSFER=r'(?:перевод\w*|вакант\w*|ваканси\w*|мест\w*|курс\w*|форм\w*|обучен\w*|очн\w*|заочн\w*|бюджет\w*|федеральн\w*|региональн\w*|местн\w*|субъект\w*|российск\w*|федераци\w*|финансирован\w*|платн\w*|договор\w*|контракт\w*|источник\w*|ассигнован\w*|сумм\w*|слож\w*|всего|все\w*|трем|трех|три|только|перв\w*|втор\w*|трет\w*|четверт\w*|пят\w*|шест\w*|седьм\w*|восьм\w*|й|м|го|ому|ом|му|ых|е|ой|ая|ые)'
FORBID=re.compile(r'\b(?:почему|причин\w*|зарплат\w*|работодател\w*|безработ\w*|нетрудоустро\w*|по\s+специальности|срок\s+трудоустройств\w*|за\s+месяц\w*|после\s+выпуска|документ\w*\s+для|как\s+перевест\w*|как\s+поступить|услови\w*|гаранти\w*|вероятност\w*|прогноз\w*|общежит\w*|стипенди\w*|контакт\w*|адрес\w*|телефон\w*|курс\w*\s+по\s+всем|во\s+сколько\s+раз|суммарн\w*\s+по\s+двум|сумм\w*\s+по\s+обоим|всего\s+по\s+двум|общ\w*\s+по\s+всем|перечисл\w*\s+все)\b',re.I)
def residual(t,labels,positions,kind,courses=()):
 # Remove only verified entities + exact dates + explicit codes. Any other
 # numbers or content words beyond declared arithmetic vocabulary -> fallback.
 spans=[(a,b) for a,b,*_ in labels]+[(a,b) for a,b,_ in positions]+[(m.start(),m.end()) for m in CODE.finditer(t)]
 for a,b in sorted(spans,reverse=True):t=t[:a]+' '*(b-a)+t[b:]
 if kind=='transfer':
  # Bind every consumed number to an explicit course phrase, preserving
  # ordinary sentence punctuation but never consuming unrelated operands.
  csp=[]
  for pat in [r'\bкурс\w*\s*(?:№|[-:]\s*)?('+TOKEN+r'(?:'+SEP+TOKEN+r')*)(?!\d|\.\d)',r'(?<![\d.\w])('+TOKEN+r'(?:'+SEP+TOKEN+r')*)\s+курс\w*',r'\bмежду\s+('+TOKEN+r'(?:'+SEP+TOKEN+r')*)\s+курс\w*']:
   for m in re.finditer(pat,t):
    vals={course_int(z.group()) for z in re.finditer(TOKEN,m[1])}
    if not vals or not vals<=set(courses):return False
    csp.append((m.start(1),m.end(1)))
  for a,b in sorted(csp,reverse=True):t=t[:a]+' '*(b-a)+t[b:]
 if re.search(r'\d|[a-z]',t,re.I):return False
 allowed=re.compile(r'^(?:'+COMMON+'|'+(EMP if kind=='employment' else TRANSFER)+r')$')
 return all(allowed.fullmatch(x) for x in re.findall(r'[а-я]+',t))
def proof_spans(r):
 return [dict(source_id=r['source_id'],revision=r['revision'],start=r[k][0],end=r[k][1],text=r[k][2]) for k in ('snapshot','header','row')]
def parse_verified_row(v,r,allowed=None,coverage=None):
 sid=r['source_id']
 if allowed is not None and sid not in allowed:return None
 sp=proof_spans(r)
 if not v.guard.check_spans(sp):return None
 if coverage is not None and any(not any(lo<=x['start']<x['end']<=hi for lo,hi in coverage.get(sid,())) for x in sp):return None
 header=r['header'][2].strip().splitlines();fields=r['row'][2].strip().splitlines();f=[x.strip() for x in fields]
 m=SOURCE_DATE.fullmatch(rownorm(r['snapshot'][2]))
 if not m:return None
 try:d=dt.date(int(m[3]),MONTHS.index(m[2])+1,int(m[1])).strftime('%d.%m.%Y')
 except ValueError:return None
 if d!=r['date'] or len(header)<2 or f[0]!=r['code'] or rownorm(f[3])!=r['profile']:return None
 h=[rownorm(x) for x in header[-1].split('|')]
 if r['kind']=='employment':
  if len(f)!=6 or len(h)!=6 or h[-2:]!=['количество выпускников','количество трудоустроенных выпускников'] or not all(x.isdecimal() for x in f[4:]):return None
  n={'graduates':int(f[4]),'employed':int(f[5])}
  if not 0<=n['employed']<=n['graduates']:return None
 elif r['kind']=='transfer':
  if len(f)!=10 or len(h)!=10 or h[4:6]!=['курс','форма обучения'] or not all(n in h[j] for j,n in [(6,'федерального бюджета'),(7,'субъектов российской федерации'),(8,'местных бюджетов'),(9,'физических и (или) юридических лиц')]) or not f[4].isdecimal() or not all(x.isdecimal() for x in f[6:]):return None
  n=dict(course=int(f[4]),form=rownorm(f[5]),**dict(zip(('federal','regional','local','contract'),map(int,f[6:]))))
 else:return None
 return n if n==r['numbers'] else None
def sign(x):return (x>0)-(x<0)
def rate(a):
 return Fraction(a['employed'],a['graduates']) if a['graduates'] else None
def pct(x):
 if x is None:return 'не определяется'
 with localcontext() as c:
  c.prec=32;d=(Decimal(x.numerator)*100/Decimal(x.denominator)).quantize(Decimal('0.01'),rounding=ROUND_HALF_UP)
 return format(d,'f').replace('.',',')
def employment_metrics(a,b):
 ra,rb=rate(a),rate(b)
 return dict(operands=[a,b],graduates_leader=sign(a['graduates']-b['graduates']),employed_leader=sign(a['employed']-b['employed']),rate_leader=None if ra is None or rb is None else sign(ra-rb),rates=[None if x is None else [x.numerator,x.denominator] for x in (ra,rb)],graduate_difference=abs(a['graduates']-b['graduates']),employed_difference=abs(a['employed']-b['employed']),rate_difference=None if ra is None or rb is None else [abs(ra-rb).numerator,abs(ra-rb).denominator])
def transfer_metrics(a,b):
 def row(x):return {**x,'budget_total':x['federal']+x['regional']+x['local']}
 aa,bb=map(row,(a,b));names=('budget_total','federal','regional','local','contract')
 return dict(operands=[aa,bb],leaders={k:sign(aa[k]-bb[k]) for k in names},differences={k:abs(aa[k]-bb[k]) for k in names})
def winner(s,labels):
 if s is None:return 'сравнение невозможно: нулевой знаменатель'
 if s==0:return 'равенство'
 return 'больше — '+labels[0 if s>0 else 1]+', меньше — '+labels[1 if s>0 else 0]
class TypedArithmeticV13:
 def __init__(self,v,allowed_source_ids=None,coverage=None):
  self.v=v;self.allowed=None if allowed_source_ids is None else frozenset(allowed_source_ids);self.coverage=coverage
 def _finish(self,route,rows,answer,metrics):
  spans=[]
  for r in rows:
   for s in proof_spans(r):
    if not any((a['source_id'],a['revision'],a['start'],a['end'])==(s['source_id'],s['revision'],s['start'],s['end']) for a in spans):spans.append(s)
  if len(spans)>6 or sum(len(s['text']) for s in spans)>5500:return None
  e=[dict(id='S'+str(i+1),document=self.v.s[s['source_id']]['title'][:160],source_path=self.v.s[s['source_id']]['url'].split('/')[-1][:115],text=s['text']) for i,s in enumerate(spans)]
  p=self.v._anchored(e,spans)
  if not p:return None
  out=self.v._direct(route,dict(status='answer',answer=answer,sources=[x['id'] for x in e],proof=[dict(id=x['id'],quote=x['text']) for x in e]),e,p)
  if out:out['typed_fields']=metrics
  return out
 def _employment(self,t,positions,cs):
  if len(cs) not in (1,2) or extract_forms(t)!=[] or extract_courses(t)!=[]:return None
  # The numerator and denominator must be explicit, not generic "quantity".
  # A later unqualified "leader by quantity" is deliberately not resolved.
  if re.search(r'\b(?:количеств\w*|числ\w*)\s*(?:[,?!.]|$|\bи\b|\bа\b)',t):return None
  emp=bool(re.search(r'\b(?:числ\w*|количеств\w*|численност\w*|сколько|больш\w*|меньш\w*)\s+(?:учтен\w*\s+(?:как\s+)?)?трудоустроенн\w*|\b(?:числ\w*|количеств\w*)\s+выпускник\w*\s+и\s+трудоустроенн\w*',t))
  grads=bool(re.search(r'\b(?:числ\w*|количеств\w*|численност\w*|сколько|больш\w*|меньш\w*)\s+выпускник\w*',t))
  share=bool(re.search(r'\b(?:дол[яюиеь]\w*|процент\w*|отношен\w*)\b',t))
  if share and not re.search(r'\b(?:среди\s+выпускник\w*|от\s+(?:общ\w*\s+)?(?:числ\w*\s+)?выпускник\w*|к\s+(?:числ\w*\s+)?выпускник\w*)\b',t):return None
  if not (emp or grads or share):return None
  compare=bool(re.search(r'сравн\w*|сопостав\w*|лидер\w*|лидир\w*|больш\w*|меньш\w*|выше|ниже|совпад\w*|разниц\w*|на сколько',t))
  if not compare:return None
  if re.search(r'на\s+сколько\s+процент\w*',t) and not re.search(r'процентн\w*\s+пункт\w*',t):return None
  # This resolver is not an unemployment, cause, or combined-result engine.
  if re.search(r'\b(?:без\s+(?:записи|отметки)|не\s+учтен\w*|доля\s+всех|суммарн\w*|сумм\w*)\b',t):return None
  rows=[r for r in self.v.guard.denom if r['kind']=='employment' and r['date']==positions[0][2]]
  mm=mentions(t,[r['profile'] for r in rows]);names={m[2] for m in mm}
  if len(mm)!=2 or len(names)!=2 or not labels_consumed(t,names) or not residual(t,mm,positions,'employment'):return None
  rr=[]
  for m in mm:
   a=[r for r in rows if r['profile']==m[2] and r['code'] in cs and code_near(t,m,r['code'],cs)]
   if len(a)!=1:return None
   rr.append(a[0])
  a,b=rr
  if set(cs)!={a['code'],b['code']} or (a['source_id'],a['revision'],a['header'],a['snapshot'])!=(b['source_id'],b['revision'],b['header'],b['snapshot']):return None
  na,nb=[parse_verified_row(self.v,r,self.allowed,self.coverage) for r in rr]
  if na is None or nb is None:return None
  m=employment_metrics(na,nb);m['requested']={'graduates':grads,'employed':emp,'rate':share,'difference':'на сколько' in t or 'разниц' in t}
  labs=[r['profile']+' ('+r['code']+')' for r in rr]
  lines=[f'По отчёту от {a["date"]}:']
  for label,n in zip(labs,(na,nb)):
   a0=f'{label}: выпускников {n["graduates"]}, учтённых как трудоустроенные {n["employed"]}'
   if share:
    r=rate(n);a0+=f'; доля {n["employed"]}/{n["graduates"]} = {pct(r)}'+('%' if r is not None else ' (нулевой знаменатель)')
   lines.append(a0+'.')
  if grads:lines.append('По числу выпускников: '+winner(m['graduates_leader'],labs)+'.')
  if emp:lines.append('По числу трудоустроенных: '+winner(m['employed_leader'],labs)+'.')
  if share:
   lines.append('По доле трудоустроенных среди выпускников: '+winner(m['rate_leader'],labs)+'. Доли округлены до сотых, сравнение по точным дробям.')
  if 'совпад' in t:
   if not(emp and share):return None
   s1,s2=m['employed_leader'],m['rate_leader']
   lines.append('Лидеры '+('не определяются однозначно из-за нулевого знаменателя' if s2 is None else 'совпадают' if s1==s2 and s1!=0 else 'отсутствуют: по обоим показателям равенство' if s1==s2==0 else 'не совпадают')+'.')
  if m['requested']['difference']:
   ds=[]
   if grads:ds.append(f'выпускники — {m["graduate_difference"]} человек')
   if emp:ds.append(f'трудоустроенные — {m["employed_difference"]} человек')
   if share:ds.append('доля — '+(pct(Fraction(*m['rate_difference']))+' п.п.' if m['rate_difference'] is not None else 'не вычисляется'))
   lines.append('Абсолютная разница: '+'; '.join(ds)+'.')
  return self._finish('v13_employment_metrics',rr,'\n'.join(lines),m)
 def _transfer(self,t,positions,cs):
  fs=extract_forms(t);cr=extract_courses(t)
  if len(cs)!=1 or fs is None or len(fs)!=1 or cr is None or len(cr)!=2:return None
  if not re.search(r'сравн\w*|сопостав\w*|больш\w*|меньш\w*|разниц\w*|на сколько|на каждом|по каждому|кажд\w*\s+курс',t):return None
  # Totals across distinct funding columns are not identical to federal
  # alone. Require explicit budget aggregate or explicitly named column(s).
  total=bool(re.search(r'\b(?:трем|трех|всем|всех)\s+бюджетн\w*|\b(?:сумм\w*|слож\w*)\s+(?:только\s+)?(?:три\s+)?бюджетн\w*|\bбюджетн\w*\s+(?:мест\w*\s+)?(?:суммарн\w*|всего)|\b(?:всего|суммарн\w*)\s+бюджетн\w*',t))
  federal=bool(re.search(r'федеральн\w*',t));regional=bool(re.search(r'региональн\w*|бюджет\w*\s+субъект\w*',t));local=bool(re.search(r'местн\w*\s+бюджет\w*',t));paid=bool(re.search(r'платн\w*|договорн\w*|контрактн\w*',t))
  req=dict(budget_total=total,federal=federal,regional=regional,local=local,contract=paid)
  if not any(req.values()) or ('бюджет' in t and not any((total,federal,regional,local))):return None
  if re.search(r'\b(?:сумм\w*|слож\w*)\b',t) and not total:return None
  if re.search(r'на\s+сколько\s+процент\w*|дол[яюиеь]\w*|процент\w*|во\s+сколько\s+раз',t):return None
  # Separate per-row budget sum from across-course aggregate.
  if re.search(r'\b(?:сумм\w*|всего|суммарн\w*)\s+по\s+(?:двум|обоим)\s+курс',t):return None
  rr0=[r for r in self.v.guard.denom if r['kind']=='transfer' and r['date']==positions[0][2]]
  mm=mentions(t,[r['profile'] for r in rr0]);names={m[2] for m in mm}
  if len(mm)!=1 or len(names)!=1 or not labels_consumed(t,names) or not residual(t,mm,positions,'transfer',cr):return None
  rr=[]
  for course in cr:
   rows=[r for r in rr0 if r['profile'] in names and r['code']==cs[0] and r['numbers']['course']==course and r['numbers']['form']==fs[0]]
   if len(rows)!=1:return None
   rr.append(rows[0])
  a,b=rr
  if (a['source_id'],a['revision'],a['header'],a['snapshot'])!=(b['source_id'],b['revision'],b['header'],b['snapshot']):return None
  na,nb=[parse_verified_row(self.v,r,self.allowed,self.coverage) for r in rr]
  if na is None or nb is None:return None
  m=transfer_metrics(na,nb);m['requested']=req
  labels=[str(x['course'])+'-й курс' for x in (na,nb)]
  title={'budget_total':'всего бюджетных','federal':'федеральный бюджет','regional':'региональный бюджет','local':'местный бюджет','contract':'договорных'}
  lines=[f'В таблице от {a["date"]}, {a["profile"]} ({a["code"]}), {fs[0]} форма:']
  for label,n in zip(labels,m['operands']):
   bits=[]
   if total:bits.append(f'бюджет {n["federal"]}+{n["regional"]}+{n["local"]} = {n["budget_total"]}')
   for key in ('federal','regional','local','contract'):
    if req[key]:bits.append(f'{title[key]} {n[key]}')
   lines.append(label+': '+', '.join(bits)+'.')
  for key,yes in req.items():
   if yes:lines.append(f'{title[key]}: {winner(m["leaders"][key],labels)}'+(f', разница {m["differences"][key]}' if 'на сколько' in t or 'разниц' in t else '')+'.')
  return self._finish('v13_transfer_metrics',rr,'\n'.join(lines),m)
 def propose(self,q):
  t=normdash(self.v.typed.N(q));positions=exact_dates_positions(t);cs=list(dict.fromkeys(CODE.findall(t)))
  if positions is None or len(positions)!=1 or current_extra(t) or FORBID.search(t) or self.v.cg.risks(q) or self.v.group_keys(q,self.v.gate.prefixes):return None
  if re.search(r'\b(?:не\s+(?:трудоустро\w*|учитыва\w*|счита\w*|суммир\w*|платн\w*|договорн\w*|бюджетн\w*|федеральн\w*|региональн\w*|местн\w*)|без\s+работ\w*)\b',t):return None
  emp=bool(re.search(r'трудоустро\w*',t) and re.search(r'выпуск\w*',t) and re.search(r'отчет\w*|таблиц\w*',t))
  tr=bool(re.search(r'перевод\w*',t) and re.search(r'вакант\w*|ваканси\w*',t) and re.search(r'курс\w*',t))
  if emp==tr:return None
  if emp:return self._employment(t,positions,cs)
  return self._transfer(t,positions,cs)
 def upgrade(self,q,selected):
  # Optional opt-in seam. Never replace verified direct decisions or exact
  # group routes. A failed parse leaves the original selection unchanged.
  if selected.get('mode')!='model' or self.v.group_keys(q,self.v.gate.prefixes):return selected
  return self.propose(q) or selected
