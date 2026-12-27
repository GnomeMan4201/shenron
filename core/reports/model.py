#!/usr/bin/env python3
# SHENRON: Report model dataclasses
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import List, Optional
import uuid


@dataclass
class SafetyVerification:
    simulation_only:        bool = False
    executable_false:       bool = False
    no_payload_present:     bool = False
    network_calls_false:    bool = False
    processes_spawned_false:bool = False
    all_passed:             bool = False
    violations:             List[str] = field(default_factory=list)
    artifacts_checked:      int = 0
    contract_complete:      bool = False

    contract_verdict:       str = "NO_RECORDS"
    undeclared:             set = field(default_factory=set)

    @property
    def verdict(self) -> str:
        """The verdict from core.safety.contract, the only place that decides it."""
        if self.violations:
            return "FAIL"
        return "NOT VERIFIED" if self.contract_verdict == "NO_RECORDS" else self.contract_verdict

    def evaluate(self, artifacts: list) -> "SafetyVerification":
        from core.safety.contract import verify_records
        result = verify_records(artifacts)
        self.artifacts_checked = len(artifacts)
        self.contract_verdict = result["verdict"]
        self.contract_complete = result["verdict"] == "PASS"
        self.violations = [
            f"{name} contradicts the contract in {artifacts[v['index']].get('artifact_id', '?')}"
            for v in result["violations"] for name, status in v["fields"].items() if status == "FAIL"]

        def holds(name):
            return result["per_field"][name]["fail"] == 0
        self.simulation_only         = all(a.get("simulation_only") is True for a in artifacts)
        self.executable_false        = holds("executable")
        self.no_payload_present      = holds("payload_present")
        self.network_calls_false     = holds("network_connection")
        self.processes_spawned_false = holds("subprocess_spawned")
        self.all_passed              = self.contract_verdict in ("PASS", "NO_RECORDS")
        self.undeclared              = {name for name, n in result["per_field"].items() if n["missing"]}
        return self

    def to_dict(self) -> dict:
        return {
            "simulation_only":         self.simulation_only,
            "executable_false":        self.executable_false,
            "no_payload_present":      self.no_payload_present,
            "network_calls_false":     self.network_calls_false,
            "processes_spawned_false": self.processes_spawned_false,
            "all_passed":              self.all_passed,
            "violations":              self.violations,
        }


@dataclass
class MITRECoverage:
    techniques:  List[str] = field(default_factory=list)
    tactics:     List[str] = field(default_factory=list)
    by_layer:    dict      = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "techniques": sorted(set(self.techniques)),
            "technique_count": len(set(self.techniques)),
            "tactics":   sorted(set(self.tactics)),
            "by_layer":  self.by_layer,
        }


@dataclass
class DetectionOpportunity:
    layer:       str
    phase:       str
    opportunity: str
    mitre:       List[str] = field(default_factory=list)


@dataclass
class EvidenceRef:
    artifact_id: str
    layer:       str
    phase:       str
    timestamp:   str
    behavior:    str
    safe:        bool = True


@dataclass
class Finding:
    phase:       str
    layer:       str
    description: str
    mitre:       List[str]          = field(default_factory=list)
    evidence:    List[EvidenceRef]  = field(default_factory=list)
    detections:  List[str]          = field(default_factory=list)


@dataclass
class ShenronReport:
    report_id:      str  = field(default_factory=lambda: str(uuid.uuid4()))
    run_id:         str  = ""
    campaign_name:  str  = ""
    generated_at:   str  = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    scenario_path:  str  = ""
    dry_run:        bool = True

    phases_run:     List[str]               = field(default_factory=list)
    layers_run:     List[str]               = field(default_factory=list)
    findings:       List[Finding]           = field(default_factory=list)
    detections:     List[DetectionOpportunity] = field(default_factory=list)
    mitre:          MITRECoverage           = field(default_factory=MITRECoverage)
    safety:         SafetyVerification      = field(default_factory=SafetyVerification)
    artifacts:      List[EvidenceRef]       = field(default_factory=list)
    total_events:   int  = 0
    evidence_basis: str  = ""
    alert_signatures: List[dict] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "report_id":       self.report_id,
            "run_id":          self.run_id,
            "campaign_name":   self.campaign_name,
            "generated_at":    self.generated_at,
            "scenario_path":   self.scenario_path,
            "dry_run":         self.dry_run,
            "phases_run":      self.phases_run,
            "layers_run":      self.layers_run,
            "total_events":    self.total_events,
            "evidence_basis":  self.evidence_basis,
            "mitre":           self.mitre.to_dict(),
            "safety":          self.safety.to_dict(),
            "findings_count":  len(self.findings),
            "detections_count":len(self.detections),
        }
