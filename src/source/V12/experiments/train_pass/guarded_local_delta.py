"""Verify and apply the owner-local UID/hash-only credential quarantine delta.

Call after creating and verifying the TEMP allowed table from the original
allowlist, before any FTS candidate query or optional dense ranking.
"""
import hashlib,json
from pathlib import Path
J=lambda x:json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':'))
H=lambda x:hashlib.sha256(x if isinstance(x,bytes) else x.encode()).hexdigest()

def apply_delta(connection, allow, allowlist_file, delta_file, guard_file):
    p=Path(delta_file);data=json.loads(p.read_bytes())
    digest=data.pop('payload_sha256')
    if H(J(data))!=digest or data['scope']!='owner_local_only_no_reshare' or data['values_retained'] is not False:
        raise ValueError('Guard delta invalid')
    if H(Path(guard_file).read_bytes())!=data['guard_sha256'] or H(Path(allowlist_file).read_bytes())!=data['parent_allowlist_sha256']:
        raise ValueError('Guard parent/implementation mismatch')
    rows=data['blocked_local'];blocked={r['uid'] for r in rows}
    if len(blocked)!=len(rows) or len(rows)!=data['local_count'] or len(rows)!=37:
        raise ValueError('Guard delta count mismatch')
    for r in rows:
        u=r['uid']
        if u not in allow or allow[u][0]!=r['canonical_sha'] or allow[u][1]!=r['text_sha']:
            raise ValueError('Guard row binding mismatch')
    connection.executemany('DELETE FROM temp.allowed WHERE uid=?',((u,) for u in blocked))
    if connection.execute('SELECT count(*) FROM temp.allowed').fetchone()[0]!=len(allow)-len(blocked):
        raise ValueError('Guard temp ACL mismatch')
    safe={u:r for u,r in allow.items() if u not in blocked}
    return safe,{'scope':'owner_local_only_no_reshare','credential_delta_payload_sha256':digest,'allowed_before':len(allow),'allowed_after':len(safe),'quarantined':len(blocked)}
