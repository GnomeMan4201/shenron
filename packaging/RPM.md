# Using SHENRON from the RPM

After installation this guide is at `/usr/share/doc/shenron/RPM.md`.

## Quick start

Work in a directory you can write to:

```bash
shenron quickstart
shenron campaign --scenario apt29-style --output campaign.jsonl
shenron audit bundle --events campaign.jsonl --out audit --allow-incomplete
```

Where a README example says `python3 shenron.py`, run `shenron`.

## Where files go

| Path | Contents |
|---|---|
| `/usr/share/shenron` | Program, bundled Sigma rules, assumptions and demo evidence (read-only) |
| `./reports`, `./artifacts` | Output, in the directory you run from |
| `~/SHENRON` | Logs and history; set `SHENRON_HOME` to move it |

A `sigma/rules`, `assumptions/examples`, `shenron.config.yml` or
`shenron_manifest.json` in the current directory is used instead of the bundled
copy. Run from an empty directory to use the bundled data.

## Commands that need a source checkout

These use developer files that the RPM does not include:

| Command | From the RPM |
|---|---|
| `--demo` (and `--charts`) | Fails: the demo generator is not packaged. Use `campaign` instead. |
| `--release-demo` | Fails: the release scripts are not packaged. |
| `health` | The test step fails. Run `shenron run all`, then `shenron health --skip-tests`. |
| Dashboard (`app.py`) | Not packaged. |

## The bundled demo evidence fails the audit on purpose

```bash
shenron audit bundle --events /usr/share/shenron/artifacts/demo/shenron_demo_run.jsonl --out audit
```

This stops with `Safety: INCOMPLETE (10 of 50 records do not pass)` and a non-zero exit status. The
file is a preserved historical record: 40 of its 50 events carry the complete
safety metadata and 10 predate it. No event records an unsafe value. The file is
kept unchanged rather than rewritten to pass. See `safety_verification.md` beside
it for the field-by-field count.

Campaign evidence is INCOMPLETE too. SHENRON states only what it observed while
each layer ran, and four of the eight safety fields cannot be observed.
`--allow-incomplete` builds the bundle anyway and labels it INCOMPLETE. It never
accepts FAIL.

`shenron --verify-safety FILE` and `shenron artifact verify FILE` check only the
safety metadata. They exit 0 only if every line passes, so they also fail on this
file.

## Exit statuses

Scripts can rely on these:

| Status | Meaning |
|---|---|
| 0 | The command finished and its check passed. For Sigma commands, evaluation finished; it does not mean a rule triggered. |
| 1 | A check failed: a crashed layer, an unsupported assumption, gaps found by `doctor`, a safety verdict other than PASS, or `--validate` below PASS. |
| 2 | The command line is wrong. |
| 3 | Evidence, a rule or a named scenario is missing or unusable. |

SHENRON 0.4.4 and earlier returned 0 for several of these failures.

## Repeatable results

`--validate-all-assumptions` and `health` generate new evidence with a random
seed, so results vary and a category can legitimately be unsupported. Each run
prints its seed. To replay a result, pass that seed:

```bash
shenron --validate-all-assumptions --seed 2026110506 --scope-dir scoped
```

That example always reports `identity` as partly supported. Seed `2026110500`
always passes.

## Bundled pySigma

The RPM includes an unmodified copy of pySigma (LGPL-2.1-only) in
`/usr/share/shenron/vendor`, because Fedora and EPEL do not package it. Its
license is installed with SHENRON's own; `rpm -qL shenron` lists both. The source
RPM contains its source.
