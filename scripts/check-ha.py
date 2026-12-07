"""Verify deduplication and fresh scrapes after stopping replica A; restore it on exit."""
import json
from pathlib import Path
import subprocess
import time
import urllib.parse
import urllib.request

root = Path(__file__).resolve().parents[1]
def query(expr, dedup=True):
    args = urllib.parse.urlencode({'query': expr, 'dedup': str(dedup).lower(), 'partial_response': 'true'})
    with urllib.request.urlopen('http://127.0.0.1:10904/api/v1/query?' + args, timeout=20) as response:
        data = json.load(response)
    if data['status'] != 'success':
        raise RuntimeError(data)
    return data['data']['result']

def wait_for(check):
    for attempt in range(30):
        try:
            if check(): return
        except (OSError, ValueError): pass
        time.sleep(2)
    raise RuntimeError('HA condition did not become true')

wait_for(lambda: {'a', 'b'} <= {r['metric'].get('replica') for r in query('up{job="node"}', False)})
raw = query('up{job="node"}', False)
merged = query('up{job="node"}')
assert len(merged) < len(raw), 'Deduplication did not reduce duplicate series'
print(f'PASS deduplication: {len(raw)} raw series -> {len(merged)} logical series', flush=True)
try:
    subprocess.run(['docker', 'compose', 'stop', 'prometheus', 'thanos-sidecar'], cwd=root, check=True)
    stopped = time.time()
    wait_for(lambda: any(float(r['value'][1]) > stopped for r in query('timestamp(up{job="node",replica="b"})', False)))
    assert query('up{job="node"}'), 'Query must still return data'
    print('PASS failover: replica B produced fresh scrapes after A stopped', flush=True)
finally:
    subprocess.run(['docker', 'compose', 'up', '-d', 'prometheus', 'thanos-sidecar'], cwd=root, check=True)
