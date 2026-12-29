"""V2 separately frozen scope guard: morphological category binding, mixed ask rejection.
V1 remains unchanged. No runtime gold, no new model calls.
"""
import re
from evidence_scope_guard_v1 import EvidenceScopeGuard,norm
FAMILY=r'сем(?:ья|ьи|ью|ьям|ьями|ьях|ей|ейн\w*)'
class EvidenceScopeGuardV2(EvidenceScopeGuard):
 def calculator(self,q,sid,s):
  if re.search(r'услови\w* (?:назначен\w*|получен\w*)|как (?:получ\w*|подать)|срок\w* выплат',norm(q)):return None
  return super().calculator(q,sid,s)
 def price(self,q,sid,s):
  if re.search(r'график\w*|расписани\w*|врем\w* работы|режим\w* работы|справк\w*|что взять|что нужно иметь|как запис',norm(q)):return None
  return super().price(q,sid,s)
 def access(self,q,sid,s):
  if re.search(r'как (?:войти|зарегистрир\w*|оформ\w*)|какие (?:журнал\w*|книг\w*)|стоимост\w*|сколько стоит',norm(q)):return None
  return super().access(q,sid,s)
 def overlaps(self,q,sid,s):
  t,_,title=s;n=norm(q)
  if not (re.search(r'\b(?:сложи\w*|суммир\w*|сумм\w*)\b',n) and re.search(r'\b(?:разн\w*|уникальн\w*|отдельн\w*|непересекающ\w*)\b',n) and re.search(r'\b(?:помещени\w*|комнат\w*)\b',n) and re.search(r'общежити\w*',n) and re.search(r'общежити\w*',norm(title))):return None
  if not (re.search(r'инвалид\w*|овз',n) and re.search(r'\b'+FAMILY+r'\b',n)):return None
  if re.search(r'\b(?:пересечен\w*|взаимоисключ\w*|не\s+пересека\w*|уникальн\w*)\b',t,re.I):return None
  if re.search(r'сколько стоит|кому предоставля|как получ|как засел|порядок засел',n):return None
  head=list(re.finditer(r'(?im)^Наименования показателя\s*\|\s*Общежития\s*\|\s*Интернаты\s*$',t))
  if len(head)!=1:return None
  rows=[]
  for pat in (r'(?im)^Количество[^\n]*помещени[^\n]*(?:инвалид|ограниченными возможностями)[^\n]*\n(\d+)\s*\n(\d+)\s*$',r'(?im)^Количество[^\n]*помещени[^\n]*\b'+FAMILY+r'\b[^\n]*\n(\d+)\s*\n(\d+)\s*$'):
   rr=list(re.finditer(pat,t))
   if len(rr)!=1:return None
   rows.append(rr[0])
  if rows[0].start()==rows[1].start():return None
  a,b=[int(m[1]) for m in rows]
  ans=f'Нет. В общежитиях указано {a} помещений для людей с инвалидностью/ОВЗ и {b} для студенческих семей. Таблица не устанавливает, пересекаются ли категории, поэтому {a+b} разных помещений из этих двух чисел не следует.'
  return self.package('scope_marginal_overlap','answer',ans,[self.span(sid,s,head[0].start(),head[0].end()),*[self.span(sid,s,m.start(),m.end()) for m in rows]])
