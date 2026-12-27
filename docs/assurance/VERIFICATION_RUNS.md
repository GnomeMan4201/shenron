# Verification runs

Runs from the December 2026 audit, including the failed ones. GitHub keeps logs for a limited time, so the cause of each failure is recorded here.

## Merges

CI tests a pull request's own commit, not the merge. For #102 to #111, the merged tree was also compared with the tested commit and was identical each time.

| PR | Tested commit | Merge commit |
|---|---|---|
| #102 | `ac5e757` | `d8347bc` |
| #103 | `14f3bcf` | `5993372` |
| #104 | `93af98c` | `1745a40` |
| #105 | `b6ff0ee` | `5b484e8` |
| #106 | `736f94a` | `3564383` |
| #107 | `3d372b9` | `5a9e54e` |
| #108 | `bc356f5` | `7ea0d0c` |
| #109 | `011fc2f` | `070a3ba` |
| #110 | `7158c78` | `956a2f2` |
| #111 | `9ed395f` | `36a2dce` |

## Failed CI runs

| Run | Commit | PR | Cause | Fixed in |
|---|---|---|---|---|
| [52061220306](https://github.com/GnomeMan4201/shenron/actions/runs/52061220306) | `0c979eb` | #102 | A policy test did not list the restored packet layer as a target of the covert channel rule. The layer picks its carrier at random, so it failed only on some runs. | `ac5e757` |
| [52061662014](https://github.com/GnomeMan4201/shenron/actions/runs/52061662014) | `5808aec` | #103 | The same, and syntax that needs Python 3.12. It passed locally on 3.13. | `14f3bcf` |
| [52061663532](https://github.com/GnomeMan4201/shenron/actions/runs/52061663532) | `c6f4328` | #104 | Inherited from #102 and #103 | `93af98c` |
| [52061665383](https://github.com/GnomeMan4201/shenron/actions/runs/52061665383), [52062254113](https://github.com/GnomeMan4201/shenron/actions/runs/52062254113) | `fd7479a`, `ed7287c` | #105 | Inherited | `b6ff0ee` |

The ATT&CK drift job for `ac5e757` also failed once, because the ATT&CK data could not be downloaded. The rerun passed on the same commit.

## Failed or invalid local runs

| Commit | What happened |
|---|---|
| `0c979eb` | Full suite discarded: the working copy changed branch during the run |
| `58c5802` | One failing test, `test_every_record_can_be_identified`, pushed by mistake. The test asked for more than SHENRON promises; `3d372b9` narrowed it |
| `736f94a`, before commit | The new observer flagged SHENRON for creating its own relocated log folder, so 55 of 61 layers failed. Fixed before the commit |
| `bd10a81` | One failing test on Python 3.10: a layer could start a thread that the guard did not see. This was a real gap, fixed in `7158c78` |

## RPM builds

Built with networking off, then installed in a clean container and checked as a normal user with `packaging/check-installed.sh`. These are local builds, run with AI assistance for the maintainer. They are not independent, not Packit results, and not Fedora acceptance.

| Commit | Fedora 45 | CentOS Stream 10 | Installed checks |
|---|---|---|---|
| `930d7e9` | pass, 1,566 tests | pass, 1,566 tests | 24 of 24 |
| `29735ab` | **failed**, 4 tests | **failed**, 4 tests | not installed |
| `ea0889b` | pass, 1,859 tests | pass, 1,859 tests | 34 of 34 |
| `44f8402` | pass, 1,897 tests | pass, 1,897 tests | 38 of 38 |

`29735ab` failed because two test helpers replaced `PYTHONPATH`, which is how the build supplies pySigma. SHENRON itself was not at fault. `ea0889b` fixed the helpers.

Packages built from `44f8402`:

| Package | SHA-256 |
|---|---|
| `shenron-0.4.4-1.fc45.noarch.rpm` | `33d8a7104c97889fa55081ed6fc668872e72ab930179d82378ab02ebc89ba97f` |
| `shenron-0.4.4-1.fc45.src.rpm` | `b04b7820b2413bb4f7be1ed07247a91ebd77bc9e59642ab1e54ad4277a1ad6d1` |
| `shenron-0.4.4-1.el10.noarch.rpm` | `e27ca31a225aceddc01f500376403825f96a9ad106f5a9cac7a9b384110075b6` |
| `shenron-0.4.4-1.el10.src.rpm` | `fcaf0791de868cc9e77abbce8f6ee45a71a3269d9eaacd4661936e51b12684b7` |

They carry version 0.4.4 because they were built before the v0.4.5 version change.
