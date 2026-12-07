"""Destructive test confined to its own randomly named disposable bucket."""
import json,subprocess,tempfile,time,uuid
from pathlib import Path
from minio import Minio
root=Path(__file__).resolve().parents[1]
env=dict(line.split('=',1) for line in (root/'.env').read_text().splitlines() if '=' in line and not line.startswith('#'))
client=Minio('127.0.0.1:9000',access_key=env['MINIO_ROOT_USER'],secret_key=env['MINIO_ROOT_PASSWORD'],secure=False)
bucket='retention-check-'+uuid.uuid4().hex[:12]
client.make_bucket(bucket)
try:
 with tempfile.TemporaryDirectory() as folder:
  p=Path(folder); t=time.time()-9*86400
  (p/'input.txt').write_text(f'# TYPE retention_probe gauge\nretention_probe 1 {t}\n# EOF\n')
  r=subprocess.run(['docker','run','--rm','--user','0:0','-v',f'{p}:/work','--entrypoint','promtool','prom/prometheus:v3.15.1','tsdb','create-blocks-from','openmetrics','/work/input.txt','/work/blocks'],capture_output=True,text=True,check=True)
  blocks=list((p/'blocks').glob('*/meta.json')); assert blocks
  for meta in blocks:
   d=json.loads(meta.read_text());d['thanos']={'labels':{'cluster':'retention-check'},'downsample':{'resolution':0},'source':'sidecar'};meta.write_text(json.dumps(d))
   for f in meta.parent.rglob('*'):
    if f.is_file():client.fput_object(bucket,f.relative_to(p/'blocks').as_posix(),str(f))
  config={'type':'S3','config':{'bucket':bucket,'endpoint':'minio:9000','access_key':env['MINIO_ROOT_USER'],'secret_key':env['MINIO_ROOT_PASSWORD'],'insecure':True}}
  (p/'store.json').write_text(json.dumps(config));(p/'store.json').chmod(0o600)
  command=['docker','run','--rm','--user','0:0','--network','mayak-monitoring_default','-v',f'{p}:/work','quay.io/thanos/thanos:v0.42.4','compact','--objstore.config-file=/work/store.json','--data-dir=/work/cache','--consistency-delay=0s','--retention.resolution-raw=7d','--delete-delay=0s']
  for attempt in range(3):
   r=subprocess.run(command,capture_output=True,text=True,timeout=90)
   assert r.returncode==0,'Test Compactor failed'
   objects=list(client.list_objects(bucket,recursive=True))
   if not any(o.object_name.endswith('/meta.json') for o in objects):break
  assert not any(o.object_name.endswith('/meta.json') for o in objects),'Expired test block was not removed'
  print('PASS retention: valid 9-day-old block physically removed by 7-day retention in isolated test bucket')
finally:
 for o in client.list_objects(bucket,recursive=True):client.remove_object(bucket,o.object_name)
 client.remove_bucket(bucket)
