#!/usr/bin/env python3
"""Freeze the Stability R1 candidate and its exact offline-run inputs."""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / ".agents/skills/autoclaim-auto-review-v023-stability-r1"
BENCHMARK = ROOT / "qa/real-market-benchmark-20261216"
OUT = BENCHMARK / "v023-stability-r1"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def main() -> int:
    files = []
    for path in sorted(SKILL.rglob("*")):
        if path.is_file() and "__pycache__" not in path.parts:
            files.append(path)
    for relative in (
        "qa/run_v023_calls.py", "qa/test_v023_stability.py",
        "qa/analyze_v023_stability.py", "qa/replay_v023_stability.py",
        "qa/record_v023_stability_offline.py", "qa/freeze_v023_stability.py",
        "qa/report-v023-stability-r1.raw.schema.json", "qa/report-v023-stability-r1.schema.json",
    ):
        files.append(ROOT / relative)
    file_hashes = {str(path.relative_to(ROOT)): sha256(path) for path in sorted(set(files)) if path.exists()}
    manifest_bytes = "".join(f"{path}\t{digest}\n" for path, digest in sorted(file_hashes.items())).encode("utf-8")
    candidate_hash = hashlib.sha256(manifest_bytes).hexdigest()

    inputs = {}
    for path in sorted((BENCHMARK / "inputs").glob("M*.txt")):
        inputs[path.stem] = sha256(path)
    old_lock = json.loads((BENCHMARK / "v023/test-lock.json").read_text(encoding="utf-8"))
    old_input_hashes = old_lock.get("frozen_input_sha256", {})
    input_hash_match = inputs == old_input_hashes
    payload = {
        "lock_schema": "autoclaim-v023-stability-r1-lock-1",
        "locked_at_utc": datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
        "status": "locked_before_account_recovery_model_calls",
        "candidate_version": "0.2.3-stability-r1",
        "candidate_hash": candidate_hash,
        "candidate_file_sha256": file_hashes,
        "source_commit": "f0ba3d2a15c6721ae355b3e574095b1e9b21a6aa",
        "historical_evaluation_commit": "7735773aec6a768da48f946c4b21a1a2516365c0",
        "historical_v023_lock": "qa/real-market-benchmark-20261216/v023/test-lock.json",
        "model": "qwen4-max",
        "model_config": {"temperature": 0.2, "top_p": 0.9, "max_tokens": 8000, "stream": False, "enable_thinking": False},
        "concurrency_max": 3,
        "stability_formal_sample_budget_before_report": 3,
        "stability_default_technical_retries": 0,
        "frozen_material_count": 30,
        "frozen_input_sha256": inputs,
        "input_hashes_match_historical_lock": input_hash_match,
        "excluded_brand_rule": "exclude all NIO Group brands; no new material is collected in Stability R1",
        "historical_evidence_preserved": {
            "v023_call_metadata_count": 41,
            "v023_complete_responses": ["M08", "M24", "M29"],
            "old_v022_v023_outputs_untouched": True,
            "historical_failures_untouched": True,
        },
        "candidate_output_contract": {
            "model_top_level_fields": ["version", "conclusion", "summary", "material_status", "dimensions", "substantive_risks", "verification_items", "compliant_items", "numeric_observations"],
            "program_owned_fields": ["id", "dimension_review.item_ids", "numeric_checks", "issues"],
        },
        "model_calls_in_this_round": 0,
    }
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "candidate-hashes.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return 0 if input_hash_match and len(inputs) == 30 else 1


if __name__ == "__main__":
    raise SystemExit(main())
