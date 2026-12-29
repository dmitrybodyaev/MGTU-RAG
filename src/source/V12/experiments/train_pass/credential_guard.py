"""Fail-closed owner-local credential guard. Quarantine entire original chunks.
No secret substring is returned or logged, and no quote is silently modified.
"""
import collections
import re

PATTERNS = {
    'secret_assignment': re.compile(r'''(?iu)(?:парол[ьяюем]|password|passphrase|api[ _-]?key|токен доступа|секретн\w*\s+ключ)\s*(?:(?:[:=]|—|-)\s*|(?:["«„']|(?:укажите|введите|равен|указан|это)\s+))\s*(?:["«„']?)[\w+/=.-]{3,}'''),
    'credential_pair': re.compile(r'(?isu)(?:логин|login|имя пользователя).{0,180}(?:парол[ьяюем]|password)|(?:парол[ьяюем]|password).{0,180}(?:логин|login|имя пользователя)'),
    'url_userinfo': re.compile(r'(?i)https?://[^/\s:@]+:[^/\s@]+@'),
    'private_key': re.compile(r'-----BEGIN (?:RSA |EC |OPENSSH |DSA |ENCRYPTED )?PRIVATE KEY-----'),
    'bearer': re.compile(r'(?i)\bauthorization\s*:\s*bearer\s+\S{12,}'),
}

def risks(text):
    return sorted(k for k, p in PATTERNS.items() if p.search(text))

def blocked_chunks(h, d, segments):
    blocked, sources = set(), set()
    counts = collections.Counter()
    for sid, a, b, text, parts in segments(h, d):
        for kind, pattern in PATTERNS.items():
            for m in pattern.finditer(text):
                lo, hi = max(a, a+m.start()-120), min(b, a+m.end()+240)
                sources.add(sid)
                counts[kind] += 1
                blocked.update(uid for uid in parts if h[uid]['start'] < hi and h[uid]['end'] > lo)
    return blocked, {'blocked_chunks': len(blocked), 'blocked_sources': len(sources), 'risk_groups': dict(counts)}

def apply_index_guard(idx, blocked):
    import numpy as np
    bi = {idx.byid[u] for u in blocked}
    assert len(bi) == len(blocked)
    idx._guard_blocked = bi
    idx.sets = {k: v[np.asarray([int(i) not in bi for i in v], dtype=bool)] for k, v in idx.sets.items()}
    idx.bypos = {k: i for k, i in idx.bypos.items() if i not in bi}
    return idx

def guard_group(gr):
    # Construct GroupRetriever after apply_index_guard, then remove quarantined
    # chunks from its own whole-source reconstruction.
    bi = gr.idx._guard_blocked
    gr.by = {sid: [i for i in inds if i not in bi] for sid, inds in gr.by.items() if any(i not in bi for i in inds)}
    return gr

def blocked_labels(spans):
    # Returns safe metadata only; never returns actual evidence text.
    bad = set()
    by = collections.defaultdict(list)
    for i, span in enumerate(spans):
        if risks(span['text']): bad.add(i)
        by[span.get('source_id',span.get('sid',span.get('source',span.get('source_path',str(i)))))].append(i)
    # Check values split across rendered blocks, even when individually clean.
    for ids in by.values():
        if len(ids)>1 and risks('\n'.join(spans[i]['text'] for i in ids)):
            bad.update(ids)
    return bad

def local_lexical_guard(connection, allowlist):
    """Scan only ACL-admitted lexical records; exclude before FTS rank/limit.
    allowlist values are (canonical_sha, text_sha, source_id).
    Reassemble contiguous source windows; check identical overlaps, quarantine
    entire source on conflicting overlap or hash failure. Use no raw logs.
    """
    import hashlib
    sha = lambda t: hashlib.sha256(t.encode()).hexdigest()
    groups=collections.defaultdict(list)
    bad=set()
    # Caller creates verified TEMP allowed table from receipt before invoking.
    for uid, text in connection.execute('SELECT chunks.uid,chunks.text FROM chunks JOIN allowed ON allowed.uid=chunks.uid AND allowed.canonical_sha=chunks.h'):
        _, text_hash, sid=allowlist[uid]
        if sha(text)!=text_hash:
            bad.add(sid)
            continue
        start=int(uid.rsplit('-',1)[1])
        groups[sid].append((start,start+len(text),text,uid))
    blocked=set()
    for sid, arr in groups.items():
        if sid in bad:
            blocked.update(uid for _,_,_,uid in arr)
            continue
        seg=[]
        conflict=False
        for a,b,t,u in sorted(arr):
            if not seg or a>seg[-1][1]:
                seg.append((a,b,t,[u]));continue
            l,z,old,ids=seg[-1];n=min(b,z)-a
            if old[a-l:a-l+n]!=t[:n]:
                conflict=True;break
            seg[-1]=(l,max(b,z),old+t[n:] if b>z else old,ids+[u])
        if conflict:
            blocked.update(uid for _,_,_,uid in arr);continue
        for l,z,t,ids in seg:
            for p in PATTERNS.values():
                for m in p.finditer(t):
                    lo,hi=max(l,l+m.start()-120),min(z,l+m.end()+240)
                    blocked.update(u for a,b,_,u in arr if a<hi and b>lo)
    # If a hash-corrupt UID was not in groups, quarantine its whole source too.
    blocked.update(u for u,(_,_,sid) in allowlist.items() if sid in bad)
    return blocked
