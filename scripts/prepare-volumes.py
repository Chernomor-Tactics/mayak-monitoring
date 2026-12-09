"""Create external data volumes without changing existing data."""
from pathlib import Path
import re
import subprocess
root = Path(__file__).resolve().parents[1]
values = dict(line.split("=", 1) for line in (root / ".env").read_text().splitlines() if "=" in line and not line.startswith("#"))
prefix = values.get("MAYAK_VOLUME_PREFIX", "mayak-monitoring").strip().strip("\"'")
if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]*", prefix):
    raise SystemExit("Invalid MAYAK_VOLUME_PREFIX")
for suffix in ["prometheus-data", "grafana-data", "minio-data", "thanos-store-data"]:
    name = prefix + "_" + suffix
    found = subprocess.run(["docker", "volume", "inspect", name], capture_output=True)
    if found.returncode:
        subprocess.run(["docker", "volume", "create", name], check=True, stdout=subprocess.DEVNULL)
        print("Created volume " + name)
