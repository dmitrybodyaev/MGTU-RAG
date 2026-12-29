"""Calibrated local query encoding for optional expanded hybrid.
Reference vectors are exact original Linux receipts, kept outside code ZIP.
A local Ollama backend is explicitly NOT assigned the Linux CPU-server SHA.
No cloud/model auto-download; live calibration required every process.
"""
import base64,collections,hashlib,json,pathlib,re,shutil,sys,urllib.request
import numpy as np
from v12_local import api,attest,local_tag,OPENER,QUERY_INSTRUCTION,GIGA_SHA,sha,canon,file_sha
ROOT=pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'experiments/source_level_local'))
from hybrid_join import query_contract,vector_bytes,MODEL_SHA,BIN_SHA
from credential_guard import risks
REF_SHA='3dd0071c525841a123e9ed3ed94d67c26647dae6192c2e8570260039c5c05a15'
MIN_COSINE=.9995;MAX_ABS=.006
def ck(v,m):
 if not v:raise RuntimeError(m)
def verify_references(path,contract):
 p=pathlib.Path(path).resolve();ck(p.is_file() and file_sha(p)==REF_SHA,'Owner calibration reference file missing/changed')
 x=json.loads(p.read_bytes());ck(x['scope']=='owner_local_only_no_reshare' and x['schema']=='giga480_exact_linux_reference_calibration_v1' and x['reference_count']==3 and len(x['refs'])==3,'Invalid reference receipt')
 refs=[]
 for r in x['refs']:
  q=r['question'];ck(isinstance(q,str) and not risks(q),'Unsafe calibration question');blob=base64.b64decode(r['vector_f32_base64'],validate=True)
  v=query_contract(q,blob,r['receipt'],contract);refs.append((q,v,r['receipt']))
 ck(len({sha(q) for q,v,r in refs})==3,'Duplicate reference question')
 return refs
def compare(reference,actual,reference_tokens,actual_tokens):
 ck(reference.shape==actual.shape==(1024,) and np.all(np.isfinite(actual)),'Invalid calibrated vector')
 cosine=float(np.dot(reference,actual)/(np.linalg.norm(reference)*np.linalg.norm(actual)));mx=float(np.max(np.abs(reference-actual)))
 passed=bool(cosine>=MIN_COSINE and mx<=MAX_ABS and reference_tokens==actual_tokens)
 return dict(cosine=round(cosine,8),max_abs=round(mx,8),tokens_equal=reference_tokens==actual_tokens,passed=passed)
def version():
 req=urllib.request.Request('http://127.0.0.1:11434/api/version')
 with OPENER.open(req,timeout=10) as f:d=json.load(f)
 v=d.get('version');ck(isinstance(v,str) and re.fullmatch(r'[0-9A-Za-z._+-]+',v),'Cannot verify local Ollama version')
 return v
class CalibratedExpandedEncoder:
 def __init__(self,tag,ref_path,contract):
  ck(contract['model_sha256']==GIGA_SHA==MODEL_SHA and contract['cpu_server_sha256']==BIN_SHA and contract['query_instruction']==QUERY_INSTRUCTION,'Original dense contract mismatch')
  self.contract=contract;self.tag=tag;self.digest=attest(tag,GIGA_SHA)
  e=shutil.which('ollama');ck(e is not None,'Local Ollama executable not found')
  self.exe=pathlib.Path(e).resolve();ck(self.exe.is_file(),'Local Ollama executable unavailable')
  self.exe_sha=file_sha(self.exe);self.exe_stat=(self.exe.stat().st_size,self.exe.stat().st_mtime_ns);self.version=version()
  self.backend_fingerprint=sha(canon(dict(backend='ollama_local_calibrated_not_pinned_linux',version=self.version,cli_executable_sha256=self.exe_sha,tag_digest=self.digest,model_sha256=GIGA_SHA,reference_sha256=REF_SHA)))
  refs=verify_references(ref_path,contract);self.calibration=[]
  for q,v,r in refs:
   a,t=self._embed(q);c=compare(v,a,r['tokens'],t);self.calibration.append(c)
  self.passed=all(r['passed'] for r in self.calibration)
  ck(self.passed,'Local expanded Giga calibration failed; keep V12/V13 basic. '+canon(self.calibration))
  self._issued=collections.OrderedDict()
 def _identity(self):
  ck(local_tag(self.tag)==self.digest and version()==self.version and self.exe.is_file() and (self.exe.stat().st_size,self.exe.stat().st_mtime_ns)==self.exe_stat,'Local backend identity changed; recalibrate')
 def _embed(self,q):
  ck(isinstance(q,str) and bool(q.strip()) and len(q)<=12000 and not risks(q),'Unsafe/invalid query')
  self._identity();r=api('/api/embed',{'model':self.tag,'input':['Instruct: '+QUERY_INSTRUCTION+'\nQuery: '+q],'truncate':False,'options':{'num_ctx':2048},'keep_alive':0})
  self._identity();ck(not r.get('remote_model') and not r.get('remote_host'),'Remote embedding forbidden')
  x=np.asarray(r.get('embeddings'),dtype='<f4');tokens=r.get('prompt_eval_count')
  ck(x.shape==(1,1024) and np.all(np.isfinite(x)) and .995<float(np.linalg.norm(x[0]))<1.005,'Invalid local embedding')
  ck(type(tokens)==int and 1<=tokens<=2048,'Local query token accounting unavailable or exceeded')
  return x[0],tokens
 def encode(self,q):
  ck(self.passed,'Calibrated encoder required')
  v,t=self._embed(q);blob=v.tobytes(order='C')
  rc=dict(schema='expanded_local_calibrated_query_v1',backend='ollama_local_calibrated_not_pinned_linux',backend_fingerprint=self.backend_fingerprint,calibration_reference_sha256=REF_SHA,model_sha256=GIGA_SHA,query_instruction=QUERY_INSTRUCTION,unit='float32-le-normalized',pooling='mean',quantization='Q8_0',dim=1024,context_tokens=2048,truncate=False,document_prefix='',question_sha256=sha(q),encoded_input_sha256=sha('Instruct: '+QUERY_INSTRUCTION+'\nQuery: '+q),vector_sha256=sha(blob),tokens=t)
  self._issued[sha(q)]=canon(rc)
  while len(self._issued)>4:self._issued.popitem(last=False)
  return blob,rc
 def verify(self,q,blob,receipt):
  ck(self.passed and self._issued.get(sha(q))==canon(receipt) and receipt['vector_sha256']==sha(blob),'Local query receipt not issued by this calibrated process')
  self._identity()
  return vector_bytes(blob,receipt['vector_sha256'],receipt['dim'])
 def dense_view(self,giga):
  ck(giga.contract==self.contract,'Calibration target changed')
  return CalibratedGigaView(giga,self)
class CalibratedGigaView:
 def __init__(self,giga,encoder):self.giga=giga;self.encoder=encoder;self.coverage=giga.coverage
 def rank(self,q,blob,receipt,k=80):
  v=self.encoder.verify(q,blob,receipt);sim=self.giga.mat@v;ck(np.isfinite(sim).all(),'Dense scores nonfinite')
  return [self.giga.ids[i] for i in np.argsort(-sim,kind='stable')[:k]]
