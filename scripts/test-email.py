"""Submit one synthetic alert; it expires after a minute and produces a resolved notification."""
import datetime
import json
from pathlib import Path
import urllib.request

root = Path(__file__).resolve().parents[1]
config = json.loads((root / '.local/alertmanager/config.yml').read_text())
if config['route']['receiver'] != 'gmail':
    raise SystemExit('Configure Gmail first: python3 scripts/configure-alerts.py --sender YOUR_GMAIL')
now = datetime.datetime.now(datetime.timezone.utc)
payload = [{'labels': {'alertname': 'MayakNotificationTest', 'instance': 'mayak-local', 'severity': 'info'},
            'annotations': {'summary': 'Test notification from Mayak',
                            'description': 'Synthetic test; no server failure. Resolves automatically after one minute.'},
            'startsAt': now.isoformat(), 'endsAt': (now + datetime.timedelta(minutes=1)).isoformat()}]
request = urllib.request.Request('http://127.0.0.1:9093/api/v2/alerts', data=json.dumps(payload).encode(),
                                 headers={'Content-Type': 'application/json'})
with urllib.request.urlopen(request, timeout=10) as response:
    assert response.status == 200
print('Test alert accepted. Expect FIRING email, then RESOLVED after expiration; check Inbox and Spam.')
