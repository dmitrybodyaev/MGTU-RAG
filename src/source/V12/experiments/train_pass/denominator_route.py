"""Conservative owner-local cross-table arithmetic for disjoint denominators.

Never equates the count of graduates without recorded employment with vacancies
or unemployment. All six exact evidence spans bind source version and columns.
"""
import datetime as dt, hashlib, re, unicodedata

def sha(t):return hashlib.sha256(t.encode()).hexdigest()
def norm(t):
    return ' '.join(unicodedata.normalize('NFKC',t).casefold().replace('ё','е').replace('‑','-').replace('–','-').split())
CODE=re.compile(r'\d{2}\.\d{2}\.\d{2}')
DATE=re.compile(r'обновлено:\s*(\d{1,2})\s+(января|февраля|марта|апреля|мая|июня|июля|августа|сентября|октября|ноября|декабря)\s+(\d{4})')
MONTHS='января февраля марта апреля мая июня июля августа сентября октября ноября декабря'.split()
FORMS={'очная','заочная','очно-заочная'}
SECTIONS={'бакалавриат':'03','специалитет':'05','магистратура':'04'}

def lines_with_offsets(text):
    return [(m.start(),m.end(),m.group().strip()) for m in re.finditer(r'[^\n]+',text) if m.group().strip()]

def parse_table(source_id,meta,text):
    sha0=meta['exact_full_source_sha256']
    if sha(text)!=sha0 or meta.get('category') not in ('EDUCATION','ADMIN_NORM','ADMIN_LOOKUP','INSTITUTION_LOOKUP'):return []
    title=norm(meta['title'])
    kind='employment' if title.startswith('информация о трудоустройстве выпускников') else 'transfer' if title.startswith('вакантные места для приема (перевода)') else None
    if not kind:return []
    ls=lines_with_offsets(text);dates=[]
    for a,b,t in ls[:15]:
        m=DATE.fullmatch(norm(t))
        if m:
            try: d=dt.date(int(m[3]),MONTHS.index(m[2])+1,int(m[1])).strftime('%d.%m.%Y')
            except ValueError:return []
            dates.append((a,b,d))
    if len(dates)!=1:return []
    da,db,date=dates[0]
    headers=[]
    for i,(_,_,t) in enumerate(ls):
        x=list(map(norm,t.split('|')))
        if not x[0].startswith('код, шифр'):continue
        if kind=='employment' and len(x)==6 and x[-2:]==['количество выпускников','количество трудоустроенных выпускников'] and i>0 and norm(ls[i-1][2])=='во':
            headers.append((i,'во'))
        if kind=='transfer' and len(x)==10 and x[4:6]==['курс','форма обучения'] and all(s in x[j] for j,s in [(6,'федерального бюджета'),(7,'субъектов российской федерации'),(8,'местных бюджетов'),(9,'физических и (или) юридических лиц')]) and i>0:
            headers.append((i,norm(ls[i-1][2])))
    out=[]
    for ix,(header,section) in enumerate(headers):
        if kind=='transfer' and section not in SECTIONS:continue
        stop=headers[ix+1][0] if ix+1<len(headers) else len(ls)
        stride=6 if kind=='employment' else 10
        # Require a full row with code at the first field; never shift columns.
        for i in range(header+1,stop-stride+1):
            part=ls[i:i+stride];fields=[x[2] for x in part]
            code=fields[0]
            if not CODE.fullmatch(code):continue
            if kind=='employment':
                if not all(x.isdecimal() for x in fields[4:]) or not 0<=int(fields[5])<=int(fields[4]):continue
                level={'03':'бакалавриат','04':'магистратура','05':'специалитет'}.get(code.split('.')[1])
                if level!=norm(fields[1]):continue
                nums={'graduates':int(fields[4]),'employed':int(fields[5])}
            else:
                if code.split('.')[1]!=SECTIONS[section] or section not in norm(fields[2]) or not fields[4].isdecimal() or not 1<=int(fields[4])<=8 or norm(fields[5]) not in FORMS or not all(x.isdecimal() for x in fields[6:]):continue
                nums={'course':int(fields[4]),'form':norm(fields[5]),'federal':int(fields[6]),'regional':int(fields[7]),'local':int(fields[8]),'contract':int(fields[9])}
            a,b=part[0][0],part[-1][1];ha,hb=ls[header-1][0],ls[header][1]
            out.append(dict(kind=kind,source_id=source_id,revision='sha256:'+sha0,url=meta['url'],title=meta['title'],date=date,section=section,code=code,profile=norm(fields[3]),numbers=nums,row=(a,b,text[a:b]),header=(ha,hb,text[ha:hb]),snapshot=(da,db,text[da:db])))
    return out

def tables_from_corpus(s,h,d,segments):
    out=[]
    for sid,a,b,text,parts in segments(h,d):
        if a==0 and b==len(text):out.extend(parse_table(sid,s[sid],text))
    return out

QUERY=re.compile(r'подруга смешала две таблицы мгту для «([^»]+)» \((\d{2}\.\d{2}\.\d{2})\): решила, что число выпускников без отметки о трудоустройстве показывает, сколько мест можно получить переводом\. по отчету от (\d{2}\.\d{2}\.\d{4}) посчитай именно разницу выпускников и учтенных как трудоустроенные\. что отдельно показывает строка о федеральном бюджете для перевода на (\d)-й курс \((очная|заочная|очно-заочная) форма\) от (\d{2}\.\d{2}\.\d{4})\?')

def lookup(rows,question):
    m=QUERY.fullmatch(norm(question))
    if not m:return dict(status='fallback',reason='unsupported_intent')
    profile,code,d1,course,form,d2=m.groups()
    try:
        for x in (d1,d2):dt.datetime.strptime(x,'%d.%m.%Y')
    except ValueError:return dict(status='fallback',reason='invalid_date')
    emp=[r for r in rows if r['kind']=='employment' and (r['profile'],r['code'],r['date'])==(profile,code,d1)]
    tr=[r for r in rows if r['kind']=='transfer' and (r['profile'],r['code'],r['date'],r['numbers']['course'],r['numbers']['form'])==(profile,code,d2,int(course),form)]
    if len(emp)!=1 or len(tr)!=1:return dict(status='fallback',reason='missing_or_ambiguous_binding')
    e,t=emp[0],tr[0]
    if e['source_id']==t['source_id']:return dict(status='fallback',reason='must_be_distinct_denom_sources')
    a,b=e['numbers']['graduates'],e['numbers']['employed'];v=t['numbers']['federal']
    evidence=[]
    for r in (e,t):
        for kind in ('snapshot','header','row'):
            lo,hi,tx=r[kind]
            evidence.append(dict(id='S'+str(len(evidence)+1),source_id=r['source_id'],revision=r['revision'],url=r['url'],start=lo,end=hi,text=tx,span_kind=kind))
    answer=(f'В отчёте от {d1}: {a} − {b} = {a-b} выпускников без отметки о трудоустройстве. '
            'Это не число вакантных мест и не доказательство безработицы. '
            f'Отдельно в строке перевода на {course}-й курс ({form}) от {d2} указано {v} мест федерального бюджета; '
            'архивный снимок не гарантирует перевод или наличие места сейчас.')
    return dict(status='exact_separate_denominators',graduates=a,employed=b,difference=a-b,federal_vacancies=v,evidence=evidence,
                result=dict(status='answer',answer=answer,sources=[x['id'] for x in evidence],proof=[dict(id=x['id'],quote=x['text']) for x in evidence]))
