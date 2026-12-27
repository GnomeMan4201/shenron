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
| Lost code | Six layers missing since 2026-06-25, excluded by a `.gitignore` rule | this change | `test_layer_inventory.py` |

## Confirmed, not fixed

The first six have strict expected-failure tests in `tests/test_known_evidence_defects.py`. Fixing one makes its test fail until the marker is removed.

| Defect | Measured |
|---|---|
| bananaTREE phase findings are copied from the scenario file | A dry run with no evidence reports 8 findings |
| `validate --format json` mixes status lines into stdout | The output does not parse as JSON |
| Simultaneous runs sharing a log are not separated | Two runs, 81 records: one was credited with 78, the other with 0 |
| Corrupt lines inside a run's own evidence are dropped silently | One of two lines unreadable, still reported as the full recorded range |
| A malformed `shenron.config.yml` is ignored silently | Default scoring weights used |
| Unparsable Sigma rules are left out of mutation testing silently | Two rules on disk, one tested |
| `scripts/generate_demo_artifacts.py` emits events under names that are not layers | No test yet |
| `artifact verify latest` checks the whole log, not the latest run | No test yet |
| `llm_prompt_injector` and `windows_event_log_sim` are missing from the manifest | No test yet |
| Documents give different layer counts | 61 implemented, 59 in the manifest, 50 in some documents |
| Most raw layer logs lack the nested safety block | 82 of 1,030 records have it |

## Suspected

| Suspicion | What would settle it |
|---|---|
| The APT article's 339 events came from several runs in one log. A clean run at that commit wrote 43, and the log is known to accumulate. | The original log |
| Adaptation swallows some target-extraction errors | A failing input that changes a reported number |

**Cleared:** strict and tolerant matching gave the same results across 14 campaigns. The drift check fails, as it should, when it has no data.

## Errors made during this audit

- **#94 and the first version of these documents said six layers were never written. That was wrong.** They existed under older names. The rename in `8fac881` (2026-06-25) deleted the old files, and a `.gitignore` rule silently excluded the new ones, because it matched any six-letter word inside a name, such as `covert_tunnel_sim`. They were recovered from history, and the examples #94 had reduced were restored.

- #89 selected a run's records by timestamp. Two layers write no usable timestamp, so records were missed. #90 replaced this with recorded byte ranges.
- #91 let the HTML report say PASS without applying the full safety contract. #96 corrects it.
- The silent loss of corrupt lines listed above is in code that #90 added.
