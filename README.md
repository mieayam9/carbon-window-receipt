# Carbon Window Receipt

A standalone GenLayer Intelligent Contract for **versioned historical grid-intensity receipts**. A scheduler or auditor can consume the same policy result without trusting one submitter to select data points. No frontend, LLM, custody, payment, or automatic workload scheduling.

## Policy and interface

Deploy with three integers: slot limit (gCO₂/kWh), maximum arithmetic daily average (gCO₂/kWh), and minimum uninterrupted duration in half-hour slots. Each instance holds one immutable policy. A UTC day meets it only if the sum of its 48 actual readings is at most 48 times the configured maximum average, and there is a run of at least the configured number of consecutive slots at or below the slot limit. There is no rounding before comparison.

Each receipt contains the full ordered vector, content digest, peak, count at or below the slot limit, and longest run and its earliest tied starting index (0 = 00:00 UTC; -1 means no run). This describes grid intensity, **not** workload-weighted emissions or carbon credits.

| Method | Result |
| --- | --- |
| policy() | Immutable policy as JSON |
| attest(day) | Permissionless write; append a changed observation or return the current revision unchanged |
| current(day) | Latest receipt, or empty string |
| revision(day, n) | Historical receipt, or empty string |

## Consensus and state

The leader fetches the fixed [NESO Great Britain national-intensity API](https://api.carbonintensity.org.uk/), checks coverage of all 48 exact UTC half-hours, and uses only the integer actual field. Days must have been closed for at least 24 hours at transaction time. The API may include an immediately adjacent row, which does not count. Missing actuals, duplicate starts or JSON keys, invalid intervals, readings outside 0–2000, and non-200 responses fail closed.

Validators run their own fetch and reconstruct the entire receipt. Reordering API rows or changing forecasts does not change the result. Changing even one actual reading invalidates the receipt, even if the daily totals and decision remain identical. The contract rejects a fabricated result or unavailable validator data. After consensus the receipt is saved under an ordered per-day revision; changed observations append and exact repeats do not. Past revisions are never overwritten.

A caller must explicitly request any refresh. This uses one trusted data publisher: consensus reduces reliance on the submitter, not on NESO. If NESO changes its data during voting, disagreement can delay acceptance. The lag is not a claim of publisher finality.

## Hosted validation

See the [Studio Dev test report](evidence/studio-dev-report.md) for the exact source digest, deployment, finalized live-data attestation, and finalized view result.

## Reproduce

Python 3.12+. No API keys or wallet required in Direct Mode:

    python -m pip install -r requirements.txt
    GENVM_VERSION=v0.6.0-rc19 python -m pytest -q
    GENVM_VERSION=v0.6.0-rc19 python scripts/replay_neso.py

The replay fetches a genuine historical response once, then replays that response against the Direct Mode contract and validator. On the verified 15 January 2025 response, the sum was 10,717 across 48 slots (mean ≈223.27 gCO₂/kWh), peak 249, 22 slots at or below 225, and the longest such run was 11 slots. Policy [225, 224, 4] passed. Data may change if NESO revises its history.

Optional local RPC demo (run the server and script in separate terminals using the same Python environment):

    python -m pip install 'genlayer-test[sim]==0.30.2'
    GENVM_VERSION=v0.6.0-rc19 glsim --port 4087 --validators 5 --no-browser
    GENVM_VERSION=v0.6.0-rc19 python scripts/smoke_glsim.py

The smoke script only targets loopback and uses a temporary simulator account and mocked responses. Neither Direct Mode nor GLSim is a hosted deployment. Before public submission, run the same constructor and historical day on a Portal-accepted network, verify successful and finalized deployment and attestation, confirm a finalized contract read and attach the real explorer link.

References: [NESO API](https://api.carbonintensity.org.uk/), [GenLayer Equivalence Principle](https://docs.genlayer.com/developers/intelligent-contracts/equivalence-principle), [Direct Mode](https://docs.genlayer.com/api-references/genlayer-test/direct), [GLSim](https://docs.genlayer.com/api-references/genlayer-test/glsim).
