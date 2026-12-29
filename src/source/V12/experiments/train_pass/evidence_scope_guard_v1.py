"""Separate experimental scope sufficiency gate, owner-local; V10 unchanged.
Acts only on explicit scope/ambiguity questions with complete audited source
snapshot and independently parsed literal proof. Never interprets missing
evidence as proof of real-world absence. No runtime gold or question IDs.
"""
import datetime as dt,re,collections
from v9_candidate import H,strict_schema
CODE=r'\d{2}\.\d{2}\.\d{2}'
DATE=r'\d{2}\.\d{2}\.\d{2,4}'
MONEY=re.compile(r'(?<![\d.,])\d[\d ]*(?:[.,]\d+)?\s*(?:руб(?:лей|ля|ль)?\.?|₽|RUB)(?!\w)',re.I)
CURRENT=re.compile(r'\b(?:сейчас|сегодня|нынешн\w*|текущ\w*|действующ\w*)\b',re.I)
EXTRA=re.compile(r'\b(?:адрес\w*|телефон\w*|контакт\w*|зарплат\w*|парол\w*|логин\w*|секрет\w*|как\s+(?:подать|оформить|поступать|перевестись))\b',re.I)
ALL=re.compile(r'\b(?:все\s+(?:групп\w*|форм\w*|профил\w*|строк\w*)|по\s+кажд\w*|суммарн\w*|в\s+сумме|сумму\s+по|общий\s+итог|совокупн\w*)\b',re.I)
FORM=r'(?:Очно-\s*заочная|Очная|Заочная)'
LEVEL=r'(?:бакалавриат|магистратура|специалитет|среднее профессиональное образование)'
INTAKE=re.compile(r'(?m)^('+CODE+r')\s*\n((?:[^\n]+\n){1,5}?)\s*('+LEVEL+r')\s*\n('+FORM+r')\s*\n(\d+)\s*\n(\d+)\s*\n(\d+)\s*\n(\d+)\s*\n(\d+(?:[,.]\d+)?)\s*(?=\n|$)',re.I)
def norm(s):return ' '.join(s.casefold().replace('ё','е').split())
def parsed_date(s):
 try:return dt.datetime.strptime(s,'%d.%m.%Y' if len(s.split('.')[-1])==4 else '%d.%m.%y').date()
 except ValueError:return None
def row_groups(t):
 # Explicit source schedule structure; each row begins with a code and a group.
 pat=re.compile(r'(?m)^('+CODE+r')\s*\n([а-яА-ЯёЁa-zA-Z]+-\d{2}-\d+)\s*\n')
 rr=list(pat.finditer(t));out=[]
 for i,m in enumerate(rr):
  end=rr[i+1].start() if i+1<len(rr) else len(t)
  # Repeated page headers / unrelated code boundary must not be consumed.
  x=t[m.end():end];other=re.search(r'(?m)^'+CODE+r'\s*\n|(?m:^\s*Шифр\s*$)',x)
  if other:end=m.end()+other.start();x=x[:other.start()]
  lines=[z.strip() for z in x.splitlines() if z.strip()]
  if len(lines)<6:continue
  # Exact end of row: defense date(s), room, time, qualification date.
  if not re.fullmatch(DATE,lines[-1]) or not re.fullmatch(r'\d{1,2}:\d{2}',lines[-2]) or not re.fullmatch(r'\d+-[\w(), .-]+',lines[-3]):continue
  dates=[];j=len(lines)-4
  while j>=0 and re.fullmatch(DATE,lines[j]):
   d=parsed_date(lines[j])
   if not d:break
   dates.append(d);j-=1
  if not dates:continue
  out.append(dict(code=m[1],group=m[2],dates=tuple(sorted(dates)),start=m.start(),end=end))
 return out
class EvidenceScopeGuard:
 def __init__(self,v,as_of,allowed_source_ids=None):
  self.v=v;self.as_of=as_of
  if not isinstance(as_of,dt.date):raise TypeError('explicit snapshot date required')
  self.allowed=None if allowed_source_ids is None else frozenset(allowed_source_ids)
 def full_source(self,sid):
  if self.allowed is not None and sid not in self.allowed:return None
  m=self.v.s.get(sid);ss=self.v.guard.safe_segments.get(sid,[])
  if not m or not m.get('public_snapshot_prior_audit') or len(ss)!=1 or sid in self.v.guard.blocked_ranges:return None
  a,b,t,rev=ss[0]
  if a!=0 or b!=len(t) or rev!=m['exact_full_source_sha256'] or H(t)!=rev:return None
  if self.v.cg.risks(t) or self.v.cg.risks(m['url']):return None
  return t,'sha256:'+rev,m['title']
 def span(self,sid,s,a,b):
  t,rev,_=s
  if not 0<=a<b<=len(t):return None
  return dict(source_id=sid,revision=rev,start=a,end=b,text=t[a:b])
 def package(self,route,status,answer,spans):
  if not spans or any(x is None for x in spans):return None
  uniq={(x['source_id'],x['start'],x['end']):x for x in spans};sp=list(uniq.values())
  if len(sp)>8 or sum(len(x['text']) for x in sp)>9000:return None
  e=[dict(id='S'+str(i+1),document=self.v.s[x['source_id']]['title'][:160],source_path=self.v.s[x['source_id']]['url'].split('/')[-1][:115],text=x['text']) for i,x in enumerate(sp)]
  p=self.v._anchored(e,sp)
  if not p or self.v.cg.risks(answer):return None
  a=dict(status=status,answer=answer,sources=[x['id'] for x in e] if status=='answer' else [],proof=[dict(id=x['id'],quote=x['text']) for x in e] if status=='answer' else [])
  if not strict_schema(a):return None
  if status=='answer':return self.v._direct(route,a,e,p)
  return dict(mode='direct',route=route,result=a,evidence=e,provenance=p)
 def access(self,q,sid,s):
  t,rev,title=s;n=norm(q)
  if not (re.search(r'\b(?:объявлени\w*|страниц\w*|публикаци\w*|сообщени\w*)\b',n) and re.search(r'\b(?:доказыва\w*|подтвержда\w*|означа\w*|следует|можно\s+ли\s+считать)\b',n) and re.search(r'\b(?:продл\w*|действ\w*|доступ\w*)\b',n)):return None
  if not re.search(r'тестов\w* доступ',t,re.I):return None
  # Resource must be explicitly named; do not bind dates from another vendor.
  latin={z.casefold() for z in re.findall(r'[A-Za-z][A-Za-z0-9-]{2,}',q)}-{'https','http','www'}
  if not latin or not all(z in norm(t[:400]) for z in latin):return None
  ms=list(re.finditer(r'(?im)^\s*Срок доступа:\s*с\s*('+DATE+r')\s*(?:до|по|[-–—])\s*('+DATE+r')\s*(?:г\.?|года)?\.?\s*$',t))
  if len(ms)!=1:return None
  m=ms[0];lo,hi=map(parsed_date,m.groups())
  if not lo or not hi or lo>hi:return None
  explicit=re.search(r'\b(?:до|на|по)\s+('+DATE+r')',n)
  target=parsed_date(explicit[1]) if explicit else self.as_of if CURRENT.search(n) else None
  if target is None or target<=hi:return None
  if re.search(r'\b(?:продл\w*|продле\w*)\b',t,re.I):return None
  ans=f'Нет, это объявление подтверждает только тестовый доступ с {lo:%d.%m.%Y} по {hi:%d.%m.%Y}. Продление или доступ на {target:%d.%m.%Y} из него не следует; это не доказывает, что доступ сейчас отсутствует.'
  # Include title and exact interval, not guessed source dates.
  return self.package('scope_access_window','answer',ans,[self.span(sid,s,0,t.index('\n')),self.span(sid,s,m.start(),m.end())])
 def calculator(self,q,sid,s):
  t,_,title=s;n=norm(q)
  if not ('калькулятор' in norm(title) and 'калькулятор' in n and re.search(r'\b(?:конкретн\w*|точн\w*|мо[еёюя]|личн\w*)\b',n) and re.search(r'\b(?:сумм\w*|размер\w*|результат\w*|сколько)\b',n) and re.search(r'\b(?:сним\w*|страниц\w*|шаблон\w*|из\s+текста)\b',n)):return None
  if re.search(r'\d',n) or len(t)>3000:return None
  placeholders=re.findall(r'\{\{[^{}]+\}\}',t)
  if len(set(placeholders))<3 or not re.search(r'(?:Итого|Результат|Сумма)\s*\{\{[^{}]+\}\}',t,re.I) or MONEY.search(t):return None
  return self.package('scope_unfilled_calculator','insufficient','В этом текстовом снимке видны незаполненные поля и шаблон итогового значения, а не ваш рассчитанный результат. Нужен заполненный калькулятор или исходные данные.',[self.span(sid,s,0,len(t))])
 def price(self,q,sid,s):
  t,_,title=s;n=norm(q)
  if not (re.search(r'\b(?:базов\w*|обычн\w*|разов\w*|стандартн\w*)\b',n) and re.search(r'\b(?:цен\w*|стоимост\w*|тариф\w*)\b',n) and re.search(r'\b(?:страниц\w*|сним\w*|из\s+текста)\b',n)):return None
  if 'бассейн' not in norm(title) or not re.search(r'бассейн|фок',n) or re.search(r'\b(?:инвалид\w*|овз|сопровождающ\w*)\b',n):return None
  # Full page verified; all numeric money mentions must be in explicit
  # surcharge/penalty clause(s), never a base tariff. Preserve text link.
  price=list(MONEY.finditer(t));menu=list(re.finditer(r'(?im)^Прейскурант[^\n]*$',t))
  if not price or len(menu)!=1:return None
  sp=[self.span(sid,s,menu[0].start(),menu[0].end())];values=[]
  for m in price:
   start=max(t.rfind('.',0,m.start()),t.rfind('\n',0,m.start()))+1;end=t.find('.',m.end());end=t.find('\n',m.end()) if end<0 else end+1
   end=len(t) if end<0 else end
   sent=t[start:end]
   if not re.search(r'доплат\w*|просроч\w*|штраф\w*|пен[ия]',sent,re.I):return None
   sp.append(self.span(sid,s,start,end));values.append(m.group().strip())
  ans='В самом текстовом снимке базовая цена обычного посещения не указана; приведён прейскурант. '+', '.join(values)+' относится к доплате, а не к базовому тарифу. Нужен сам прейскурант.'
  return self.package('scope_fee_not_base','insufficient',ans,sp)
 def overlaps(self,q,sid,s):
  t,_,title=s;n=norm(q)
  if not (re.search(r'\b(?:сложи\w*|суммир\w*|сумм\w*)\b',n) and re.search(r'\b(?:разн\w*|уникальн\w*|отдельн\w*|непересекающ\w*)\b',n) and re.search(r'\b(?:помещени\w*|комнат\w*)\b',n) and re.search(r'общежити\w*',n) and re.search(r'общежити\w*',norm(title))):return None
  if not (re.search(r'инвалид\w*|овз',n) and re.search(r'сем[ьиь]\w*',n)):return None
  if re.search(r'\b(?:пересечен\w*|взаимоисключ\w*|не\s+пересека\w*|уникальн\w*)\b',t,re.I):return None
  head=list(re.finditer(r'(?im)^Наименования показателя\s*\|\s*Общежития\s*\|\s*Интернаты\s*$',t))
  if len(head)!=1:return None
  rows=[]
  for pat in (r'(?im)^Количество[^\n]*помещени[^\n]*(?:инвалид|ограниченными возможностями)[^\n]*\n(\d+)\s*\n(\d+)\s*$',r'(?im)^Количество[^\n]*помещени[^\n]*сем[ьи][^\n]*\n(\d+)\s*\n(\d+)\s*$'):
   rr=list(re.finditer(pat,t))
   if len(rr)!=1:return None
   rows.append(rr[0])
  if rows[0].start()==rows[1].start():return None
  a,b=[int(m[1]) for m in rows]
  # Counts are marginal attributes, not a proof of disjoint sets.
  ans=f'Нет. В общежитиях указано {a} помещений для людей с инвалидностью/ОВЗ и {b} для студенческих семей. Таблица не устанавливает, пересекаются ли категории, поэтому {a+b} разных помещений из этих двух чисел не следует.'
  return self.package('scope_marginal_overlap','answer',ans,[self.span(sid,s,head[0].start(),head[0].end()),*[self.span(sid,s,m.start(),m.end()) for m in rows]])
 def schedule(self,q,sid,s):
  t,_,title=s;n=norm(q)
  if not ('гиа' in n and re.search(r'защит\w*',n) and re.search(r'расписани\w*',n) and re.search(r'групп\w*',n) and re.search(r'не\s+(?:указ\w*|назва\w*|зна\w*)|неизвест\w*',n) and not ALL.search(n) and not self.v.group_keys(q,self.v.gate.prefixes)):return None
  cs=list(dict.fromkeys(re.findall(CODE,n)));years=list(dict.fromkeys(re.findall(r'\b20\d{2}\b',n)))
  if len(cs)!=1 or len(years)!=1 or years[0] not in title or 'гиа' not in norm(title):return None
  rr=[x for x in row_groups(t) if x['code']==cs[0]]
  if len(rr)<2 or len({x['group'] for x in rr})!=len(rr) or len({x['dates'] for x in rr})<2:return None
  # Distinct dates for at least two groups. No arbitrary single-row answer.
  first=rr[0];other=next(x for x in rr[1:] if x['dates']!=first['dates'])
  head_end=re.search(r'(?m)^'+CODE+r'\s*$',t).start()
  header=t[:head_end]
  if not ('Защита' in header and 'Группа' in header and 'квалифи' in header):return None
  return self.package('scope_schedule_group','clarify','Уточните группу (и при необходимости профиль): в указанном расписании ГИА у этого направления есть группы с разными датами защиты.',[self.span(sid,s,0,head_end),self.span(sid,s,first['start'],first['end']),self.span(sid,s,other['start'],other['end'])])
 def intake(self,q,sid,s):
  t,_,title=s;n=norm(q)
  if not ('результат' in n and 'прием' in n and 'профил' in n and 'форм' in n and re.search(r'не\s+(?:указ\w*|назва\w*|зна\w*)|неизвест\w*',n) and re.search(r'федеральн\w*|бюджет\w*',n) and re.search(r'договор\w*|платн\w*',n) and not ALL.search(n)):return None
  cs=list(dict.fromkeys(re.findall(CODE,n)));years=list(dict.fromkeys(re.findall(r'\b20\d{2}\b',n)))
  if len(cs)!=1 or len(years)!=1 or norm(title)!=f'результаты приема {years[0]}' or re.search(r'\b(?:заочн\w*|очн\w*)\b',n):return None
  rr=[m for m in INTAKE.finditer(t) if m[1]==cs[0]]
  if len(rr)<3:return None
  names=[norm(m[2]) for m in rr];forms=[norm(m[4]).replace('- ','-') for m in rr];vals=[(int(m[5]),int(m[8])) for m in rr]
  if len(set(zip(names,forms)))!=len(rr) or len(set(names))<2 or len(set(forms))<2 or len(set(vals))<2:return None
  # Independently demonstrate each missing dimension changes requested values.
  pairs=[]
  for dims,other in ((names,forms),(forms,names)):
   p=next(((i,j) for i in range(len(rr)) for j in range(i+1,len(rr)) if dims[i]!=dims[j] and other[i]==other[j] and vals[i]!=vals[j]),None)
   if p is None:return None
   pairs.extend(p)
  first_code=re.search(r'(?m)^'+CODE+r'\s*$',t)
  if not first_code:return None
  header=t[:first_code.start()]
  if not all(z in norm(header) for z in ('федерального бюджета','физических','юридически')):return None
  return self.package('scope_intake_profile_form','clarify','Уточните профиль и форму обучения: в опубликованных результатах приёма для этого кода есть разные строки, и числа федеральных и договорных мест различаются.',[self.span(sid,s,0,first_code.start()),*[self.span(sid,s,rr[i].start(),rr[i].end()) for i in sorted(set(pairs))]])
 def propose(self,q,selected):
  # Narrow new routes are disabled unless explicitly invoked. V10 preserved.
  if not selected or selected.get('mode')!='model' or selected.get('route')=='group_exact' or EXTRA.search(q) or self.v.cg.risks(q) or q.count('?')>2:return None
  pr=selected.get('provenance',[])
  if not pr or not self.v.guard.check_spans(pr):return None
  if self.allowed is not None and any(x['source_id'] not in self.allowed for x in pr):return None
  # Only audited sources already found by normal retrieval. Multiple plausible
  # proposals or differing revisions -> fail closed, never choose by qid.
  out=[]
  for sid in dict.fromkeys(x['source_id'] for x in pr):
   s=self.full_source(sid)
   if s is None:continue
   for route in (self.access,self.calculator,self.price,self.overlaps,self.schedule,self.intake):
    r=route(q,sid,s)
    if r:out.append(r)
  return out[0] if len(out)==1 else None
