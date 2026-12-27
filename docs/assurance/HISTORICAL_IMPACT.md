# Historical results: impact assessment

Which earlier SHENRON results can still be relied on. Measured 2026-12-26.

**No original report, article or artifact was changed.** Corrections belong in new, dated notes that link to the original.

## Main finding

Before `c3c1124` (2026-06-22), `--validate` could not fail for missing detections. It took its expectations from the manifest and accepted the same manifest as proof.

At `61e4f6c`, the commit of the APT kill chain article:

| Evidence | Coverage | Verdict |
|---|---|---|
| Real run | 100.0%, 25/25 | PASS |
| No records at all | 100.0%, 25/25 | PASS |

To reproduce: `docs/assurance/reproduce_zero_evidence.sh`. Running it with `c3c1124` gives 0.0%, FAIL.

This does not show the detections would have failed. It shows the published figure was not a measurement of them.

## Published results needing a correction

| Publication | Claim | Status |
|---|---|---|
| [Running a Full Multi-Stage Intrusion Simulation. Every Detection Fired.](https://dev.to/gnomeman4201/running-a-full-multi-stage-intrusion-simulation-every-detection-fired-3lk9) (`docs/devto_apt_kill_chain.md`) | 25/25, 100.0%, PASS; the headline | **Not supported** |
| Same article | 339 events | **Unverified.** A clean run at that commit wrote 43 |
| [Observable Adversarial Behavior, Not Portable Adversarial Procedure](https://dev.to/gnomeman4201/observable-adversarial-behavior-not-portable-adversarial-procedure-4mo6) (`docs/devto_launch_article.md`) | 31/31, 100.0%, PASS; v0.1.0 "PASS verdict" | **Not supported** |
| SHENRON v0.3.3 article (`docs/articles/devto_v033_release.md`) | 45.0%, FAIL | Not affected: a different engine. Not independently reproduced |
| `docs/report/index.html` | Durability results | Already verified in `docs/report/VERIFICATION.md` |

The 31/31 run was not itself reproduced, because v0.1.0 could not run scenarios from a clean checkout. The same circular scorer is in that version: all 44 layers with expectations scored 100% with no evidence.

For comparison, v0.4.4 on a clean log:

| Scenario | Coverage | Verdict |
|---|---|---|
| `apt_kill_chain` | 16.0% | FAIL |
| `basic_c2_persistence` | 23.1% | FAIL |
| `recon_to_exfil` | 15.0% | FAIL |

These are not corrected values for the articles. The code, manifest and scoring differ between versions.

## Committed artifacts

SHA-256 values are the first 12 characters.

| Artifact | SHA-256 | Result |
|---|---|---|
| `artifacts/adaptation_demo_report.json` | `bab1450e5377` | **Rerun.** Reports 68 rules, 41 firing; now 69 and 44. Cause not established |
| `artifacts/mitre_gap_report_20260616.json` | `e9ee29e072ba` | **Recheck.** T1005, T1090 and T1119 are now covered only by unwritten layers |
| `artifacts/llm_manipulation/scenario_run.jsonl` | `263cc98a4112` | **Contract FAIL.** 6 of 12 records lack required safety fields |
| `artifacts/diff_apt29_seeds.json` | `de86c72847c6` | Reproduces exactly |
| `artifacts/diff_demo_self.json` | `9bb807aac354` | Reproduces exactly |
| `artifacts/diff_cross_scenario.json` | `196fffca0594` | Reproduces exactly |
| `artifacts/fuzz_c2_coverage_report.json` | `1331cf1eec89` | Original status reproduces; other fields not checked |
| `artifacts/fuzz_full_kill_chain_report.json` | `aa82bf1809bf` | Original status reproduces; other fields not checked |
| `artifacts/shenron_demo_run.jsonl` | `f262ad9efe23` | Contract PASS |
| `artifacts/windows_events/scenario_run.jsonl` | `a47c9b5e2d38` | Contract PASS |
| `artifacts/demo/shenron_demo_run.jsonl` | `6c8df17e8faf` | Contract FAIL by design |

No committed artifact contains evidence invented by the campaign builder.

**Not assessed:** `artifacts/shenron_demo_report.md`, `artifacts/demo/shenron_demo_report.md`, `reports/ci/drift_gate_report.md` and `docs/evidence/identity-generation-50.csv`.

## Your own saved outputs

Revalidate anything produced by these commands. All listed PRs merged on 2026-12-26; no tagged release contains them yet, so v0.4.4 is still affected.

| Output | Affected from | Until | Why |
|---|---|---|---|
| `--validate` | 2026-05-16 | `c3c1124`, 2026-06-22 | Circular match |
| `--validate`, `--report-v2`, `--compare` | 2026-05-16 | #90 | Mixed evidence from earlier runs |
| HTML reports | 2026-05-17 or earlier | #91, then #96 | PASS was hard-coded. **Evidence was not escaped, so do not open old HTML reports built from untrusted evidence** |
| `doctor` | 2026-06-02 | #93 | Pooled runs |
| Operator dashboard and screenshots | 2026-06-06 | #97 | Matched text, not results |
| Campaign evidence | 2026-06-22 | #92 | May contain invented records; look for `stub_artifact` |
| `--validate-sigma`, `--validate-sigma-dir`, `--report-html`, `--quickstart` | 2026-06-25 | #98 | Used the limited engine |
| `validate --scenario` | 2026-06-26 | #99 | Scored the demo |

## How to revalidate

1. Keep the original file and record its SHA-256.
2. Use a version with the fixes above and an empty `SHENRON_HOME`.
3. Record the commit, command, seed and evidence hash beside the new result.
4. Publish the new result as a dated addendum. State what changed and why.
