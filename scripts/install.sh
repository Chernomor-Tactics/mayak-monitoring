#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
inventory=${1:-ansible/inventory.ini}
if [[ $# -gt 0 ]]; then shift; fi
if [[ ! -f "$inventory" ]]; then
  echo "Copy ansible/inventory.ini.example to a local inventory and set your SSH addresses." >&2
  exit 1
fi
if [[ ! -x .venv/bin/python ]]; then python3 -m venv .venv; fi
.venv/bin/python -m pip install -r requirements.txt
SSL_CERT_FILE="$(.venv/bin/python -c 'import certifi; print(certifi.where())')" \
  .venv/bin/ansible-galaxy collection install -r ansible/requirements.yml
.venv/bin/ansible-inventory -i "$inventory" --list | .venv/bin/python -c '
import json,sys
inventory=json.load(sys.stdin)
for group in ["monitoring_servers", "monitoring_targets"]:
    if not inventory.get(group, {}).get("hosts"):
        raise SystemExit("Inventory must contain hosts in " + group)
'
.venv/bin/ansible-playbook -i "$inventory" ansible/site.yml "$@"
