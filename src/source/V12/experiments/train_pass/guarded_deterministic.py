"""V9-dev adapter: guard frozen source material and deterministic narrow routes.
No training gold, question IDs, weights modification, or network.
"""
import collections, hashlib
import credential_guard as cg
import dpo_calendar_route as dpo
import denominator_route as denom

class GuardedDeterministic:
    def __init__(self,s,h,d,segments):
        self.blocked,self.guard_receipt=cg.blocked_chunks(h,d,segments)
        self.safe_segments=collections.defaultdict(list)
        self.blocked_ranges=collections.defaultdict(list)
        for u in self.blocked:
            r=h[u]
            self.blocked_ranges[r['source_id']].append((r['start'],r['end']))
        for sid,a,b,text,parts in segments(h,d):
            self.safe_segments[sid].append((a,b,text,s[sid]['exact_full_source_sha256']))
        self.dpo=dpo.tables_from_corpus(s,h,d,segments)
        self.denom=denom.tables_from_corpus(s,h,d,segments)

    def check_spans(self,spans):
        if cg.blocked_labels(spans):return False
        for e in spans:
            sid=e.get('source_id',e.get('sid'))
            if not sid:return False
            a,b=e['start'],e['end'];t=e['text']
            if any(l<b and a<r for l,r in self.blocked_ranges.get(sid,[])):return False
            candidates=self.safe_segments.get(sid,[])
            if not any(l<=a and b<=r and text[a-l:b-l]==t and (not e.get('revision') or e['revision']=='sha256:'+rev) for l,r,text,rev in candidates):return False
        return True

    def route(self,question):
        routes=[dpo.lookup(self.dpo,question),denom.lookup(self.denom,question)]
        exact=[r for r in routes if r['status'] in {'exact_calendar_intersection','exact_separate_denominators'}]
        if len(exact)!=1:return None
        r=exact[0]
        if not self.check_spans(r['evidence']):return None
        return r

    def patch_index(self,idx,group):
        """In-memory only; call for fresh V9 object, not frozen V8.
        No mutation of the original DB, corpus or vector files."""
        cg.apply_index_guard(idx,self.blocked)
        cg.guard_group(group)

    def audit_fallback(self, result, provenance):
        """Caller must fail closed on unsafe output. Do not silently redact proof.
        A caller may rerank/repack from guarded sources, or return insufficient."""
        spans=provenance['candidate']
        if not self.check_spans(spans):return False
        if cg.blocked_labels(result['evidence']):return False
        return True
