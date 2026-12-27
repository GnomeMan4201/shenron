# SHENRON Committed Demo Evidence

**Source:** `artifacts/demo/shenron_demo_run.jsonl`  
**SHA-256:** `6c8df17e8fafbccc1786d77d3d6351a3caa525e6059c090e714cd4c862a83d89`  

This is a recount of the committed, hash-locked synthetic fixture, not a new
simulation run. The records include generator output and supplemental layer
records. A declared flag is not independently observed runtime behavior.

| Metric | Value |
|---|---:|
| Total records | 50 |
| Distinct layer names | 41 |
| Distinct declared MITRE technique IDs | 36 |
| Distinct explicit signal labels | 40 |
| Records declaring synthetic and non-executable | 50 |
| Records satisfying the complete nested safety contract | 40 |
| Records missing at least one required nested field | 10 |
| Incorrect nested field values recorded | 0 |
| Strict nested contract verdict | INCOMPLETE |

Explicit run IDs: 1. Records without a run ID: 10.
Do not interpret the mixed fixture as a single complete campaign.

## Declared phase labels

| Phase | Records |
|---|---:|
| ADAPT | 10 |
| EXECUTE | 10 |
| OBSERVE | 10 |
| SIMULATE | 10 |
| beacon_emit | 3 |
| channel_establishment | 1 |
| data_transfer_sim | 1 |
| packet_weave | 3 |
| shell_dissolve_sim | 1 |
| shell_spawn_sim | 1 |

## Scope

The strict nested contract does not pass for the complete mixed fixture:
10 records have incomplete nested safety metadata. The basic
top-level flags are not a substitute for the complete contract. See
[Safety contract recount](safety_verification.md).

The technique IDs describe recorded synthetic labels, not confirmed detector
coverage. No claim about real-world validation, runtime safety, or detection
effectiveness follows from these counts.

Recompute both reports from the repository root with
`python scripts/verify_committed_demo.py --write`; check them without writing
with `python scripts/verify_committed_demo.py`.
