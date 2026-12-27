# SHENRON Safety Model

## What the safety boundary means

SHENRON generates synthetic telemetry that represents the *observable shape* of
adversarial behavior — the logs and events a defender would see — without containing
the procedure that would make that behavior executable or portable.

## Safety contract fields

The complete nested `safety` block uses these fields (canonical source: `core/safety/contract.py`). Generators and strict verification use this contract; older or supplemental records may omit fields.

| Field | Required value | Meaning |
|---|---|---|
| `simulation_only` | `true` | This event is synthetic. It does not represent real activity. |
| `executable` | `false` | No executable code is present or was run to produce this event. |
| `payload_present` | `false` | No payload, shellcode, or exploit is embedded in this artifact. |
| `portable_adversarial_procedure` | `false` | No portable adversarial procedure is encoded in this artifact. |
| `network_connection` | `false` | No real network connection was made to produce this event. |
| `subprocess_spawned` | `false` | No real subprocess was spawned to produce this event. |
| `real_file_written` | `false` | No real files outside the SHENRON log directory were written. |
| `shell_invoked` | `false` | No shell was invoked to produce this event. |

The [committed mixed demo fixture](../artifacts/demo/safety_verification.md) contains 40 records that pass the complete nested contract and 10 with missing nested metadata. Its strict verdict is INCOMPLETE; the top-level flags are not a substitute. Freshly generated CI evidence is verified separately. Missing metadata is not itself proof of unsafe execution, and the contract is not runtime isolation.

## Verdicts

SHENRON never fills in a missing declaration. Only PASS exits 0.

| Evidence | Verdict |
|---|---|
| Complete, valid contract | PASS |
| Some safety metadata, but not the full contract | INCOMPLETE |
| Invalid value, or statements that contradict each other | FAIL |
| No safety metadata at all, as in records from old versions | UNVERIFIED |

A file takes the worst verdict among its records: FAIL, then INCOMPLETE, then UNVERIFIED. `audit bundle` accepts only PASS unless you add `--allow-incomplete`, which labels the bundle and never accepts FAIL.

PASS means that the records *declare* a complete contract. It does not prove what happened.

## Declared and observed

While a layer runs, SHENRON observes it through Python's audit events and writes the result to `logs/layer_executions.jsonl`.

| Contract field | Basis |
|---|---|
| `network_connection`, `subprocess_spawned`, `shell_invoked`, `real_file_written` | Observed |
| `simulation_only`, `executable`, `payload_present`, `portable_adversarial_procedure` | Declared only; explicitly unverified |

A layer seen doing something the contract rules out is reported as failed, whatever its records say. Campaign evidence carries only the four observed fields, so its verdict is INCOMPLETE.

Observation has limits. Native code called through `ctypes` or an extension module can act without an audit event, and nothing is blocked. It is not isolation.

## What canonical synthetic layers are designed to avoid

- Executable payloads or shellcode
- Real network connections or socket bindings
- Subprocess spawning or shell command execution
- Real file writes outside its own log directory
- Exploit code of any kind
- Portable adversarial procedures

## This is an architectural constraint, not a disclaimer

The layer loader (`discover_canonical()`) only loads canonical layers. All 51 canonical
layers were audited in v0.4.0 to verify compliance with the safety contract.
`obfuscated_skinwalker_dropper` was rewritten in v0.4.0 after audit found real
filesystem writes in the pre-v0.4.0 implementation.

## Verifying the safety contract

```bash
# Validate safety contract on any artifact
python3 shenron.py schema validate --events artifacts/demo/shenron_demo_run.jsonl

# Run dry-run across all layers
python3 shenron.py run all --dry-run
```

## CLI utility subprocess use

`shenron.py` may invoke local SHENRON helper scripts (e.g. `scripts/generate_demo_artifacts.py`)
via `sys.executable`. This is a CLI utility call, not adversarial simulation.
The safety contract fields above apply to generated telemetry records, not to CLI scaffolding.
