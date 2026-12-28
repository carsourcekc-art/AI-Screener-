import pathlib,subprocess,sys,json,concurrent.futures,os,time
p=pathlib.Path('/tmp/multisource_recovery/prepared');out=pathlib.Path('/tmp/multisource_recovery/dispositions');out.mkdir(exist_ok=True)
receipt=json.load(open(p/'prepare_receipt.json'));months=sorted(receipt['months']);script=pathlib.Path(__file__).with_name('qualify_increment.py')
def run(m):
 f=out/(m+'_receipt.json');q=out/(m+'_dispositions.parquet')
 if f.exists() and q.exists():
  import hashlib
  r=json.load(open(f))
  if r['input_associations']==receipt['months'][m] and hashlib.file_digest(q.open('rb'),'sha256').hexdigest()==r['sha256']:return m,'already_validated'
 files=sorted((p/('month_key='+m)).glob('*.parquet'));assert files
 for attempt in range(2):
  proc=subprocess.run([sys.executable,str(script),'--month',m,'--input',*map(str,files),'--out',str(out)],capture_output=True,text=True)
  (out/(m+'_run.log')).write_text(proc.stdout+proc.stderr)
  if proc.returncode==0:return m,'validated'
  if q.exists():q.unlink()
  if f.exists():f.unlink()
  if 'Out of Memory' in proc.stderr:return m,'retry_larger_month_separately'
 return m,'failed; see log'
with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
 futures={pool.submit(run,m):m for m in months}
 for f in concurrent.futures.as_completed(futures):
  try:print(*f.result(),flush=True)
  except Exception as e:print(futures[f],repr(e),flush=True)
