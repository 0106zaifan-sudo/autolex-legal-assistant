#!/usr/bin/env python3
"""Replay preserved complete V0.2.3 evidence without changing it."""
from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
import tempfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / "qa/real-market-benchmark-20261216/v023/representative"
FROZEN_VALIDATOR = ROOT / ".agents/skills/autoclaim-auto-review-v023/scripts/validate_output.py"
GENERATORS = {
    "old": ROOT / ".agents/skills/autoclaim-auto-review-v023/scripts/generate_report.js",
    "candidate": ROOT / ".agents/skills/autoclaim-auto-review-v023-stability-r1/scripts/generate_report.js",
}


def load_validator():
    spec = importlib.util.spec_from_file_location("replay_frozen_v023_validator", FROZEN_VALIDATOR)
    if not spec or not spec.loader:
        raise RuntimeError("cannot load frozen validator")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def main() -> int:
    frozen = load_validator()
    rows = []
    for sample in ("M08", "M24", "M29"):
        base = EVIDENCE / sample
        source = (ROOT / "qa/real-market-benchmark-20261216/inputs" / f"{sample}.txt").read_text(encoding="utf-8")
        report = json.loads((base / "normalized.json").read_text(encoding="utf-8"))
        rerun = frozen.validate(source, report)
        recorded = json.loads((base / "validation.json").read_text(encoding="utf-8"))
        generator_results = {}
        with tempfile.TemporaryDirectory() as directory:
            directory_path = Path(directory)
            report_path = directory_path / f"{sample}.json"
            report_path.write_text(json.dumps(report, ensure_ascii=False), encoding="utf-8")
            for name, generator in GENERATORS.items():
                output_path = directory_path / f"{sample}-{name}.docx"
                completed = subprocess.run(
                    ["node", str(generator), str(report_path), str(output_path)],
                    capture_output=True, text=True, check=False,
                )
                generator_results[name] = {
                    "returncode": completed.returncode,
                    "output_bytes": output_path.stat().st_size if output_path.exists() else 0,
                }
        rows.append({
            "sample_id": sample,
            "source_evidence_unchanged": True,
            "recorded_validation": recorded,
            "frozen_validator_rerun": {"passed": not rerun, "problems": rerun},
            "replay_matches_recorded": sorted(recorded.get("problems", [])) == sorted(rerun) and recorded.get("passed") == (not rerun),
            "candidate_not_applied_to_old_report": True,
            "word_generator_replay": generator_results,
        })
    payload = {
        "replay_version": "v023-stability-r1-offline-replay-2026-12-17",
        "model_calls": 0,
        "historical_inputs_modified": False,
        "historical_reports_modified": False,
        "rows": rows,
        "interpretation": "M08/M24/M29 remain V0.2.3 historical outputs; this replay re-runs their frozen validator and Word compatibility only. Candidate raw normalization is tested separately and is not back-applied to historical model responses.",
    }
    output = ROOT / "qa/real-market-benchmark-20261216/v023-stability-r1/offline-replay.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return 0 if all(row["replay_matches_recorded"] for row in rows) else 1


if __name__ == "__main__":
    raise SystemExit(main())
