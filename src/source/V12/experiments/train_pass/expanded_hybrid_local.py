#!/usr/bin/env python3
"""Separate explicit opt-in expanded hybrid CLI. V12/V13 defaults unchanged."""
import argparse,datetime as dt,json,os,pathlib,sys,time
from v12_local import ROOT,code_check,check_data,init_candidate,smoke,OllamaPinned,SYSTEM_SHA,sha,need,output
from expanded_hybrid_runtime import ExpandedHybrid,verify_expanded_inputs,projection_api,file_sha
from expanded_query_encoder import CalibratedExpandedEncoder,verify_references,compare,REF_SHA
from v9_candidate import refusal
from credential_guard import risks
EXP_MANIFEST=ROOT/'EXPANDED_CODE_MANIFEST.json'
def verify_code():
 m=json.loads(EXP_MANIFEST.read_bytes());need(m['scope']=='owner_code_only_no_data' and m['status']=='experimental_opt_in' and not any(m['disabled_experiments'].values()),'Expanded config mismatch')
 for n,h in m['files'].items():need((ROOT/n).is_file() and file_sha(ROOT/n)==h,'Missing or changed expanded code: '+n)
 return m
def upstream(cfg,use13):
 z=init_candidate(cfg)
 if use13:
  from v13_arithmetic_candidate import V13Candidate
  return V13Candidate(z)
 return z
def lightweight_smoke():
 import numpy as np
 smoke()
 a=np.zeros(1024,dtype=np.float32);a[0]=1;b=a.copy();b[0]=0;b[1]=1
 need(compare(a,a,10,10)['passed'] and not compare(a,b,10,10)['passed'] and not compare(a,a,10,11)['passed'],'Calibration comparison canary')
 from expanded_partial_pack import partial_smoke
 partial_smoke()
 print('EXPANDED_CODE_SMOKE_OK; calibration comparison canaries; no sources/model/network')
def summary(sel,include_text=False):
 if sel['kind']=='upstream':
  p=sel['selection'];e=p.get('provenance',[])
  rows=[]
  for x in e:
   r={k:v for k,v in x.items() if k not in ('text','url')}
   if include_text:r.update(text=x.get('text'),url=x.get('url'))
   rows.append(r)
  return dict(kind='upstream',route=p.get('route'),reason=sel['reason'],evidence_count=len(rows),evidence=rows,qwen_called=False)
 p=sel['selection'];rows=[]
 for x in p['provenance']:
  r={k:v for k,v in x.items() if k not in ('text','source_url','location')}
  if include_text:r.update(text=x['text'],source_url=x['source_url'],location=x['location'])
  rows.append(r)
 return dict(kind='expanded',route=p['route'],reason=sel['reason'],evidence_count=len(rows),evidence=rows,coverage=sel['coverage'],ranked_count=sel['ranked_count'],fts_statistics_changed=True,qwen_called=False)
def main():
 ap=argparse.ArgumentParser(description='Optional experimental owner-local expanded hybrid, never default.')
 ap.add_argument('--smoke',action='store_true');ap.add_argument('--check-expanded-data',action='store_true');ap.add_argument('--init',action='store_true');ap.add_argument('--calibrate-only',action='store_true')
 ap.add_argument('--offline-precomputed',action='store_true');ap.add_argument('--experimental-expanded',action='store_true');ap.add_argument('--with-v13',action='store_true')
 ap.add_argument('--projection',type=pathlib.Path);g=ap.add_mutually_exclusive_group();g.add_argument('--core-dir',type=pathlib.Path);g.add_argument('--partial-dir',type=pathlib.Path);ap.add_argument('--partial-receipt-sha');ap.add_argument('--calibration',type=pathlib.Path)
 ap.add_argument('--query');ap.add_argument('--query-file',type=pathlib.Path);ap.add_argument('--query-vector',type=pathlib.Path);ap.add_argument('--query-receipt',type=pathlib.Path);ap.add_argument('--include-text',action='store_true')
 ap.add_argument('--interactive',action='store_true');ap.add_argument('--qwen-tag');ap.add_argument('--giga-tag');ap.add_argument('--json',action='store_true')
 a=ap.parse_args();need(sys.flags.utf8_mode==1 or os.name!='nt','Run Windows Python with -X utf8');os.chdir(ROOT)
 cfg=code_check();verify_code()
 if a.smoke:lightweight_smoke();return
 need(a.projection and (a.core_dir or a.partial_dir),'Provide exact owner --projection and --core-dir OR --partial-dir directories')
 need(bool(a.partial_dir)==bool(a.partial_receipt_sha),'Committed vectors are opt-in: --partial-dir requires trusted --partial-receipt-sha; never use with --core-dir')
 p,c=verify_expanded_inputs(a.projection,a.core_dir or a.partial_dir,partial_receipt_sha=a.partial_receipt_sha)
 receipt=json.loads((c/'PACKAGE_RECEIPT.owner.json').read_bytes());contract=receipt['contract']
 if a.check_expanded_data:
  if a.calibration:verify_references(a.calibration,contract)
  if a.partial_dir:print('EXPANDED_PARTIAL_HASH_VERIFIED; projection55373; committed',receipt['actual_vector_rows'],'skipped',receipt['skipped'],'remaining',receipt['remaining_unprocessed'],'; explicit checkpoint; no model')
  else:print('EXPANDED_DATA_HASH_VERIFIED; projection55373, core13788; no model')
  return
 if a.calibrate_only:
  need(a.calibration,'Supply owner-only three-probe calibration file')
  enc=CalibratedExpandedEncoder(a.giga_tag or cfg['ollama_giga_tag'],a.calibration,contract)
  print(json.dumps(dict(status='LOCAL_CALIBRATION_OK',backend='ollama-local calibrated; not Linux pinned binary',results=enc.calibration,backend_fingerprint=enc.backend_fingerprint,qwen_called=False),ensure_ascii=False,indent=2));return
 if a.offline_precomputed:
  need(a.query_vector and a.query_receipt and (a.query or a.query_file),'Offline diagnostic needs exact question + vector + original Linux receipt')
  check_data();u=upstream(cfg,a.with_v13);hy=ExpandedHybrid(u,p,c,partial_receipt_sha=a.partial_receipt_sha)
  q=a.query_file.read_text(encoding='utf-8').rstrip('\r\n') if a.query_file else a.query
  x=hy.select(q,a.query_vector.read_bytes(),json.loads(a.query_receipt.read_bytes()))
  print(json.dumps(summary(x,a.include_text),ensure_ascii=False,indent=2));return
 if a.init:
  check_data();u=upstream(cfg,a.with_v13);hy=ExpandedHybrid(u,p,c,partial_receipt_sha=a.partial_receipt_sha)
  print('EXPANDED_INIT_OK',hy.giga.coverage,hy.router.build,'no model called');return
 need(a.experimental_expanded and (a.query or a.interactive) and a.calibration,'Expanded is OFF: use --smoke, --check-expanded-data, --init, --offline-precomputed, --calibrate-only or explicit --experimental-expanded --interactive with calibration file')
 check_data();u=upstream(cfg,a.with_v13);hy=ExpandedHybrid(u,p,c,live=True,partial_receipt_sha=a.partial_receipt_sha)
 # Calibrate actual local Giga before the Qwen model is loaded/tested.
 enc=CalibratedExpandedEncoder(a.giga_tag or cfg['ollama_giga_tag'],a.calibration,contract)
 print('Local Giga calibration passed; not the original Linux backend.')
 sy=(ROOT/'diag40/source_group/system_prompt.txt').read_bytes();need(sha(sy)==SYSTEM_SHA,'System prompt hash mismatch')
 model=OllamaPinned(a.qwen_tag or cfg['ollama_qwen_tag'],a.giga_tag or cfg['ollama_giga_tag'],sy.decode('utf-8'))
 def answer(q):
  q=q.strip()
  if not q:return
  t=time.perf_counter()
  if set(risks(q))&{'secret_assignment','private_key','url_userinfo','bearer'}:
   wrapped=dict(kind='upstream',selection=refusal('unsafe_query'),reason='unsafe_query',fts_statistics_changed=False)
  else:
   blob,rc=enc.encode(q);wrapped=hy.select(q,blob,rc,calibrated=enc)
  s=round(time.perf_counter()-t,3)
  if wrapped['kind']=='upstream':r=output(u,wrapped['selection'],q,model)
  else:
   t0=time.perf_counter();meta={}
   try:raw,meta=model.generate(wrapped['selection']['prompt']);res,cs=hy.resolve(wrapped,raw,'stop')
   except (RuntimeError,ValueError,OSError,json.JSONDecodeError):res=refusal('expanded_model_unverified')['result'];cs=[]
   r=dict(status=res['status'],answer=res['answer'],citations=cs,route='expanded_hybrid_experimental',execution='local_qwen_9b',completion_wall_seconds=round(time.perf_counter()-t0,3),**meta,note='Дословные цитаты проверены по фрагменту и снимку; смысл ответа и неизвестная полная ревизия источника не гарантируются.')
  r.update(search_and_embedding_seconds=s,experimental_expanded=wrapped['kind']=='expanded',selection_reason=wrapped['reason'],fts_statistics_changed=wrapped['fts_statistics_changed'],expanded_dense_coverage=hy.giga.coverage)
  if a.json:print(json.dumps(r,ensure_ascii=False,indent=2))
  else:
   print(r['answer'])
   for cit in r['citations']:print('Источник:',cit.get('url',cit.get('source_url')),'\nЦитата:',cit['quote'])
   print('Маршрут:',r['route'],'Поиск:',s,'с; ответ:',r['completion_wall_seconds'],'с')
 if a.query:answer(a.query)
 else:
  while True:
   try:q=input('\nВопрос (пусто — выход): ').strip()
   except EOFError:break
   if not q:break
   answer(q)
if __name__=='__main__':
 try:main()
 except (RuntimeError,OSError,ValueError,KeyError,ImportError) as e:
  print('STOP: '+str(e),file=sys.stderr);raise SystemExit(2)
