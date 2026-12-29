"""V3 experimental scope guard, separate from V1/V2 and V10.
Fail closed for all-group/aggregate scope, normalize intent morphology.
Single explicit access-end date also supported without inferring start.
"""
import re
from evidence_scope_guard_v2 import EvidenceScopeGuardV2
from evidence_scope_guard_v1 import DATE,CURRENT,parsed_date,norm
ENUM=re.compile(r'\b(?:все(?:х|м|ми)?\s+(?:\w+\s+){0,2}(?:групп\w*|форм\w*|профил\w*|строк\w*)|кажд\w*\s+(?:из\s+)?(?:групп\w*|форм\w*|профил\w*)|по\s+(?:группам|формам|профилям)|перечисл\w*|список\s+(?:групп\w*|форм\w*|профил\w*)|раздельн\w*|суммарн\w*|совокупн\w*|в\s+общей\s+сложности|пример\w*|люб\w*\s+(?:групп\w*|форм\w*|профил\w*))\b',re.I)
class EvidenceScopeGuardV3(EvidenceScopeGuardV2):
 def price(self,q,sid,s):
  if re.search(r'ограниченн\w*\s+возможност\w*|льгот\w*|бесплатн\w*',norm(q)):return None
  return super().price(q,sid,s)
 def calculator(self,q,sid,s):
  if re.search(r'пример\w*|гипотетическ\w*|условн\w*\s+расчет',norm(q)):return None
  return super().calculator(q,sid,s)
 def schedule(self,q,sid,s):
  if ENUM.search(norm(q)):return None
  return super().schedule(q,sid,s)
 def intake(self,q,sid,s):
  if ENUM.search(norm(q)):return None
  return super().intake(q,sid,s)
 def overlaps(self,q,sid,s):
  # Intent-only normalization; original text/coordinates unchanged.
  return super().overlaps(re.sub(r'\bразличн\w*\b','разных',q,flags=re.I),sid,s)
 def access(self,q,sid,s):
  r=super().access(q,sid,s)
  if r:return r
  t,rev,title=s;n=norm(q)
  if not (re.search(r'\b(?:объявлени\w*|страниц\w*|публикаци\w*|сообщени\w*)\b',n) and re.search(r'\b(?:доказыва\w*|подтвержда\w*|означа\w*|следует|можно\s+ли\s+считать)\b',n) and re.search(r'\b(?:продл\w*|действ\w*|доступ\w*)\b',n)):return None
  if re.search(r'как (?:войти|зарегистрир\w*|оформ\w*)|какие (?:журнал\w*|книг\w*)|стоимост\w*|сколько стоит',n):return None
  if not re.search(r'тестов\w* доступ',t,re.I):return None
  names={z.casefold() for z in re.findall(r'[A-Za-z][A-Za-z0-9-]{2,}',q)}-{'https','http','www'}
  if not names or not all(z in norm(title) for z in names):return None
  ms=list(re.finditer(r'(?im)^\s*Срок доступа:\s*до\s*('+DATE+r')\s*(?:г\.?|года)?\.?\s*$',t))
  if len(ms)!=1 or len(re.findall(r'(?im)^\s*Срок доступа:',t))!=1 or re.search(r'\b(?:продл\w*|продле\w*)\b',t,re.I):return None
  m=ms[0];hi=parsed_date(m[1]);explicit=re.search(r'\b(?:до|на|по)\s+('+DATE+r')',n)
  target=parsed_date(explicit[1]) if explicit else self.as_of if CURRENT.search(n) else None
  if hi is None or target is None or target<=hi:return None
  ans=f'Нет, в объявлении срок тестового доступа указан только до {hi:%d.%m.%Y}. Оно не подтверждает продление или доступ на {target:%d.%m.%Y}; это не означает доказанного отсутствия доступа сейчас.'
  return self.package('scope_access_end_only','answer',ans,[self.span(sid,s,0,t.index('\n')),self.span(sid,s,m.start(),m.end())])
