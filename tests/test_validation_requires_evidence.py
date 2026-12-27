"""Detection coverage must come from evidence, never from the manifest itself."""
import pytest

from core.reports.evidence import _load_manifest_index
from core.validation.scorer import score_run

MANIFEST = _load_manifest_index()
EXPECTING = sorted(name for name, layer in MANIFEST.items()
                   if (layer.get("detection") or {}).get("expected_events"))


def run(layer):
    return {"run_id": "r", "campaign_name": "c", "scenario": "s", "phases": [{"layers_run": [layer]}]}


@pytest.mark.parametrize("layer", EXPECTING)
def test_no_evidence_means_no_coverage(layer):
    report = score_run(run(layer), [])
    assert report.expected_count and report.missing_count == report.expected_count
    assert report.coverage_percent == 0 and report.verdict == "FAIL"


def test_matching_evidence_still_counts():
    layer = EXPECTING[0]
    expected = MANIFEST[layer]["detection"]["expected_events"]
    artifact = {"artifact_id": "a", "layer": layer, "simulation_only": True, "executable": False,
                "detection_opportunities": list(expected)}
    assert score_run(run(layer), [artifact]).coverage_percent == 100
