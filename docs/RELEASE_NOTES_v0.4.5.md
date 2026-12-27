# SHENRON v0.4.5: Evidence Integrity & Assurance

This release corrects results. It adds no new simulation features.

An audit in December 2026 found that SHENRON could report success that its evidence did not support. This release fixes the confirmed defects, withdraws the affected versions, and adds release gates so that the same failures cannot return unnoticed.

## Withdrawn versions

**Do not use any tag from v0.1.0 to v0.4.2.** See the [safety advisory](assurance/HISTORICAL_SAFETY_ADVISORY.md) for conditions, impact and recovery.

- Four layers performed real actions, including deleting folders in SHENRON's own home folder and running a shell command.
- Validation reported 100% coverage and PASS with no evidence at all.

The tags remain only so that the findings can be reproduced.

## Corrected public claims

| Article | Claim | Correction |
|---|---|---|
| Every Detection Fired | 25/25, 100% | No detection rule ran. The telemetry supports 16% to 18% signal-name matching |
| Observable Adversarial Behavior | 31/31, 100% | The same score results from no evidence |
| Observable Adversarial Behavior | No real network, process, shell or outside file activity | Incorrect for v0.1.0 to v0.4.2 |
| SHENRON v0.3.3 | PASS verdict | Came from the same scorer |

Signal-name matching coverage is not detection effectiveness. Details: [historical impact](assurance/HISTORICAL_IMPACT.md).

## What changed

- **Validation** counts only telemetry from the run being scored.
- **Runs** that share a log take turns, and unreadable evidence is reported instead of dropped.
- **Nine layers recovered.** Six were missing because of a `.gitignore` rule. Three ran but discarded their telemetry. SHENRON now has 61 layers; 58 of them emit telemetry.
- **The safety contract fails closed.** SHENRON never fills in a missing declaration.
- **Layers run under a guard.** It blocks connections, processes and outside file changes before they happen, records the attempt, and reports the layer as failed. It protects against mistakes, not hostile code.
- **Outputs agree.** The CLI, JSON, HTML, dashboard and audit bundle use the same rules.

| Evidence | Verdict |
|---|---|
| Complete, valid contract | PASS |
| Part of the contract missing | INCOMPLETE |
| Invalid or contradictory | FAIL |
| No safety metadata | UNVERIFIED |

## Before you upgrade

**Scripts that relied on exit status 0 may now stop.** Commands exit nonzero when:

- a layer crashes
- evidence is missing, empty or unreadable
- an assumption is not supported
- `doctor` finds gaps
- `--validate` does not reach PASS
- a safety contract is anything but PASS

Also:

- `audit bundle` needs `--allow-incomplete` for campaign evidence.
- `validate --format json` and `doctor --json` print only JSON.
- A broken `shenron.config.yml` is an error.

## Known limitations

- `--validate` compares names and accepts partial matches. To test rules, use `shenron sigma validate-dir`.
- Four safety fields can be declared but not observed. Campaign evidence is therefore INCOMPLETE.
- **The guard is not a sandbox.** Code in the same process can switch it off, and some native code can act without being seen. `docs/SAFETY_MODEL.md` gives a tested container setup for real isolation.
- Telemetry is synthetic. No result predicts how a detector performs in production.
- The Python wheel does not include the demo evidence, manifest or taxonomy.

The full list is in [the findings](assurance/FINDINGS.md).

## Check it yourself

```bash
docs/assurance/reproduce_zero_evidence.sh   # 0 records, 100.0%, PASS at the article's commit
docs/assurance/reproduce_launch_score.sh    # 0 records, 31 of 31 at v0.1.0
python3 scripts/check_release_gates.py      # every gate passes in this release
```

## RPM packages

RPMs were built and installed locally in Fedora 45 and CentOS Stream 10 containers. Results and hashes are in [the verification record](assurance/VERIFICATION_RUNS.md). These are local results. They are not hosted Packit builds, and **SHENRON has not been submitted to or accepted by Fedora**.
