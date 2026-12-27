# Evidence-integrity findings

Audit of SHENRON at `94a9e1b`, 2026-12-26. The fixes in #92 to #100 merged the same day, ending at `5d073dc`. It asks one question: can SHENRON report success that its evidence does not support?

**Confirmed** means a command or test reproduced the defect. **Suspected** means it was seen in code or data and not proven. See [HISTORICAL_IMPACT.md](HISTORICAL_IMPACT.md) for the effect on earlier results.

## Pattern

Most findings share one of three causes:

1. **The answer was used as the evidence.** Expected results were copied into observed results.
2. **Failure was treated as absence.** Errors were swallowed, then reported as "nothing wrong".
3. **Each output decided for itself.** The CLI, JSON, HTML and dashboard each had their own rule for success.

## Confirmed, fixed before this audit widened

| Defect | PR | Regression test |
|---|---|---|
| `--verify-safety` exited 0 when the contract was not confirmed | #87 | `tests/test_verify_safety_exit_status.py` |
| Unseeded assumption validation could not be replayed | #88 | `tests/test_validate_all_replay.py` |
| `--report` was broken, then used the wrong records | #89, #90 | `tests/test_run_scoped_evidence.py` |
| Run commands mixed evidence from earlier runs | #90 | `tests/test_run_scoped_evidence.py` |
| HTML report hard-coded PASS and did not escape evidence | #91 | `tests/test_html_report_safety.py` |

## Confirmed, fixed by #92 to #100

| Area | Defect | PR | Regression test |
|---|---|---|---|
| Circular evidence | `--validate` could match the manifest against itself | #95 | `test_validation_requires_evidence.py` |
| Failure propagation | Crashed layers counted as executed; campaigns invented evidence for them | #92 | `test_layer_failure_propagation.py` |
| Run isolation | `doctor` pooled every run and always exited 0 | #93 | `test_doctor_execution_scope.py` |
| Invalid references | Three of four example scenarios named layers that do not exist | #94 | `test_example_scenarios.py` |
| Output disagreement | Outputs gave different safety verdicts for the same evidence | #96 | `test_safety_verdict_consistency.py` |
| False success | Dashboard showed 21 of 21 rules triggered; the real result is 3 of 28 | #97 | `test_operator_dashboard.py` |
| Output disagreement | Legacy Sigma commands silently used a different engine | #98 | `test_sigma_engine_consistency.py` |
| Attribution | `validate --scenario` scored the demo under another scenario's name | #99 | `test_validate_scenario_evidence.py` |
| Exit codes, bad input | Missing, malformed or empty evidence was often a success | #100 | `test_evidence_input_errors.py`, `test_sigma_cli_contract.py` |

## Confirmed, fixed by #102 to #105

| Area | Defect | PR | Regression test |
|---|---|---|---|
| Lost code | Six layers missing since 2026-06-25, excluded by a `.gitignore` rule | #102 | `test_layer_inventory.py` |
| False success | bananaTREE findings were copied from the scenario file; a dry run reported them too | #103 | `test_run_evidence_integrity.py` |
| Run isolation | Simultaneous runs sharing a log were not separated: two runs wrote 81 records, one was credited with 78 and the other with 0 | #103 | `test_run_evidence_integrity.py` |
| Corrupt evidence | Unreadable lines in a run's own evidence were dropped silently | #103 | `test_run_evidence_integrity.py` |
| Attribution | `artifact verify latest` checked the whole log | #103 | `test_run_evidence_integrity.py` |
| Bad input | A malformed `shenron.config.yml` was replaced by defaults silently | #104 | `test_ignored_input.py` |
| Bad input | Unparsable rules were left out of mutation testing silently | #104 | `test_ignored_input.py` |
| Output | `validate --format json` and `doctor --json` mixed status lines into stdout | #104 | `test_ignored_input.py` |
| Attribution | The demo generator used names that are not layers without saying so: 34 of 40 | #105 | `test_layer_inventory.py` |
| Inventory | Two layers were missing from the manifest, and documents gave different counts | #105 | `test_layer_inventory.py` |

With findings detected instead of copied, the four example scenarios show 6 of 55 expected signals in one full run. Before, they reported all 55. Expected names must match a telemetry field exactly, so part of this gap may be naming.

## Confirmed, fixed for v0.4.5

| Area | Defect | Regression test |
|---|---|---|
| Fabricated evidence | The campaign builder filled in safety declarations that layers had not made, and wrote a stand-in record for a layer that emitted nothing | `test_fail_closed_safety.py` |
| Safety contract | Missing, legacy and invalid declarations all read as FAIL, or as different things in different outputs | `test_fail_closed_safety.py` |
| Lost evidence | Three layers built their events and discarded them, yet counted as executed: `obfuscated_skinwalker_dropper`, `signature_mutation_sim`, `thread_injection_sim` | `test_layer_inventory.py` |
| Outside writes | Loading SHENRON created empty folders in `~/.shenron`, ignoring `SHENRON_HOME` | `test_release_gates.py` |
| Exit codes | `--validate` exited 0 with a FAIL verdict. `quickstart` and `campaign --stress-test` exited 0 when they had not run | `test_release_gates.py`, `scripts/check_installed_wheel.sh` |

## Confirmed, found while preparing the release candidate

| Area | Defect | Regression test |
|---|---|---|
| Guard coverage | The LLM manipulation scenario and `--stats` ran layers without the guard. The scenario is reachable only from Python code | `test_preventive_enforcement.py` |
| Failure propagation | The same scenario hid layer failures and returned a shorter result | `test_preventive_enforcement.py` |
| Fabricated evidence | The same scenario set `simulation_only` on a layer's record itself. The layer already states it, so no result changed | removed |
| Public statements | `SAFETY_MODEL.md` cited a v0.4.0 audit that missed three unsafe layers, and `ARCHITECTURE_OVERVIEW.md` described namespaces as isolation | corrected |

## Known limitations

- `--stats` reports 4,278 layer variants, a count stored in the manifest. Those files were removed in May 2026.

- `--validate` accepts a partial match when half of the words agree. It measures naming, not detection.
- Four safety fields cannot be observed: `simulation_only`, `executable`, `payload_present` and `portable_adversarial_procedure`. They stay declared only, so campaign evidence reads as INCOMPLETE.
- The runtime guard is not a sandbox. Code in the same process can switch it off, and native code that is already loaded can act without being seen.
- `dependency_confusion_sim` gives all its records the same `artifact_id`. That layer and `llm_shroud_writer` write no session ID.
- On Windows, simultaneous runs that share a log are not separated.
- The Python wheel does not include the manifest, taxonomy or demo evidence. Commands that need them report an error or a failing score.

## Suspected

| Suspicion | What would settle it |
|---|---|
| The APT article's 339 events came from several runs in one log. A clean run at that commit wrote 43, and the log is known to accumulate. | The original log |
| Adaptation swallows some target-extraction errors | A failing input that changes a reported number |

**Cleared:** strict and tolerant matching gave the same results across 14 campaigns. The drift check fails, as it should, when it has no data.

## Errors made during this audit

- `docs/SAFETY_MODEL.md` said that the guard covered every layer. It did not cover the two routes above. A search of every way to run a layer, done only for the release candidate, found them.
- With enforcement switched off, the `exec` test really replaced the pytest process. Every gate then failed for lack of results, which hid which gate had caught the change. That test now runs in its own process.
- The first `probe.py` could have run unsafe layers in a reader's own home folder if started by hand. It now refuses to run outside its container.

- The withdrawal warning first covered v0.1.0 only, then stopped at v0.4.1. v0.4.2 also has an affected layer and the broken validator. The maintainer's review caught this.
- The runtime observer was described as proof that layers wrote only to the logs. It watched layers run, but not SHENRON's own loading, which created folders in `~/.shenron`. A locked-down container exposed it, and a release gate now compares the file system itself.
- The first version of the guard missed threads on Python 3.10, which raises no event for them. The suite caught it on 3.10 after it passed on 3.13.
- One full test run was invalid, because the working copy was switched to another branch while it ran. Test runs now use their own copy.
- `58c5802` was pushed with a failing test, because a command did not stop when the test failed. The next commit fixed it.
- The first test of old layers returned no results for v0.1.0 to v0.3.3. That was almost read as "no effects". The cause was a fixed path in those versions, which changes who was affected.

- #92's description said that a campaign layer which emits nothing causes an error. It did not; the stand-in record remained until v0.4.5.
- The first scan of old tags covered v0.1.0 only and looked only for process, shell and network calls. It missed seven more tags, and layers that deleted or wrote real files.

- **#94 and the first version of these documents said six layers were never written. That was wrong.** They existed under older names. The rename in `8fac881` (2026-06-25) deleted the old files, and a `.gitignore` rule silently excluded the new ones, because it matched any six-letter word inside a name, such as `covert_tunnel_sim`. They were recovered from history, and the examples #94 had reduced were restored.

- #89 selected a run's records by timestamp. Two layers write no usable timestamp, so records were missed. #90 replaced this with recorded byte ranges.
- #91 let the HTML report say PASS without applying the full safety contract. #96 corrects it.
- The silent loss of corrupt lines listed above is in code that #90 added.
