"""Deploy and exercise a local GLSim. Deliberately cannot target public RPC."""
from datetime import datetime, timedelta, timezone
from pathlib import Path
import json
from urllib.request import Request, urlopen
from genlayer_py import create_client
from eth_utils import to_checksum_address
from genlayer_py.accounts import create_account
from genlayer_py.contracts import actions
from genlayer_py.types import TransactionHashVariant

RPC = "http://127.0.0.1:4087/api"
DAY = "2025-01-15"
SOURCE = f"https://api.carbonintensity.org.uk/intensity/{DAY}T00:00Z/2025-01-16T00:00Z"


def rpc(method, params):
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params})
    req = Request(RPC, data=body.encode(), headers={"Content-Type": "application/json"})
    with urlopen(req, timeout=30) as response:
        reply = json.load(response)
    if "error" in reply:
        raise RuntimeError(reply["error"])
    return reply["result"]


def mock_day(first):
    start = datetime(2025, 1, 15, tzinfo=timezone.utc)
    def point(i):
        return (start + timedelta(minutes=30*i)).strftime("%Y-%m-%dT%H:%MZ")
    data = [{"from": point(i), "to": point(i+1),
             "intensity": {"actual": first if i == 0 else 100}} for i in range(48)]
    rpc("sim_installMocks", {"strict": True, "web_mocks": {SOURCE: {
        "status": 200, "body": json.dumps({"data": data})}}})


# GLSim bundled with gltest 0.30.2 still decodes the legacy "method"
# field. Adapt only this loopback smoke client; never patch the contract.
_build_calldata = actions.make_calldata_object
def glsim_calldata(*args, **kwargs):
    encoded = _build_calldata(*args, **kwargs)
    if "" in encoded:
        encoded["method"] = encoded.pop("")
    return encoded
actions.make_calldata_object = glsim_calldata

account = create_account()
rpc("sim_fundAccount", [account.address, 10**22])
client = create_client(endpoint=RPC, account=account)
source = Path(__file__).resolve().parents[1] / "contracts" / "carbon_window.py"

def finalize(tx):
    receipt = client.wait_for_finalization(tx, interval=100, retries=20, full_transaction=True)
    assert receipt["lifecycle"]["state"] == "finalized", receipt
    votes = receipt["consensus_data"]
    assert votes["leader_receipt"][0]["execution_result"] == "SUCCESS", receipt
    assert len(votes["validators"]) == 5 and all(v["vote"] == "agree" for v in votes["validators"]), receipt
    return receipt

deployment = finalize(client.deploy_contract(source.read_text(), args=[100, 101, 2]))
address = deployment.get("contract_address") or deployment.get("data", {}).get("contract_address") or deployment.get("to_address")
if not address:
    raise AssertionError(deployment)
address = to_checksum_address(address)

def read(name, args):
    return client.read_contract(address, name, args=args, transaction_hash_variant=TransactionHashVariant.LATEST_FINAL)

assert read("current", [DAY]) == ""
mock_day(100)
first = finalize(client.write_contract(address, "attest", args=[DAY]))
one = json.loads(read("current", [DAY]))
assert one["revision"] == 1 and one["observation"]["policy_met"]
mock_day(400)
assert json.loads(read("current", [DAY])) == one  # Flush the prior GLSim mock session.
second = finalize(client.write_contract(address, "attest", args=[DAY]))
two = json.loads(read("current", [DAY]))
assert two["revision"] == 2 and not two["observation"]["policy_met"]
assert json.loads(read("revision", [DAY, 1])) == one
third = finalize(client.write_contract(address, "attest", args=[DAY]))
assert json.loads(read("current", [DAY])) == two
print("GLSim: deployment, initial receipt, correction and idempotent retry finalized; reads after finalization verified")
