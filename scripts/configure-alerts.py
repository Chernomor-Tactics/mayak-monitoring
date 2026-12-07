"""Configure Gmail locally. No arguments initializes a receiver that sends nothing."""
import argparse
import getpass
import json
import os
from pathlib import Path

root = Path(__file__).resolve().parents[1]
parser = argparse.ArgumentParser(description=__doc__)
mode = parser.add_mutually_exclusive_group()
mode.add_argument('--sender', help='Gmail account used for SMTP')
parser.add_argument('--recipient', help='Destination email, defaults to sender')
mode.add_argument('--disable', action='store_true', help='Disable outbound email')
args = parser.parse_args()
folder = root / '.local/alertmanager'
folder.mkdir(parents=True, exist_ok=True)
folder.chmod(0o700)
config_file = folder / 'config.yml'
password_file = folder / 'gmail_app_password'
if not args.sender and not args.disable and config_file.exists():
    print('Existing Alertmanager configuration preserved')
    raise SystemExit(0)
config = {
    'global': {'resolve_timeout': '5m'},
    'route': {'receiver': 'local-only', 'group_by': ['alertname', 'cluster', 'instance'],
              'group_wait': '15s', 'group_interval': '30s', 'repeat_interval': '4h'},
    'receivers': [{'name': 'local-only'}],
}
password = ''
if args.sender:
    recipient = args.recipient or args.sender
    for address in [args.sender, recipient]:
        if address.count('@') != 1 or any(c.isspace() for c in address) or any(c in address for c in '<>,;'):
            raise SystemExit('Use a single plain email address')
    if not args.sender.lower().endswith('@gmail.com'):
        raise SystemExit('This setup expects a Gmail sender')
    password = ''.join(getpass.getpass('Gmail APP password (hidden; not your account password): ').split())
    if len(password) != 16 or not password.isascii() or not password.isalnum():
        raise SystemExit('Expected a 16-character Google app password')
    config['global'].update({'smtp_smarthost': 'smtp.gmail.com:587', 'smtp_from': args.sender,
                            'smtp_auth_username': args.sender,
                            'smtp_auth_password_file': '/run/secrets/gmail_app_password',
                            'smtp_require_tls': True})
    config['route']['receiver'] = 'gmail'
    config['receivers'] = [{'name': 'gmail', 'email_configs': [{
        'to': recipient, 'send_resolved': True,
        'headers': {'Subject': '[Mayak][{{ .Status | toUpper }}] {{ .CommonLabels.alertname }}'},
        'text': '{{ range .Alerts }}{{ .Status }}: {{ .Labels.alertname }}\nInstance: {{ .Labels.instance }}\n{{ .Annotations.summary }}\n{{ .Annotations.description }}\n\n{{ end }}',
    }]}]
# The host directory is private (0700). Files are individually mounted read-only
# so the unprivileged container user can read them without exposing the host folder.
for file, content in [(config_file, json.dumps(config, indent=2) + '\n'), (password_file, password + '\n')]:
    if file.exists(): file.chmod(0o600)
    fd = os.open(file, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, 'w') as handle: handle.write(content)
    file.chmod(0o444)
print('Gmail configured locally' if args.sender else 'Outbound notifications disabled; local Alerts UI is available')
print('Apply with: docker compose up -d --force-recreate alertmanager')
