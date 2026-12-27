# Safety advisory: SHENRON v0.1.0 to v0.4.2

**Do not use any tag from v0.1.0 to v0.4.2.** Published December 2026.

SHENRON said that its simulation layers make no real network connections, start no processes and write no files outside its log folder. In these versions that was not true. Their validator could also report 100% coverage with no evidence.

The tags remain available so that these findings can be reproduced. v0.1.1 and v0.1.2 are earlier scaffolding from 2025 with no layers, and are not affected.

## Am I affected?

| You ran | Affected |
|---|---|
| v0.4.0 to v0.4.2, any `--run`, `--categories` or `--layer` command that includes a layer below | **Yes**, from any folder |
| v0.1.0 to v0.3.3, the same commands | **Only if the clone was at `~/research_hub/repos/shenron`.** These versions look for layers at that fixed path. From anywhere else, `--run all` finds no layers and does nothing |
| Any of these versions, running a file in `core/layers` directly | **Yes** |
| Only `--dry-run` | No. No regular layer acted during a dry run |

## What the layers did

Every regular layer from every affected tag was run in a throwaway container without a network. Exactly four performed real actions, the same way each time.

| Layer | Real action | Needed for it to happen | Tags | First tag verified clean | Fixed by |
|---|---|---|---|---|---|
| `dragons_breath_destructor` | **Deleted** the folders `logs`, `sandbox` and `core/execution_masks` | The folders exist | v0.1.0 to v0.4.0 | v0.4.1 | `7efa747` |
| `obfuscated_skinwalker_dropper` | Copied `ls`, `cat` and `df` under random names, made them executable, and wrote a shell wrapper for each. The wrappers were not run | `/system/bin` exists, as on Android | v0.1.0 to v0.3.3 | v0.4.0 | `f3f94cd` |
| `phantom_thread_fabricator` | Ran `ping -c 1 127.0.0.1` through a shell several times. Wrote and deleted its own temporary files | None | v0.1.0 to v0.4.1 | v0.4.2 | removed by `9ca57e5`, rewritten in `447f986` |
| `encrypted_echo_chamber` | Wrote an encryption key and a message file | Folders `configs` and `data` exist, and the `cryptography` package is installed | v0.1.0 to v0.4.2 | v0.4.4 | `fb5d3f6` |

**Where:** in `~/.shenron` when run through SHENRON, and in `~/SHENRON` when a layer file is run directly. The temporary files are in the system's temporary folder.

**Network:** no layer contacted another computer. The `ping` goes to the local machine.

v0.4.4 is the first tag in which every layer was verified clean. Loading it still creates empty folders in `~/.shenron`, and it has other evidence defects, so use v0.4.5 once it is published.

## Impact and recovery

| Effect | Impact | What to do |
|---|---|---|
| Deleted folders | Permanent. Files do not go to a trash folder. Through SHENRON, this is `~/.shenron/logs`. SHENRON's own evidence is normally in `~/SHENRON/logs`, so it was at risk only if a layer file was run directly or `SHENRON_HOME` was set to `~/.shenron` | Restore from a backup. Treat missing logs as lost evidence, not as proof that nothing ran |
| Copied programs | Eight-letter random names and `*_wrapper.sh` files in `~/.shenron/bin` or `~/SHENRON/bin` | Check that you did not put anything there yourself, then delete them |
| Key and message | `configs/echo_chamber.key` and `data/echo_message.enc`. They protect nothing real | Delete them |
| Temporary file | `shenron_phantom_syslog.log` in the temporary folder | Delete it |
| Validation results | 100% and PASS did not depend on evidence | Discard them. See [the impact assessment](HISTORICAL_IMPACT.md) |

Nothing outside these locations was changed in any test.

## Other files in these tags

v0.1.0 to v0.4.1 also contain thousands of generated layer variants. **These were checked only by reading the code, not by running them.**

| Tags | Python files in `core/layers` | With real process, shell or network calls | Could not be parsed |
|---|---|---|---|
| v0.1.0 to v0.3.3 | 4,418 | 1,670 | 533 |
| v0.4.0, v0.4.1 | 4,405 | 1,663 | 533 |

SHENRON's normal commands choose one regular file per layer, and none of the variants was seen running. What each would do if run directly has not been established. Do not run them. `9ca57e5` removed them on 2026-05-18.

## Validation without evidence

| Tags | Layers that score PASS with no evidence |
|---|---|
| Each tag from v0.1.0 to v0.4.2 | 44 of 44 |
| v0.4.4, the first tag verified clean | 0 of 49 |

Each tag's own scoring function was run with no records. `c3c1124` fixed it.

## How sure is this?

| Finding | Basis |
|---|---|
| The four layers, their effects, and that no other regular layer acted | Reproduced for all ten tags, three ways each: `--run`, `--run --dry-run`, and directly |
| v0.1.0 and v0.3.3 find no layers outside the fixed path | Reproduced |
| Log deletion from an ordinary clone of v0.4.0 | Reproduced |
| Variants | Code reading only |
| Recovery advice | Based on the paths seen in the tests |

The tests planted the folders and Android-style programs that some layers look for, and shortened the layers' own waiting time. Actions were recorded through Python's audit events and by comparing files before and after. Native code could escape the first check but not the second, within the folders compared.

## Evidence

- [`historical_probe/results.json`](historical_probe/results.json): which layers acted, per tag and method
- [`historical_probe/run.sh`](historical_probe/run.sh) and [`probe.py`](historical_probe/probe.py): repeat the tests. **These run the unsafe layers**, only inside throwaway containers without a network. `probe.py` refuses to run anywhere else
- [`reproduce_zero_evidence.sh`](reproduce_zero_evidence.sh): the validator result. This runs no simulation layer
- [`HISTORICAL_IMPACT.md`](HISTORICAL_IMPACT.md): effect on published results

## What changed

Layers now run under a guard that blocks these actions before they happen, and a release gate checks each of the four behaviors. The guard is not a sandbox. See [`SAFETY_MODEL.md`](../SAFETY_MODEL.md).
