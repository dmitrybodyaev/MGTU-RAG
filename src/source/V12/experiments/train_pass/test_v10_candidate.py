#!/usr/bin/env python3
"""Synthetic composition controls; no real corpus data, no GPU or network."""
import copy,json,unittest
from types import SimpleNamespace
from v10_candidate import V10Candidate,ENC
class Stub:
 def __init__(self):
  self.cg=SimpleNamespace(risks=lambda q:[])
  self.gate=SimpleNamespace(prefixes=[])
 def group_keys(self,q,p):return []
 def _anchored(self,e,pr):
  return pr if len(e)==len(pr) and all(a['id']==b['id'] and a['text']==b['text'] and b.get('safe',True) for a,b in zip(e,pr)) else None
def example(q='Тест',sid='example',mode='model',route='v8_byte_preserved'):
 e=[dict(id='S1',text='a',document='fixture',source_path='fixture')];p=[dict(id='S1',source_id=sid,text='a')]
 return dict(mode=mode,route=route,prompt=ENC(dict(question=q,evidence=e,rules_not_evidence=[])),evidence=e,provenance=p)
def direct(kind,status='clarify',sid='example'):
 z=example(sid=sid,mode='direct',route=kind)
 z['result']=dict(status=status,answer='fixture',sources=['S1'] if status=='answer' else [],proof=[dict(id='S1',quote='a')] if status=='answer' else [])
 return z
def controller(a=None,c=None,g=None,allowed=None,old_sufficient=False):
 z=object.__new__(V10Candidate);z.v=Stub();z.allowed_source_ids=allowed
 z.a=SimpleNamespace(propose=lambda q:a)
 z.c=SimpleNamespace(propose=lambda q:c)
 z.g=SimpleNamespace(propose=lambda q:g,structural_sufficiency=lambda q,r:True,old_sufficient=lambda a,b:old_sufficient)
 return z
class Test(unittest.TestCase):
 def test_byte_identity_no_route(self):
  o=example();self.assertIs(controller().upgrade('Тест',o),o)
 def test_preserve_exact_group_and_old_direct(self):
  z=controller(g=example(route='general_catalog',mode='structured_evidence_only'))
  o=example(route='group_exact');self.assertIs(z.upgrade('Тест',o),o)
  o=direct('old_direct','answer');self.assertIs(z.upgrade('Тест',o),o)
 def test_reject_out_of_scope_proposal(self):
  o=example();g=example(sid='denied',route='general_catalog',mode='structured_evidence_only')
  self.assertIs(controller(g=g,allowed={'example'}).upgrade('Тест',o),o)
  self.assertEqual(controller(allowed={'another'}).upgrade('Тест',o)['route'],'v10_unsafe_existing')
 def test_direct_ambiguity_only(self):
  a=direct('clarify_catalog');a.update(missing=['form'],options={'form':['a','b']});o=example()
  self.assertIs(controller(a=a).upgrade('Тест',o),a)
  self.assertIs(controller(a=a,g=example()).upgrade('Тест',o),o)
 def test_calendar_requires_same_spans_and_fields(self):
  o=example();c=direct('general_calendar_direct','answer');c['typed_fields']={'overlap':True}
  g=example(route='general_calendar',mode='structured_evidence_only');g['typed_fields']={'overlap':True}
  self.assertIs(controller(c=c,g=g).upgrade('Тест',o),c)
  self.assertIs(controller(c=c).upgrade('Тест',o),o)
  g['typed_fields']={'overlap':False};self.assertIs(controller(c=c,g=g).upgrade('Тест',o),o)
 def test_evidence_only_same_rules(self):
  o=example();p=json.loads(o['prompt']);p['rules_not_evidence']=[{'id':'R1','procedure':'fixture'}];o['prompt']=ENC(p)
  g=example(route='general_catalog',mode='structured_evidence_only');g['evidence'][0]['text']='b';g['provenance'][0]['text']='b'
  self.assertEqual(json.loads(controller(g=g).upgrade('Тест',o)['prompt'])['rules_not_evidence'],p['rules_not_evidence'])
  self.assertIs(controller(g=g,old_sufficient=True).upgrade('Тест',o),o)
 def test_unrelated_domain_and_literal_guard(self):
  q='Тест, где общежитие?';o=example(q);g=example(route='general_catalog',mode='structured_evidence_only')
  self.assertIs(controller(g=g).upgrade(q,o),o)
  o=direct('bad','answer');o['result']['proof'][0]['quote']='invented'
  self.assertEqual(controller().upgrade('Тест',o)['route'],'v10_unsafe_existing')
if __name__=='__main__':unittest.main()
