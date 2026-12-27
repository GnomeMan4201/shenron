# SHENRON Committed Demo Safety Contract Recount

**Source:** `artifacts/demo/shenron_demo_run.jsonl`  
**SHA-256:** `6c8df17e8fafbccc1786d77d3d6351a3caa525e6059c090e714cd4c862a83d89`  

This is a recount of the committed, hash-locked synthetic fixture, not a new
simulation run. The records include generator output and supplemental layer
records. A declared flag is not independently observed runtime behavior.

**Records checked:** 50  
**Strict nested contract verdict:** INCOMPLETE  
**Complete records:** 40  
**Records missing required nested fields:** 10  
**Incorrect nested field values recorded:** 0

| Nested field | Required | Pass | Incorrect | Missing |
|---|---|---:|---:|---:|
| `executable` | `False` | 40 | 0 | 10 |
| `network_connection` | `False` | 40 | 0 | 10 |
| `payload_present` | `False` | 40 | 0 | 10 |
| `portable_adversarial_procedure` | `False` | 40 | 0 | 10 |
| `real_file_written` | `False` | 40 | 0 | 10 |
| `shell_invoked` | `False` | 40 | 0 | 10 |
| `simulation_only` | `True` | 40 | 0 | 10 |
| `subprocess_spawned` | `False` | 40 | 0 | 10 |

Missing metadata is not evidence of an unsafe action, but cannot be counted as
passing verification. The strict verifier fails closed. Top-level
synthetic/non-executable declarations do not fill missing nested fields.
Neither this recount nor the safety metadata proves runtime isolation.

The CI safety job separately generates and validates fresh evidence; its PASS
is not a PASS of this mixed committed fixture.
