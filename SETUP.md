# SHENRON Dashboard — Setup

The React dashboard is an optional local research interface, not an authenticated
public service. Start from a normal clone of this repository; no files need to
be copied from another checkout.

## Prerequisites

- Python 3.10–3.12 (the versions tested in CI)
- Node.js 22.12+ (22.x) and npm (dashboard build verification)
- Package-index and npm registry access for installation

## Install and launch

From the repository root:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -c constraints/ci.txt -e . -r requirements-dashboard.txt
python -m pip check
npm ci --prefix frontend
npm run build --prefix frontend
python app.py
```

On Windows, activate with `.venv\Scripts\activate` before the remaining commands.

Open http://127.0.0.1:5000. The dashboard binds to loopback by default and has no
authentication. Do not expose it on public networks or use it with sensitive
data. The core dependency versions follow the CI constraints; the optional
Flask dependency uses a compatible version range, not a fully locked environment.
The frontend uses the committed npm lockfile. CI rejects reported high or critical
frontend dependency advisories using `npm audit --audit-level=high`.

For a local build and read-only endpoint smoke check (without running a server):

```bash
python scripts/check_dashboard.py
```

The smoke check exercises the built index, its referenced local assets, health,
rule inventory, and the committed demonstration artifact. It is distinct from
rule evaluation and from testing every interactive view.

## Development mode

With the virtual environment activated, run the backend with `python app.py`.
In a separate terminal, run `npm run dev --prefix frontend`, then open
http://127.0.0.1:5173. Vite proxies API requests to the local Flask backend.
Do not use a public host setting.

## What each view shows

| View | Meaning |
|---|---|
| Brittleness Scoreboard | Inventory and explicit evaluation of Sigma rules against evidence; not proof of operational detection effectiveness |
| Campaign Artifact | JSONL evidence and suggested related rules based on declared MITRE tags; these are not evaluated rule matches |
| Scenario Comparison | Synthetic scenario comparisons |
| MITRE Coverage | Taxonomy and rule-tag inventory; not proof of actual coverage |
| Adaptation Engine | Controlled synthetic experiment results |
| MITRE drift widget | Explicit refresh fetches current ATT&CK data; this requires network access |

The dashboard does not perform a drift fetch automatically on initial load. Use
the drift check button only when you intend to contact the external data source.
The historical static [research report](docs/report/index.html) is not the live
dashboard; see its [verification notes](docs/report/VERIFICATION.md).

For the committed demonstration evidence and its incomplete nested safety
metadata, see the [recount](artifacts/demo/shenron_demo_report.md) and
[safety report](artifacts/demo/safety_verification.md).

To choose a different local port, set PORT (e.g. `PORT=8080 python app.py`).
