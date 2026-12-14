# { "Depends": "py-genlayer:kzybg95x1gn21dw72m7hyg0maaap04n4nx55j9yt6fkdqxtz6bz0" }
"""Carbon Window Receipt: revisioned GB grid-intensity observations."""
from datetime import date, datetime, timedelta, timezone
import hashlib
import json
import genlayer as gl
from genlayer import u256
from genlayer.storage import TreeMap

BASE = "https://api.carbonintensity.org.uk/intensity/"
MIN_DAY = date(2018, 5, 1)
SLOTS = 48
MAX_VALUE = 2000
MAX_BODY = 131072


def parse_day(day: str) -> date:
    if len(day) != 10:
        raise ValueError("use YYYY-MM-DD")
    value = date.fromisoformat(day)
    if day != value.isoformat() or value < MIN_DAY or value.year > 9998:
        raise ValueError("invalid observation day")
    return value


def source_url(day: date) -> str:
    return BASE + day.isoformat() + "T00:00Z/" + (day + timedelta(days=1)).isoformat() + "T00:00Z"


def source_minute(value: datetime) -> str:
    return value.isoformat(timespec="minutes").replace("+00:00", "Z")


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON key")
        result[key] = value
    return result


def extract_actuals(body: bytes | str, day: date) -> list[int]:
    if len(body) > MAX_BODY:
        raise ValueError("source response too large")
    doc = json.loads(body, object_pairs_hook=_unique_object)
    if not isinstance(doc, dict) or not isinstance(doc.get("data"), list):
        raise ValueError("source data missing")
    midnight = datetime(day.year, day.month, day.day, tzinfo=timezone.utc)
    step = timedelta(minutes=30)
    expected = {
        source_minute(midnight + i * step): (i, source_minute(midnight + (i + 1) * step))
        for i in range(SLOTS)
    }
    # Range responses can include a boundary row. Only an exactly adjacent
    # half-hour is ignored; malformed or distant rows are not silently ignored.
    adjacent = {
        source_minute(midnight - step): source_minute(midnight),
        source_minute(midnight + SLOTS * step): source_minute(midnight + (SLOTS + 1) * step),
    }
    if not SLOTS <= len(doc["data"]) <= SLOTS + 2:
        raise ValueError("unexpected source row count")
    seen = set()
    actuals = [-1] * SLOTS
    for row in doc["data"]:
        if not isinstance(row, dict):
            raise ValueError("invalid source row")
        start = row.get("from")
        end = row.get("to")
        if type(start) is not str or type(end) is not str or start in seen:
            raise ValueError("invalid or duplicate start")
        seen.add(start)
        if start in adjacent and end == adjacent[start]:
            continue
        slot = expected.get(start)
        if slot is None or end != slot[1]:
            raise ValueError("unexpected source interval")
        intensity = row.get("intensity")
        value = intensity.get("actual") if isinstance(intensity, dict) else None
        if type(value) is not int or not 0 <= value <= MAX_VALUE:
            raise ValueError("actual intensity unavailable or invalid")
        actuals[slot[0]] = value
    if -1 in actuals:
        raise ValueError("day not complete")
    return actuals


def encode(value) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"))


def summarize(day: str, actuals: list[int], slot_limit: int, max_average: int, min_run: int) -> dict:
    count = run = best = 0
    best_start = -1
    for i, value in enumerate(actuals):
        if value <= slot_limit:
            count += 1
            run += 1
            if run > best:
                best = run
                best_start = i + 1 - run
        else:
            run = 0
    total = sum(actuals)
    digest = hashlib.sha256(encode(["neso-gb-actual-v1", day, actuals]).encode("ascii")).hexdigest()
    return {
        "day": day, "actuals_g_per_kwh": actuals, "digest": digest,
        "count_at_or_below_limit": count,
        "longest_run_slots": best, "earliest_longest_start_slot": best_start,
        "sum_g_per_kwh": total, "slots": SLOTS, "peak_g_per_kwh": max(actuals),
        "policy_met": total <= SLOTS * max_average and best >= min_run,
    }


class CarbonWindowReceipt(gl.contract.Contract):
    slot_limit: u256
    max_average: u256
    min_run: u256
    latest_revision: TreeMap[str, u256]
    history: TreeMap[str, str]

    def __init__(self, slot_limit: u256, max_average: u256, min_run: u256):
        if not 0 <= slot_limit <= MAX_VALUE or not 0 <= max_average <= MAX_VALUE or not 1 <= min_run <= SLOTS:
            raise ValueError("invalid policy")
        self.slot_limit = slot_limit
        self.max_average = max_average
        self.min_run = min_run

    @gl.public.view
    def policy(self) -> str:
        return encode({"slot_limit_g_per_kwh": int(self.slot_limit),
                       "max_average_g_per_kwh": int(self.max_average), "minimum_run_slots": int(self.min_run)})

    @gl.public.view
    def current(self, day: str) -> str:
        parse_day(day)
        return self.revision(day, self.latest_revision.get(day, u256(0)))

    @gl.public.view
    def revision(self, day: str, revision_number: u256) -> str:
        parse_day(day)
        return self.history.get(f"{day}:{int(revision_number)}", "")

    @gl.public.write
    def attest(self, day: str) -> str:
        d = parse_day(day)
        # UTC, and a fixed one-day delay after closure to avoid provisional reads;
        # this is a local policy, not a guarantee of upstream data finality.
        midnight = datetime(d.year, d.month, d.day, tzinfo=timezone.utc)
        if datetime.now(timezone.utc) < midnight + timedelta(days=2):
            raise ValueError("observation day is not mature")
        url = source_url(d)
        slot_limit, max_average, min_run = int(self.slot_limit), int(self.max_average), int(self.min_run)

        def observe():
            response = gl.nondet.web.get(url)
            if response.status != 200 or response.body is None:
                raise ValueError("source HTTP error")
            actuals = extract_actuals(response.body, d)
            return encode(summarize(day, actuals, slot_limit, max_average, min_run))

        # Validators independently obtain the complete day and reconstruct
        # the canonical receipt. Even equal totals cannot hide changed slots.
        def validate(proposed: gl.vm.Result) -> bool:
            if not isinstance(proposed, gl.vm.Return) or type(proposed.calldata) is not str:
                return False
            try:
                return proposed.calldata == observe()
            except Exception:
                # Unavailable or invalid data cannot corroborate an attestation.
                return False

        candidate = gl.vm.run_nondet(observe, validate)
        previous = self.latest_revision.get(day, u256(0))
        if previous != 0:
            old = self.history[f"{day}:{int(previous)}"]
            if json.loads(old)["observation"] == json.loads(candidate):
                return old
        number = int(previous) + 1
        record = encode({"revision": number, "observation": json.loads(candidate)})
        self.history[f"{day}:{number}"] = record
        self.latest_revision[day] = u256(number)
        return record
