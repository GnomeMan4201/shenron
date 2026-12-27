![SHENRON](assets/shenron_banner.png)

# SHENRON

[![CI](https://github.com/GnomeMan4201/shenron/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/GnomeMan4201/shenron/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/GnomeMan4201/shenron)](https://github.com/GnomeMan4201/shenron/releases/latest)
[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-3776AB.svg)](pyproject.toml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Status: Beta](https://img.shields.io/badge/Status-Beta-orange.svg)](pyproject.toml)

> [!WARNING]
> **Do not use tags v0.1.0 to v0.4.2.** Some of their layers performed real actions, including deleting folders, and their validation could pass without evidence. See the [safety advisory](docs/assurance/HISTORICAL_SAFETY_ADVISORY.md).

SHENRON is a synthetic telemetry and detection engineering research tool.

**What it measures.** SHENRON evaluates whether detection rules recognize specified observable patterns in synthetic evidence, how those detections change under controlled mutations, and which benign controls produce the same detections.

**What it does not establish.** It does not independently establish malicious intent, authorization status, or real-world detection effectiveness. A rule firing on SHENRON evidence means the rule matched that evidence, nothing more. See [Scope and limits](#scope-and-limits).

---

## Core principle

**Observable adversarial behavior, not portable adversarial procedure.**

SHENRON generates structured synthetic JSONL telemetry representing adversarial behavior across its [canonical simulation layers](core/layers). Its canonical simulation layers are intended to avoid payloads, exploit code, live network calls, subprocess execution, and operational malware logic. The CLI and tooling are separate: the CLI may invoke helper subprocesses, and the MITRE ATT&CK drift check makes an HTTPS request. Synthetic telemetry does not establish real-world detector effectiveness. Layers write safety flags (for example `simulation_only`) into each record; those flags describe the simulated event and are not an audit of what the tool did at runtime. Layers also run under a guard that blocks processes, network use and outside file changes; it is [not a sandbox](docs/SAFETY_MODEL.md). The [static safety gate](tests/test_all_layers_safety_static.py) checks the layer code itself.

---

## Safety boundary

The **canonical simulation layers** are designed to avoid:

- Executable payloads or shellcode
- Live network connections or socket bindings
- Subprocess spawning or shell command execution
- Real file writes outside controlled artifact paths
- Exploit code

The [canonical-layer static safety gate](tests/test_all_layers_safety_static.py) checks selected forbidden patterns. It is a partial safeguard, **not a proof of complete runtime safety**. CLI helper subprocesses and MITRE drift-check network requests are outside the synthetic-layer guarantee.

---

## Quickstart

~~~bash
git clone https://github.com/GnomeMan4201/shenron.git
cd shenron

python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install --upgrade pip
python3 -m pip install -r requirements.txt

# Run a campaign
python3 shenron.py campaign --scenario apt29-style --stress-test

# Compare scenarios
python3 shenron.py compare-scenarios

# Evaluate Sigma rules through pySigma
python3 shenron.py sigma \
  --validate-dir sigma/rules/ \
  --events artifacts/demo/shenron_demo_run.jsonl

# Run the MITRE ATT&CK drift CI gate
python3 -m core.ci.drift_gate
~~~

---

## Reproduce the committed demo and open the dashboard

The [hash-locked demo artifact](artifacts/demo/shenron_demo_run.jsonl) contains a
mixed set of 50 synthetic records. Its [current evidence recount](artifacts/demo/shenron_demo_report.md)
and [strict nested safety-contract report](artifacts/demo/safety_verification.md)
distinguish 40 complete metadata records from 10 with missing nested fields.
All 50 declare synthetic/non-executable status; the full nested contract does **not**
pass on this fixture. The separate CI safety run validates newly generated evidence.

Run `python scripts/verify_committed_demo.py` to verify that the Markdown reports
match the locked artifact. This is a consistency check, not a safety certification.

The optional [local dashboard setup](SETUP.md) builds the React interface and
serves it on loopback. The [static report](docs/report/index.html) is a
[historical snapshot](docs/report/VERIFICATION.md), not current-version results.

## What it does

SHENRON generates structured synthetic telemetry across its canonical layer corpus and measures how detections change under mutation, across three dimensions. A brittleness score describes one rule, one set of synthetic events and one set of mutations. It is only informative when the mutations change fields the rule actually compares, and it is never a durability rating on its own (see [Scope and limits](#scope-and-limits)).

**Artifact-level brittleness** -- does a mutation on a single event cause a Sigma rule to stop firing? Six mutation strategies targeting fields your rules actually reference: value_swap, field_omit, case_flip, unicode_substitute, whitespace_inject, combined_evasion. Strategies are weighted by adversary accessibility -- case_flip requires zero sophistication, value_swap requires knowledge of the detection stack.

**Campaign-level correlation brittleness** -- do mutations on the relationships between events break the ability to correlate them into a coherent intrusion narrative? Four campaign-graph mutations: SESSION_ID_ROTATION, TIMESTAMP_STRETCH, STAGE_DROPOUT, ACTOR_DRIFT.

**Gap metric** -- the difference between artifact brittleness and correlation brittleness.

---

## Sigma evaluation -- pySigma by default

evaluate_sigma_rule() routes through the pySigma bridge by default:

- All modifiers: contains, startswith, endswith, re, all, base64, cidr, exists
- All condition operators: 1 of, all of, N of, wildcards in names, not, and, or
- Windows Event Log fields: EventID, Channel, Provider_Name, Computer, SubjectUserName, ServiceName, TaskName, RegistryKey
- LLM attack fields: injection_technique, target_model

Falls back to the custom evaluator if pySigma is unavailable.

### Windows Event Log telemetry

core/layers/windows_event_log_sim.py emits real EventID, Channel, and Provider_Name fields.
EventID 4698 + TaskName *update* Sigma rules fire correctly through the default evaluator path.

### SHENRON to real log field mapping

| Sigma field | SHENRON field(s) | Real log source |
|---|---|---|
| EventID | event_id_sim, windows_event_id, EventID | Windows Security/System |
| Channel | channel_sim, windows_channel | Windows Event Log |
| Provider_Name | provider_sim, windows_provider | Windows Event Log |
| CommandLine | behavior_class, command_sim | Sysmon EID 1, Security EID 4688 |
| Image | layer, exe_sim | Sysmon EID 1 |
| TaskName | task_name_sim | Security EID 4698 |
| ServiceName | service_name_sim | Security EID 4697, System EID 7045 |
| SubjectUserName | user_sim, subject_user_sim | Security auth events |
| TargetFilename | target_path_sim, synthetic_path | Sysmon EID 11 |

---

## Feedback-driven adversary adaptation

The adaptation engine (`core/campaign/adaptation.py`) implements feedback-driven strategy selection:

1. Inspect which Sigma rules are still firing after each iteration.
2. Extract the SHENRON event fields referenced by those rules.
3. Score mutation strategies by field coverage against the still-firing rules.
4. Apply a diversity penalty to overused strategies.
5. Select the highest-scoring strategy that is not exhausted.

Example output:

~~~text
[ADAPT] Iter 01/8 -- strategy: sigma_aware_field_omit (feedback-selected)
[ADAPT] Top candidates: [(sigma_aware_field_omit, 2), (sigma_aware_value_swap, 2)]
[ADAPT] Firing: 1 | Evaded: 3 | Rate: 0.75
~~~

---

## LLM manipulation telemetry

SHENRON includes a structured, multi-layer LLM manipulation scenario for detection-engineering experiments:

- 7 injection techniques: role override, indirect RAG pipeline, jailbreak encoding, output poisoning, prompt fuzzing, context window overflow, multimodal injection
- 5-phase kill chain: RECONNAISSANCE -> INJECT -> MANIPULATE -> OBFUSCATE -> EXFILTRATE
- 9 MITRE techniques: T1059.007, T1190, T1027, T1565.001, T1036, T1048, T1590, T1565, T1027.002
- 25 detection opportunities per scenario run
- Detection coverage: [LLM manipulation Sigma rule](sigma/rules/llm/shenron_llm_manipulation.yml) with [scenario regression tests](tests/test_llm_manipulation.py)

[Platform log schema mappers](core/formats/llm_platform_logs.py):

| Platform | Schema | Key fields |
|---|---|---|
| Azure OpenAI | azureDiagnostics table | TimeGenerated, OperationName, ResultType, properties_totalTokens_d |
| AWS Bedrock | CloudTrail bedrock.amazonaws.com | eventSource, eventName, requestParameters.modelId, errorCode |
| Anthropic API | Messages API audit log | model, stop_reason, usage.input_tokens, request_latency_ms |

Role override injection: ResultType ContentFilter (Azure) / errorCode ValidationException (Bedrock) / stop_reason stop_sequence (Anthropic).

---

## Output format adapters

| Format | Module | Target |
|---|---|---|
| ECS Elastic Common Schema | core/formats/adapter.py | Elastic / OpenSearch |
| Splunk HEC | core/formats/adapter.py | Splunk HTTP Event Collector |
| CEF | core/formats/cef_adapter.py | ArcSight, IBM QRadar, HP Logger |
| Azure OpenAI logs | core/formats/llm_platform_logs.py | Azure Monitor / Log Analytics |
| AWS Bedrock CloudTrail | core/formats/llm_platform_logs.py | AWS Security Lake / Athena |
| Anthropic audit logs | core/formats/llm_platform_logs.py | Any SIEM with JSON ingest |

---

## Adversary archetypes

| Scenario | Stages | Shape |
|---|---|---|
| apt29-style | 7 | Full kill chain with recon |
| ransomware-precursor | 5 | Beacon to payload to persistence to lateral to exfil |
| insider-threat | 4 | No initial access, direct collection |
| fin7-style | 6 | Execution-first, credential harvest heavy |
| supply-chain | 4 | Dependency confusion as initial access vector |
| living-off-the-land | 4 | Pure LOtL, native tools throughout |

The named `*-style` scenarios are synthetic shorthand for experiment shapes. They do not claim behavioral fidelity to, emulation of, or attribution involving the named real-world actors.

---

## Scope and limits

What SHENRON's own experiments have established, so its results are read at the right strength:

- **Label dependence.** Rules that match simulator-assigned labels (`layer`, `mitre_technique`, `behavior_class`) measure whether the simulator labelled its own output. In converted rule folders, rules must match simulated observables, and tests strip every label to confirm the same events still match ([docs/OBSERVABLE_FIELDS.md](docs/OBSERVABLE_FIELDS.md)).
- **Behavior specificity.** Removing label dependence is not enough. Matched benign twins (same fields, ordinary values) still trigger 10 of 12 checks against the converted rules, because most of their selections only test that fields exist. Those rules are label-independent but not behavior-specific ([`tests/test_observable_specificity.py`](tests/test_observable_specificity.py)).
- **Malicious vs authorized.** Two event histories can be identical while one is an attack and the other authorized work. A detector that sees only the events gives both the same output, so when a binary malicious/benign verdict is required it can't classify both correctly. Flagging suspicious activity without asserting intent remains possible. SHENRON's generators don't model authorization context, so SHENRON can't test whether a rule separates them. The exfiltration experiments reach this through three rejected approaches: [single-event context](docs/EXFIL_CONTEXT_EXPERIMENT.md), [port-and-timing correlation](docs/EXFIL_SEQUENCE_EXPERIMENT.md), and [process lineage with data provenance](docs/EXFIL_PROVENANCE_EXPERIMENT.md).
- **Real-world effectiveness.** Everything here is synthetic.

**Publishing rule:** a score is only reported as an evaluation result if it can be traced to the exact synthetic evidence, rule, mutations and benign controls that produced it. The report's [verification document](docs/report/VERIFICATION.md) and `reproduce.py` are the model for this.

---

## Verification surfaces

| Surface | Repository evidence |
|---|---|
| CI | [Python 3.10–3.14 test matrix plus safety, package, ATT&CK drift, and assumption jobs](.github/workflows/ci.yml) |
| Release gates | [Required checks for each release](docs/assurance/release_gates.json), run by [this script](scripts/check_release_gates.py) |
| Layer guard | [Prohibited actions are blocked and reported](tests/test_preventive_enforcement.py). Not a sandbox |
| Static safety check | [Static forbidden-call and forbidden-import gate](tests/test_all_layers_safety_static.py) |
| Simulation corpus | [Canonical layer implementations](core/layers) and [committed demonstration telemetry](artifacts/demo/shenron_demo_run.jsonl) |
| Sigma evaluation | [Rule-count and verdict regression gate](tests/test_sigma_integration.py) |
| LLM scenario | [Scenario regression suite](tests/test_llm_manipulation.py) and [Sigma rule](sigma/rules/llm/shenron_llm_manipulation.yml) |
| Golden demo | [Pinned artifact regression checks](tests/test_golden_demo.py) |
| pySigma bridge | [Bridge implementation](core/sigma/pysigma_bridge.py) and [integration tests](tests/test_sigma_integration.py) |
| MITRE ATT&CK drift | [Drift implementation](core/ci/drift_gate.py) and [regression tests](tests/test_mitre_drift.py) |
| Output adapters | [ECS/Splunk implementation](core/formats/adapter.py), [CEF implementation](core/formats/cef_adapter.py), and [platform-log tests](tests/test_llm_platform_logs.py) |
| Feedback adaptation | [Strategy-selection implementation](core/campaign/adaptation.py) and [Sigma-aware regression tests](tests/test_sigma_aware.py) |

---

## Repository structure

~~~text
core/campaign        -- CampaignBuilder, AdaptationEngine, DiffTool
core/brittleness     -- BrittlenessScorer, ArtifactBrittleness, weighted scoring
core/mutation        -- SigmaAwareMutator, combined evasion, deterministic seeding
core/sigma           -- pySigma default evaluator, bridge, generator, loader
core/layers          -- canonical simulation layers, including Windows and LLM
core/noise           -- BenignEventGenerator with 6 categories and 28 templates
core/assumptions     -- validator, fuzzer, and evidence-discipline layer
core/formats         -- ECS, Splunk HEC, CEF, and LLM platform adapters
core/ingest          -- journald normalizer
core/ci              -- GitHub Actions-compatible MITRE ATT&CK drift gate
core/engine          -- layer loader and payload registry
sigma/rules          -- Sigma rules across simulation and live telemetry
artifacts            -- committed demonstration and validation artifacts
docs                 -- field mappings and layer rename documentation
tests                -- regression, safety, integration, and evidence-contract checks
~~~

---

## Live telemetry integration

SHENRON can evaluate compatible JSONL telemetry produced outside the synthetic layer corpus. The public repository includes five live-only Sigma rules and the schema/assumption material used to keep that live path distinct from simulated-artifact expectations.

The current live-rule examples were developed against `bpf-watch` telemetry. That collector is not part of this public repository, so public users should treat the documented JSONL fields and committed live-rule tests as the available interface rather than expecting an external collector link to be reproducible from this checkout.

The [five live-only Sigma rules](sigma/rules/live) are explicitly separated from simulated-artifact trigger expectations in the [Sigma integration gate](tests/test_sigma_integration.py). This keeps live-telemetry claims distinct from results produced by SHENRON's committed synthetic artifacts.

---

## Launch articles

- [Observable Adversarial Behavior, Not Portable Adversarial Procedure](https://dev.to/gnomeman4201/observable-adversarial-behavior-not-portable-adversarial-procedure-4mo6)
- [SHENRON v0.3.3: From Telemetry Generator to Blue-Team Reasoning Instrument](https://dev.to/gnomeman4201/shenron-v033-from-telemetry-generator-to-blue-team-reasoning-instrument-2k91)

---

gnomeman4201 / badBANANA Research Collective

*Observable adversarial behavior, not portable adversarial procedure.*