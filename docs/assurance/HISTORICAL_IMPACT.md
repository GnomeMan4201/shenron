# Historical results: impact assessment

Which earlier SHENRON results can still be relied on. Measured 2026-12-26.

**No original result was changed.** One sentence naming the author's personal equipment was removed from `docs/devto_launch_article.md` at the author's request; it had no bearing on any result. Corrections belong in new, dated notes that link to the original.

## Main finding

Before `c3c1124` (2026-06-22), `--validate` could not fail for missing detections. It took its expectations from the manifest and accepted the same manifest as proof.

At `61e4f6c`, the commit of the APT kill chain article:

| Evidence | Coverage | Verdict |
|---|---|---|
| Real run | 100.0%, 25/25 | PASS |
| No records at all | 100.0%, 25/25 | PASS |

To reproduce: `docs/assurance/reproduce_zero_evidence.sh`. Running it with `c3c1124` gives 0.0%, FAIL.

This does not show the detections would have failed. It shows the published figure was not a measurement of them.

Counting only what the telemetry contained, the same scenario gives 1 full match, 6 or 7 partial matches and 17 or 18 misses out of 25, or 16% to 18%, FAIL. Four runs at `61e4f6c` and six on current `main` agree. In the published result, 24 of the 25 matches came from the manifest.

This is signal-name matching coverage, not detection effectiveness. `--validate` compares expected signal names with telemetry fields. It never runs a detection rule, so no result from it shows that a detection fired.

## Published results needing a correction

| Publication | Claim | Status |
|---|---|---|
| [Running a Full Multi-Stage Intrusion Simulation. Every Detection Fired.](https://dev.to/gnomeman4201/running-a-full-multi-stage-intrusion-simulation-every-detection-fired-3lk9) (`docs/devto_apt_kill_chain.md`) | 25/25, 100.0%, PASS; the headline | **Not supported** |
| Same article | 339 events | **Unverified.** A clean run at that commit wrote 43 |
| [Observable Adversarial Behavior, Not Portable Adversarial Procedure](https://dev.to/gnomeman4201/observable-adversarial-behavior-not-portable-adversarial-procedure-4mo6) (`docs/devto_launch_article.md`) | 31/31, 100.0%, PASS; v0.1.0 "PASS verdict" | **Not supported** |
| Same article | SHENRON contains no real network connections, subprocesses, shell execution or outside file writes | **Incorrect for v0.1.0 to v0.4.1.** See below |
| SHENRON v0.3.3 article (`docs/articles/devto_v033_release.md`) | 45.0%, FAIL | Not affected: a different engine. Not independently reproduced |
| Same article, footer | v0.3.3 "PASS verdict" | **Not supported.** v0.3.3 (`55e80c7`) has the same circular scorer |
| `docs/report/index.html` | Durability results | Already verified in `docs/report/VERIFICATION.md` |

The 31/31 result reproduces with no evidence: `docs/assurance/reproduce_launch_score.sh`.

### Real behavior in v0.1.0 to v0.4.1

The launch article says SHENRON performs no real network connections, subprocesses, shell commands or file writes outside its log folder. That was not true of these tags.

**Regular layers.** Of the 50 layers that `--run all` runs:

| Layer | What it really did | Tags |
|---|---|---|
| `dragons_breath_destructor` | deleted three folders in SHENRON's home folder: `logs`, `sandbox` and `core/execution_masks` | v0.1.0 to v0.4.0 |
| `obfuscated_skinwalker_dropper` | copied system programs into SHENRON's home folder, made them executable, and wrote shell wrappers for them. It looks for Android paths, so it does nothing on most systems | v0.1.0 to v0.3.3 |
| `phantom_thread_fabricator` | ran `ping -c 1 127.0.0.1` through a shell, and wrote temporary files | v0.1.0 to v0.4.1 |
| `encrypted_echo_chamber` | wrote a key and a message in SHENRON's home folder, outside its logs | v0.1.0 to v0.4.2 |

SHENRON's home folder is `~/.shenron` when these layers run through the old loader, which rewrites their paths, and `~/SHENRON` when a file is run directly. Running the first and third layers from v0.1.0 through its own loader, in a throwaway home folder, confirmed the deletions and the `ping`. The other two rows come from reading the code.

**Other files under `core/layers`.** Static analysis for process, shell and network calls:

| Tags | Python files | With real calls | Could not be parsed |
|---|---|---|---|
| v0.1.0, v0.2.0, v0.3.0 to v0.3.3 | 4,418 | 1,670 | 533 |
| v0.4.0, v0.4.1 | 4,405 | 1,663 | 533 |
| v0.4.2 | 36 | 0 | 0 |
| v0.4.4 | 55 | 0 | 0 |

In v0.1.0, 1,662 of the 1,670 are generated layer variants, 7 are in `core/layers/backups/`, and 1 is a regular layer. Whether the variants could run in normal use was not established.

The files were removed on 2026-05-18, but the tags still contain them. **Do not use any tag from v0.1.0 to v0.4.1.** The tags remain so that these findings can be reproduced.

Static analysis can miss calls that are built indirectly. Since v0.4.5, SHENRON also observes every layer while it runs; see `docs/SAFETY_MODEL.md`.

## Committed artifacts

SHA-256 values are the first 12 characters.

| Artifact | SHA-256 | Result |
|---|---|---|
| `artifacts/adaptation_demo_report.json` | `bab1450e5377` | **Rerun.** Reports 68 rules, 41 firing; now 69 and 44. Cause not established |
| `artifacts/mitre_gap_report_20260616.json` | `e9ee29e072ba` | **Recheck.** T1005, T1090 and T1119 come only from the six layers missing between 2026-06-25 and their restoration, which includes when this report was committed |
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

Revalidate anything produced by these commands. All listed PRs merged on 2026-12-26; v0.4.5 is the first release to contain them, so v0.4.4 and earlier are affected.

| Output | Affected from | Until | Why |
|---|---|---|---|
| `--validate` | 2026-05-16 | `c3c1124`, 2026-06-22 | Circular match |
| `--validate`, `--report-v2`, `--compare` | 2026-05-16 | #90 | Mixed evidence from earlier runs |
| Findings recorded by bananaTREE runs | 2026-05-16 | #103 | Copied from the scenario file, not detected |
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
