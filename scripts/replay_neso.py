"""Exercise the actual contract in Direct Mode against a live historical API response."""
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
from urllib.request import urlopen
from gltest.direct import VMContext, deploy_contract

day = "2025-01-15"
url = f"https://api.carbonintensity.org.uk/intensity/{day}T00:00Z/2025-01-16T00:00Z"
with urlopen(url, timeout=15) as response:
    raw = response.read(131073)
    if len(raw) > 131072:
        raise ValueError("source response too large")

vm = VMContext()
with vm.activate():
    vm.warp((datetime.fromisoformat(day).replace(tzinfo=timezone.utc) + timedelta(days=3)).isoformat())
    path = Path(__file__).resolve().parents[1] / "contracts" / "carbon_window.py"
    contract = deploy_contract(path, vm, 225, 224, 4)
    vm.mock_web(url, {"status": 200, "body": raw.decode("utf-8")})
    result = contract.attest(day)
    if not vm.run_validator() or contract.current(day) != result:
        raise SystemExit("receipt not reproduced")
    print(json.dumps(json.loads(result), indent=2))
