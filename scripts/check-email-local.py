import json,subprocess,tempfile,time,urllib.request,datetime,uuid
from pathlib import Path
name='mayak-mailcheck-'+uuid.uuid4().hex[:8]
with tempfile.TemporaryDirectory() as folder:
 p=Path(folder)
 (p/'smtp.py').write_text('''import socketserver,json
class Handler(socketserver.StreamRequestHandler):
 def handle(self):
  self.wfile.write(b'220 local test smtp\\r\\n'); self.wfile.flush()
  while True:
   line=self.rfile.readline()
   if not line:break
   cmd=line.decode().strip().upper()
   if cmd.startswith('EHLO'): reply=b'250-localhost\\r\\n250 8BITMIME\\r\\n'
   elif cmd.startswith('DATA'):
    self.wfile.write(b'354 send message\\r\\n');self.wfile.flush();data=[]
    while True:
     part=self.rfile.readline()
     if part in (b'.\\r\\n',b''):break
     data.append(part.decode(errors='replace'))
    with open('/work/messages.jsonl','a') as f:f.write(json.dumps(''.join(data))+'\\n')
    reply=b'250 accepted\\r\\n'
   elif cmd.startswith('QUIT'):
    self.wfile.write(b'221 bye\\r\\n');self.wfile.flush();break
   else:reply=b'250 OK\\r\\n'
   self.wfile.write(reply);self.wfile.flush()
socketserver.ThreadingTCPServer.allow_reuse_address=True
socketserver.ThreadingTCPServer(('0.0.0.0',2525),Handler).serve_forever()
''')
 config={'global':{'smtp_smarthost':'smtp:2525','smtp_from':'test@example.invalid','smtp_require_tls':False},'route':{'receiver':'test','group_by':['alertname'],'group_wait':'1s','group_interval':'1s','repeat_interval':'1h'},'receivers':[{'name':'test','email_configs':[{'to':'recipient@example.invalid','send_resolved':True,'headers':{'Subject':'[Mayak][{{ .Status | toUpper }}] {{ .CommonLabels.alertname }}'}}]}]}
 (p/'config.json').write_text(json.dumps(config))
 def run(*args):return subprocess.run(['docker',*args],capture_output=True,text=True,check=True)
 try:
  run('network','create',name)
  run('run','-d','--name',name+'-smtp','--network',name,'--network-alias','smtp','-v',f'{p}:/work','python:3.14-slim','python','/work/smtp.py')
  run('run','-d','--name',name+'-am','--network',name,'-p','127.0.0.1:19093:9093','-v',f'{p}/config.json:/etc/alertmanager/test.json:ro','prom/alertmanager:v0.35.1','--config.file=/etc/alertmanager/test.json','--cluster.listen-address=')
  for i in range(40):
   try:urllib.request.urlopen('http://127.0.0.1:19093/-/ready',timeout=2);break
   except OSError:time.sleep(1)
  now=datetime.datetime.now(datetime.timezone.utc)
  def send(end):
   payload=[{'labels':{'alertname':'MayakDeliveryTest','instance':'local-test'},'annotations':{'summary':'Local SMTP delivery check'},'startsAt':(now-datetime.timedelta(seconds=5)).isoformat(),'endsAt':end.isoformat()}]
   req=urllib.request.Request('http://127.0.0.1:19093/api/v2/alerts',data=json.dumps(payload).encode(),headers={'Content-Type':'application/json'})
   urllib.request.urlopen(req,timeout=5).close()
  def wait_word(word):
   for i in range(40):
    if (p/'messages.jsonl').exists() and word in (p/'messages.jsonl').read_text():return
    time.sleep(1)
   raise RuntimeError('No '+word+' notification received by local SMTP')
  send(now+datetime.timedelta(minutes=5));wait_word('FIRING')
  send(datetime.datetime.now(datetime.timezone.utc)-datetime.timedelta(seconds=1));wait_word('RESOLVED')
  print('PASS: Alertmanager delivered FIRING and RESOLVED messages to isolated SMTP; no external email sent')
 finally:
  for suffix in ['-am','-smtp']:subprocess.run(['docker','rm','-f',name+suffix],capture_output=True)
  subprocess.run(['docker','network','rm',name],capture_output=True)
