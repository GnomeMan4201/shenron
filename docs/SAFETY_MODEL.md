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

## Observation, enforcement and assurance

These are three different things. SHENRON does all three, within limits.

| | What it does | Where |
|---|---|---|
| **Observation** | Detects and records a prohibited action | `core/safety/observer.py` |
| **Enforcement** | Stops the action before it takes effect | The same guard, raising inside Python's audit event |
| **Assurance** | Leaves evidence of what was attempted, blocked or not checked | `logs/layer_executions.jsonl`, `artifact verify latest`, release gates |

The guard covers a layer while it loads and while it runs through SHENRON: every `run`, `--scenario`, `campaign` and validation command, `--stats`, and the LLM manipulation scenario.

| Action | Result |
|---|---|
| Starting a process or shell, directly or through `os.system`, `popen`, `fork`, `exec` or `posix_spawn` | Blocked |
| Connecting, binding, sending or looking up a name on the network | Blocked |
| Writing, deleting, renaming, copying or changing permissions outside SHENRON's logs | Blocked |
| Loading or calling native libraries through `ctypes`, opening a SQLite file outside the logs | Blocked |
| Starting a thread, which could act after the layer ends, or signalling a process | Blocked |

A blocked attempt is recorded and the layer is reported as failed, even if its code catches the error.

Each execution record states `attempted`, `outcome` (`clean`, `blocked` or `observed`), `enforced`, and the fields that cannot be observed. It is tied by hash to the log records the layer wrote. SHENRON writes this record itself, so it is not independent proof. A release gate checks independently, by comparing the file system before and after a full run.

| Contract field | Basis |
|---|---|
| `network_connection`, `subprocess_spawned`, `shell_invoked`, `real_file_written` | Observed and enforced |
| `simulation_only`, `executable`, `payload_present`, `portable_adversarial_procedure` | Declared only; explicitly unverified |

Campaign evidence carries only the four observed fields, so its verdict is INCOMPLETE.

### This is not a sandbox

The guard protects against mistakes in SHENRON's own layers. It does not contain hostile code:

- Code in the same process can switch the guard off. `tests/test_preventive_enforcement.py` demonstrates this.
- Native code that is already loaded, or in an extension module, can act without an audit event. What Python reports also differs between versions.
- Commands that are not layers, such as the ATT&CK download, are not guarded.
- Running a layer file directly, or importing one from your own code, skips the guard. Two scripts in `research/` do this. They are not part of the RPM or the wheel.

### OS-level isolation

To run layers you do not trust, use isolation that the operating system enforces. These options were tested with code that first switches the Python guard off, then deletes one file and creates two:

| Setup | File deleted | Files created |
|---|---|---|
| Container, default settings, folder shared read-write | yes | yes |
| Container, locked down as below | no | no |

```bash
mkdir -p shenron-logs
podman run --rm --network none --read-only --cap-drop all \
  --security-opt no-new-privileges --tmpfs /tmp \
  -v "$PWD":/src:ro -v "$PWD/shenron-logs":/logs -w /tmp \
  -e SHENRON_HOME=/logs -e PYTHONDONTWRITEBYTECODE=1 \
  IMAGE python3 /src/shenron.py run all
```

`IMAGE` needs Python 3.10 or later with PyYAML and pySigma. A full run completes under these settings: all 61 layers pass and only `shenron-logs` changes.

**Landlock** was also evaluated. It is a Linux feature that restricts a process without root. A prototype limited writes to the log folder and blocked TCP, and it stopped an escape that used native code. It does not stop new processes, works only on recent Linux kernels, and would need its own design and tests. It is not part of v0.4.5.

## What canonical synthetic layers are designed to avoid

- Executable payloads or shellcode
- Real network connections or socket bindings
- Subprocess spawning or shell command execution
- Real file writes outside its own log directory
- Exploit code of any kind
- Portable adversarial procedures

## This is an architectural constraint, not a disclaimer

The layer loader (`discover_canonical()`) only loads canonical layers. An audit
for v0.4.0 found real file writes in `obfuscated_skinwalker_dropper`, which was rewritten.
That audit missed three other layers that performed real actions in v0.4.0. See the
[safety advisory](assurance/HISTORICAL_SAFETY_ADVISORY.md). Since v0.4.5, a runtime guard
and release gates check every layer.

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
