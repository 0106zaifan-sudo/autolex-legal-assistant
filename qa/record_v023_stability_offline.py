#!/usr/bin/env python3
"""Run and save the stability-round offline evidence without making API calls."""
from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "qa/real-market-benchmark-20261216/v023-stability-r1"

OLD_TESTS = [
    "qa.test_legal_quality_fix", "qa.test_quality_adapter",
    "qa.test_runner_validation_propagation", "qa.test_v0222_regressions",
    "qa.test_v023_evaluation", "qa.test_v023_quality",
]


def run(command: list[str], log_name: str) -> dict:
    completed = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, check=False)
    log = (completed.stdout or "") + (completed.stderr or "")
    (OUT / log_name).write_text(log, encoding="utf-8")
    match = re.search(r"Ran (\d+) tests? in", log)
    return {"command": command, "returncode": completed.returncode, "tests": int(match.group(1)) if match else None, "log": log_name}


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    old = run([sys.executable, "-m", "unittest", *OLD_TESTS, "-v"], "offline-tests-v023-existing.log")
    candidate = run([sys.executable, "-m", "unittest", "qa.test_v023_stability", "-v"], "offline-tests-stability-r1.log")
    all_tests = run([sys.executable, "-m", "unittest", "discover", "-s", "qa", "-p", "test*.py", "-v"], "offline-tests-all.log")
    py_compile = subprocess.run([
        sys.executable, "-m", "py_compile",
        ".agents/skills/autoclaim-auto-review-v023-stability-r1/scripts/normalize_output.py",
        ".agents/skills/autoclaim-auto-review-v023-stability-r1/scripts/numeric_audit.py",
        ".agents/skills/autoclaim-auto-review-v023-stability-r1/scripts/validate_output.py",
        "qa/analyze_v023_stability.py", "qa/replay_v023_stability.py",
    ], cwd=ROOT, capture_output=True, text=True, check=False)
    node_check = subprocess.run([
        "node", "--check", ".agents/skills/autoclaim-auto-review-v023-stability-r1/scripts/generate_report.js",
    ], cwd=ROOT, capture_output=True, text=True, check=False)
    payload = {
        "evidence_version": "v023-stability-r1-offline-tests-2026-12-17",
        "model_calls": 0,
        "historical_recorded_suite": {"v023_reported": "39/39", "note": "historical report retained; not overwritten"},
        "rerun": {"existing_v023_tests": old, "stability_r1_tests": candidate, "all_qa_tests": all_tests},
        "syntax": {"python_compile_returncode": py_compile.returncode, "node_check_returncode": node_check.returncode},
        "pass_condition": "existing_v023_tests and stability_r1_tests and all_qa_tests return zero; syntax checks return zero",
    }
    (OUT / "offline-test-results.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return 0 if all(item["returncode"] == 0 for item in (old, candidate, all_tests)) and py_compile.returncode == 0 and node_check.returncode == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
