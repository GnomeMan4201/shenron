# Using SHENRON from the RPM

After installation this guide is at `/usr/share/doc/shenron/RPM.md`.

## Quick start

Work in a directory you can write to:

```bash
shenron quickstart
shenron campaign --scenario apt29-style --output campaign.jsonl
shenron audit bundle --events campaign.jsonl --out audit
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

`--report` does not work from the RPM or from a checkout in this version. Use
`shenron report html` or `--report-v2`.

## The bundled demo evidence fails the audit on purpose

```bash
shenron audit bundle --events /usr/share/shenron/artifacts/demo/shenron_demo_run.jsonl --out audit
```

This stops with `Safety: FAIL (10 violations)` and a non-zero exit status. The
file is a preserved historical record: 40 of its 50 events carry the complete
safety metadata and 10 predate it. No event records an unsafe value. The file is
kept unchanged rather than rewritten to pass. See `safety_verification.md` beside
it for the field-by-field count.

To see an audit pass, use the `campaign` output from the quick start.

`--verify-safety` reports the same failure but exits with status 0, so scripts
should use `audit bundle`.

## Repeatable results

`--validate-all-assumptions` is randomized and sometimes reports one category as
unsupported. Pass a seed for a stable result:

```bash
shenron --validate-all-assumptions --seed 2026110500 --scope-dir scoped
```

## Bundled pySigma

The RPM includes an unmodified copy of pySigma (LGPL-2.1-only) in
`/usr/share/shenron/vendor`, because Fedora and EPEL do not package it. Its
license is installed with SHENRON's own; `rpm -qL shenron` lists both. The source
RPM contains its source.
