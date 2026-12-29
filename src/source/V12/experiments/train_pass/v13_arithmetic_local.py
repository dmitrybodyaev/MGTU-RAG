#!/usr/bin/env python3
"""Explicit OFF-by-default local V13 opt-in entrypoint on guard-first V12.
No Qwen/model calls for --smoke or --init. V12 runtime files unchanged.
"""
import argparse,json,os,pathlib,sys,time
from v12_local import ROOT,code_check,check_data,init_candidate,smoke,OllamaPinned,SYSTEM_SHA,sha,need,output
from v13_arithmetic_candidate import V13Candidate,verify_v13
from v9_candidate import refusal
def main():
 ap=argparse.ArgumentParser(description='V13 typed arithmetic experimental overlay; explicit opt-in only.')
 ap.add_argument('--smoke',action='store_true');ap.add_argument('--init',action='store_true');ap.add_argument('--experimental-v13',action='store_true');ap.add_argument('--interactive',action='store_true');ap.add_argument('--query');ap.add_argument('--qwen-tag');ap.add_argument('--giga-tag');ap.add_argument('--json',action='store_true');a=ap.parse_args()
 need(sys.flags.utf8_mode==1 or os.name!='nt','Run Windows Python with -X utf8')
 os.chdir(ROOT);cfg=code_check();verify_v13(ROOT)
 if a.smoke:smoke();print('V13_OVERLAY_PINS_OK; no model');return
 if a.init:
  check_data();z=V13Candidate(init_candidate(cfg));print('V13_GUARD_FIRST_INIT_OK; no model',z.v12.local_typed_receipt);return
 need(a.experimental_v13 and (a.interactive or a.query),'Use --smoke, --init, or explicit --experimental-v13 --interactive. V12 remains default.')
 check_data();z=V13Candidate(init_candidate(cfg));sys_bytes=(ROOT/'diag40/source_group/system_prompt.txt').read_bytes();need(sha(sys_bytes)==SYSTEM_SHA,'System prompt hash mismatch')
 adapter=OllamaPinned(a.qwen_tag or cfg['ollama_qwen_tag'],a.giga_tag or cfg['ollama_giga_tag'],sys_bytes.decode('utf-8'))
 def answer(q):
  q=q.strip()
  if not q:return
  t=time.perf_counter()
  if set(z.v.cg.risks(q)) & {'secret_assignment','private_key','url_userinfo','bearer'}:sel=refusal('unsafe_query')
  else:sel=z.select(q,adapter.embed(q))
  s=round(time.perf_counter()-t,3);r=output(z,sel,q,adapter);r['search_and_embedding_seconds']=s
  if a.json:print(json.dumps(r,ensure_ascii=False,indent=2))
  else:
   print(r['answer'])
   for c in r['citations']:print('Источник:',c['url'],'\nЦитата:',c['quote'])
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
