"""Generate local credentials once and configure the monitored VM address."""
import ipaddress
import json
import secrets
import argparse
from pathlib import Path

root = Path(__file__).resolve().parents[1]
parser = argparse.ArgumentParser()
parser.add_argument("address", nargs="?", help="Monitored VM IPv4")
parser.add_argument("--init-only", action="store_true", help="Create credentials without changing targets")
args = parser.parse_args()
if not args.init_only and not args.address:
    parser.error("Specify VM IPv4 or --init-only")
address = str(ipaddress.IPv4Address(args.address)) if args.address else None
env = root / ".env"
if not env.exists():
    with env.open("x") as file:
        env.chmod(0o600)
        file.write(
            f"GRAFANA_ADMIN_PASSWORD={secrets.token_urlsafe(24)}\n"
            "MINIO_ROOT_USER=monitoradmin\n"
            f"MINIO_ROOT_PASSWORD={secrets.token_urlsafe(32)}\n"
        )
    print("Created .env with random passwords")
else:
    print("Existing .env preserved")
if not args.init_only:
    targets = [{"targets": [f"{address}:9100"], "labels": {"machine": "monitor-lab"}}]
    (root / "prometheus/targets.json").write_text(json.dumps(targets, indent=2) + "\n")
    print(f"Monitoring target: {address}:9100")
