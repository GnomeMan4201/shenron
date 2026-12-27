#!/usr/bin/env python3
"""Run the coverage report from a checkout: python scripts/generate_report.py [SCENARIO_ID]"""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.reports.coverage_report import generate_report

if __name__ == "__main__":
    raise SystemExit(0 if generate_report(*sys.argv[1:2]) else 1)
