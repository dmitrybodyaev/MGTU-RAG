"""Strict, owner-local deterministic calendar intersection route.

Source parser accepts only a complete verified annual programme schedule with
explicit row numbers, programme name, hours, and start/end dates. Query routing
uses the natural-language question and exact programme labels, never gold.
"""
import collections, datetime as dt, hashlib, re

def sha(t): return hashlib.sha256(t.encode()).hexdigest()

def label(t):
    t=' '.join(t.casefold().replace('ё','е').replace('«','').replace('»','').replace('"','').split())
    return re.sub(r'\s*[-–—]\s*','-',t).strip()

ROW = re.compile(r'(?m)^\s*(\d{1,3})\.\s*$')
DATE = re.compile(r'^\s*с\s+(\d{2}\.\d{2}\.\d{4})\s*(?:г\.)?\s+по\s+(\d{2}\.\d{2}\.\d{4})\s*(?:г\.)?\s*$',re.I)

def parse_table(source_id, meta, text):
    rev=meta['exact_full_source_sha256']
    if sha(text)!=rev or meta.get('category') not in ('EDUCATION','ADMIN_NORM','ADMIN_LOOKUP','INSTITUTION_LOOKUP'):
        return []
    starts=list(ROW.finditer(text))
    if not starts: return []
    header=text[:starts[0].start()]
    h=' '.join(header.casefold().split())
    if not all(x in h for x in ('план-график','профессиональной переподготовки','горизонт','2015-2017','название программы','кол-во часов','сроки обучения')):
        return []
    if [int(x[1]) for x in starts]!=list(range(1,len(starts)+1)):
        return []
    rows=[]
    for i,m in enumerate(starts):
        a,b=m.start(),starts[i+1].start() if i+1<len(starts) else len(text)
        raw=text[a:b]
        fields=[x.strip() for x in text[m.end():b].splitlines() if x.strip()]
        if len(fields)<3 or not re.fullmatch(r'\d{1,5}',fields[-2]):return []
        d=DATE.fullmatch(fields[-1])
        if not d:return []
        try:start,end=(dt.datetime.strptime(x,'%d.%m.%Y').date() for x in d.groups())
        except ValueError:return []
        if start>end or int(fields[-2])<=0:return []
        title=' '.join(fields[:-2]);key=label(title)
        if not key:return []
        rows.append(dict(source_id=source_id,revision='sha256:'+rev,url=meta['url'],title=meta['title'],programme=title,key=key,number=int(m[1]),hours=int(fields[-2]),start=start,end=end,quote=raw,offset=a,stop=b,header=header,header_offset=0,header_stop=starts[0].start()))
    return rows

def tables_from_corpus(s,h,d,segments):
    out=[]
    for sid,a,b,text,parts in segments(h,d):
        if a!=0:continue
        meta=s[sid]
        if b!=len(text):continue
        out.extend(parse_table(sid,meta,text))
    return out

def quoted_labels(t):
    # Balanced top-level delimiters permit archival title quotes inside labels.
    n=0;start=None;out=[]
    for i,c in enumerate(t):
        if c=='«':
            if n==0:start=i+1
            n+=1
        elif c=='»':
            if n==0:return []
            n-=1
            if n==0:out.append(t[start:i])
    return out if not n else []

def lookup(rows, question):
    q=' '.join(question.casefold().replace('ё','е').split())
    if not ('архив' in q and 'переподготов' in q and 'горизонт' in q
            and re.search(r'2015\s*[-–—]\s*2017',q)
            and re.search(r'календарн|пересеч',q)):
        return dict(status='fallback',reason='unsupported_scope')
    if re.search(r'сейчас|сегодня|текущ|нынешн|следующ(?:ий|ем)\s+год',q):
        return dict(status='fallback',reason='historical_only')
    # Narrow whole-question grammar. Extra requests and partial intent never
    # get an answer that silently drops a requested component.
    m=re.fullmatch(r'по архивному плану переподготовки идпо «горизонт» за 2015\s*[-–—]\s*2017 годы совмещались ли по календарным периодам программы (.+)\? укажи границы пересечения и объясни, можно ли (?:из этого утверждать конфликт часов конкретных занятий|установить конфликт часов занятий)\.',q)
    if not m:return dict(status='fallback',reason='unsupported_full_intent')
    labels=quoted_labels(m[1])
    if len(labels)!=2 or label(labels[0])==label(labels[1]) or m[1]!=f'«{labels[0]}» и «{labels[1]}»':
        return dict(status='fallback',reason='need_two_distinct_labels')
    matched=[[r for r in rows if r['key']==label(x)] for x in labels]
    if any(len(x)!=1 for x in matched):
        return dict(status='fallback',reason='ambiguous_or_missing_programme')
    a,b=(x[0] for x in matched)
    if (a['source_id'],a['revision'])!=(b['source_id'],b['revision']):
        return dict(status='fallback',reason='different_archive_views')
    lo=max(a['start'],b['start']);hi=min(a['end'],b['end'])
    fmt=lambda x:x.strftime('%d.%m.%Y')
    overlap=lo<=hi
    if overlap:
        answer=f'Да, календарные периоды пересекались с {fmt(lo)} по {fmt(hi)} включительно.'
    else:
        answer='Нет, указанные календарные периоды не пересекались.'
    answer+=' График указывает периоды реализации программ, а не часы занятий; из него нельзя установить конфликт конкретных уроков.'
    # Exact evidence only, not a computed/model-generated quote.
    evidence=[
        dict(id='S1',text=a['header'],source_id=a['source_id'],revision=a['revision'],url=a['url'],start=a['header_offset'],end=a['header_stop']),
        *[dict(id='S'+str(i),text=r['quote'],source_id=r['source_id'],revision=r['revision'],url=r['url'],start=r['offset'],end=r['stop']) for i,r in enumerate((a,b),2)]
    ]
    return dict(status='exact_calendar_intersection',overlap=overlap,intersection_start=fmt(lo) if overlap else None,intersection_end=fmt(hi) if overlap else None,evidence=evidence,
                result=dict(status='answer',answer=answer,sources=[e['id'] for e in evidence],proof=[dict(id=e['id'],quote=e['text']) for e in evidence]))
