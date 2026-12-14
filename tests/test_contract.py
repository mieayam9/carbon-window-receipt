"""Run with pytest; tests exercise the original contract through GenLayer Direct Mode."""
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import pytest
from gltest.direct import deploy_contract, VMContext

CONTRACT = Path(__file__).resolve().parents[1] / "contracts" / "carbon_window.py"
DAY = "2025-01-15"
URL = "https://api.carbonintensity.org.uk/intensity/2025-01-15T00:00Z/2025-01-16T00:00Z"
START = datetime(2025, 1, 15, tzinfo=timezone.utc)


def records(values=None):
    if values is None:
        values = [99, 100, 101, 100, 99] + [101]*43
    def point(i):
        return (START + timedelta(minutes=i * 30)).strftime("%Y-%m-%dT%H:%MZ")
    return [{"from": point(i), "to": point(i+1), "intensity": {"actual": v, "forecast": 1}}
            for i, v in enumerate(values)]


@pytest.fixture
def node():
    vm = VMContext()
    vm.check_pickling = True
    with vm.activate():
        vm.warp((START + timedelta(days=3)).isoformat())
        yield vm, deploy_contract(CONTRACT, vm, 100, 101, 2)


def feed(vm, rows, status=200):
    vm.clear_mocks()
    vm.mock_web(URL, {"status": status, "body": json.dumps({"data":rows})})


def test_exact_limit_and_earliest_tied_window(node):
    vm, c = node
    feed(vm, records())
    row = json.loads(c.attest(DAY))
    assert row["revision"] == 1
    obs = row["observation"]
    assert obs["count_at_or_below_limit"] == 4
    assert obs["longest_run_slots"] == 2
    assert obs["earliest_longest_start_slot"] == 0
    assert obs["policy_met"]
    assert c.current(DAY) == c.revision(DAY, 1)


def test_corrected_observation_appends_and_retry_is_idempotent(node):
    vm, c = node
    rows = records([100]*48)
    feed(vm, rows)
    one = c.attest(DAY)
    rows[0]["intensity"]["actual"] = 400
    feed(vm, rows)
    two = c.attest(DAY)
    assert json.loads(two)["revision"] == 2
    assert not json.loads(two)["observation"]["policy_met"]
    assert one != two and c.current(DAY) == two
    assert c.attest(DAY) == two and c.revision(DAY, 1) == one
    assert c.revision(DAY, 3) == ""


@pytest.mark.parametrize("mutation", ["missing", "duplicate", "wrong_end", "null", "boolean", "string", "huge", "http"])
def test_bad_inputs_leave_no_receipt(node, mutation):
    vm, c = node
    rows = records()
    if mutation == "missing":
        rows.pop()
    elif mutation == "duplicate":
        rows[-1] = rows[0]
    elif mutation == "wrong_end":
        rows[0]["to"] = rows[1]["to"]
    elif mutation in ("null", "boolean", "string", "huge"):
        rows[0]["intensity"]["actual"] = {"null": None, "boolean": True, "string": "99", "huge": 2001}[mutation]
    feed(vm, rows, 503 if mutation == "http" else 200)
    with vm.expect_revert():
        c.attest(DAY)
    assert c.current(DAY) == ""


def test_not_mature_without_fetching(node):
    vm, c = node
    vm.warp((START + timedelta(days=2, seconds=-1)).isoformat())
    with vm.expect_revert("not mature"):
        c.attest(DAY)


@pytest.mark.parametrize("day", ["20250115", "2025-02-29", "2025-01-15?x=1", "2017-01-01"])
def test_invalid_date(node, day):
    vm, c = node
    with vm.expect_revert():
        c.attest(day)


def test_validator_accepts_equivalent_web_payload(node):
    vm, c = node
    rows = records()
    feed(vm, rows)
    c.attest(DAY)
    for row in rows:
        row["intensity"]["forecast"] = 999
        row["unrelated"] = "not an input"
    feed(vm, rows[::-1])
    assert vm.run_validator() is True


def test_validator_rejects_changed_slot_even_when_total_matches(node):
    vm, c = node
    rows = records([80] + [90]*46 + [100])
    feed(vm, rows)
    c.attest(DAY)
    rows[0]["intensity"]["actual"], rows[-1]["intensity"]["actual"] = 100, 80
    feed(vm, rows)
    assert vm.run_validator() is False


def test_validator_rejects_forged_receipt(node):
    vm, c = node
    feed(vm, records())
    record = json.loads(c.attest(DAY))["observation"]
    record["policy_met"] = not record["policy_met"]
    assert vm.run_validator(leader_result=json.dumps(record, sort_keys=True, separators=(",", ":"))) is False


def test_daily_average_uses_exact_rational_boundary(node):
    vm, c = node
    feed(vm, records([100] * 48))
    assert json.loads(c.attest(DAY))["observation"]["policy_met"]
    # Total 48*101+1: floor(average) is 101 but the exact average is above.
    feed(vm, records([100]*2 + [101]*44 + [102, 103]))
    receipt = json.loads(c.attest(DAY))["observation"]
    assert receipt["sum_g_per_kwh"] == 48*101+1
    assert not receipt["policy_met"]


def test_validator_rejects_unavailable_observation(node):
    vm, c = node
    feed(vm, records())
    c.attest(DAY)
    feed(vm, records(), 503)
    assert vm.run_validator() is False


def test_valid_adjacent_row_is_not_a_49th_slot(node):
    vm, c = node
    outside = {"from": "2025-01-14T23:30Z", "to": "2025-01-15T00:00Z", "intensity": {"actual": None}}
    feed(vm, [outside] + records([100]*48))
    obs = json.loads(c.attest(DAY))["observation"]
    assert obs["slots"] == 48 and obs["sum_g_per_kwh"] == 4800


def test_malformed_correction_does_not_replace_a_good_receipt(node):
    vm, c = node
    feed(vm, records())
    original = c.attest(DAY)
    vm.clear_mocks()
    vm.mock_web(URL, {"status": 200, "body": '{"data":[],"data":' + json.dumps(records()) + '}'})
    with vm.expect_revert("duplicate JSON key"):
        c.attest(DAY)
    assert c.current(DAY) == original and c.revision(DAY, 2) == ""
