# Fedora audit — pySigma dependency isolation (BB-UPSTREAM-011)

Date: 2026-12-23
Frozen SHENRON source: `e2d23d0957f33272b809d942d133cc9e7c8e1fbc` (0.4.4).
Scope: diagnostic, isolated audit branch; not an RPM build, package submission, or release change.

## Previous compatibility evidence

[Four-job Fedora matrix](https://github.com/GnomeMan4201/shenron/actions/runs/51288618038): Fedora 44 (Python 3.14.11) and Fedora 45 (Python 3.15.3), each with pySigma 1.3.3 and 2.5.0. All jobs completed successfully. Each source-suite log contains 1,485 passes, 5 skips and 10 expected failures (1,500 outcomes); 5,940 passes, 20 skips and 40 expected failures across repeated executions. Wheel installation used PyPI dependencies; this does not establish RPM dependency closure. Older pySigma was evaluated diagnostically, not endorsed for production.

## Experiment

Fedora 44, installed SHENRON 0.4.4 wheel, pySigma 2.5.0. Run from /tmp, verify the evaluator is imported from the virtual environment rather than the checkout. Use an unchanged wheel and neutral synthetic fixtures, compare before and after uninstalling only pySigma from the virtual environment. Confirm both distribution metadata and the import-based availability check. Transitive dependencies remain installed: this isolates removal of pySigma, not a minimal dependency installation. The absent stage intentionally violates the existing package's Requires-Dist; pip check reports the missing requirement. The experiment records API outcomes, CLI return codes and stdout/stderr, wheel hash, installed versions, fixtures, and source commit.

| Case | Expected | pySigma present | pySigma absent |
|---|---|---|---|
| Simple positive | TRIGGERED (1) | TRIGGERED (1) | TRIGGERED (1) |
| Simple negative | NOT_TRIGGERED (0) | NOT_TRIGGERED (0) | NOT_TRIGGERED (0) |
| Numeric field positive | TRIGGERED (1) | TRIGGERED (1) | NOT_TRIGGERED (0) |
| Numeric exclusion | NOT_TRIGGERED (0) | NOT_TRIGGERED (0) | TRIGGERED (1) |
| Invalid condition | ERROR (0) | ERROR (0) | ERROR (0) |
| Malformed input | ArtifactInputError | ArtifactInputError | ArtifactInputError |

Two of six API fixture expectations are violated without pySigma, in both executions. This demonstrates a false negative and a false positive in the tested unsupported configuration; it is not an estimate of an overall error rate or evidence of full backend equivalence. The invalid-condition case returns an ERROR verdict but CLI status 0 in both stages, while malformed input exits 3. The latter distinction warrants separate CLI contract review.

## Reproduction and provenance

- [First run](https://github.com/GnomeMan4201/shenron/actions/runs/51295805695), commit `bb475005872680a8e4df03306461bcc38cfb5cb0`: both stages executed and recorded outcomes, but the final report comparison failed because the minimal container lacked diff. [Evidence artifact](https://github.com/GnomeMan4201/shenron/actions/runs/51295805695/artifacts/17645828084) was uploaded.
- [Corrected run](https://github.com/GnomeMan4201/shenron/actions/runs/51296100556), commit `76525645a3d1d44d3832bde8332ab43111984068`: replaced external diff with standard-library difflib, successfully completed all steps, and reproduced all 12 stage/case observations. [Evidence artifact](https://github.com/GnomeMan4201/shenron/actions/runs/51296100556/artifacts/17646842823).
- Successful diagnostic execution means the observations were collected, not that the fallback passed every fixture.
- Both artifacts contain the underlying fixtures, reports and environment snapshots; GitHub artifact availability may expire.

## Engineering decision

Keep pySigma mandatory. Do not weaken dependency metadata, relax semantic tests, or silently replace the backend to obtain an easier RPM build. Before considering an optional split, define a supported capability contract and explicit backend reporting, require unsupported semantics to be distinguishable from valid negatives, and add regression coverage ensuring excludes cannot produce a misleading qualification. Review rule-error exit codes separately. Continue investigating Fedora-compatible dependency closure and package namespace and licensing concerns. No upstream submission or production changes were made.
