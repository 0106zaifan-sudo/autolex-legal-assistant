#!/usr/bin/env python3
"""Freeze the V0.2.3 inputs, rule files and evaluation configuration."""
from __future__ import annotations

import hashlib
import json
import datetime as dt
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BENCHMARK = ROOT / "qa/real-market-benchmark-20261216"


def digest(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def file_map(root: Path, pattern: str = "*") -> dict[str, str]:
    result = {}
    if root.is_file():
        return {str(root.relative_to(ROOT)): digest(root)}
    for path in sorted(root.rglob(pattern)):
        if not path.is_file() or "__pycache__" in path.parts:
            continue
        result[str(path.relative_to(ROOT))] = digest(path)
    return result


def main() -> int:
    skill = ROOT / ".agents/skills/autoclaim-auto-review-v023"
    frozen = {
        "lock_schema": "autoclaim-v023-test-lock-1",
        "locked_at_utc": dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
        "model": "qwen4-max",
        "model_config": {"temperature": 0.2, "top_p": 0.9, "max_tokens": 8000, "stream": False, "enable_thinking": False},
        "concurrency_max": 3,
        "technical_retry_max": 1,
        "baseline_skill_commit": "e6046fc7f7d1a78ad2979faff3c6c034ad79a68b",
        "evaluation_branch": "feature/autoclaim-v023-quality-optimization",
        "frozen_material_count": 30,
        "excluded_brand_rule": "exclude all NIO Group brands; no sample may be added if the frozen source identifies NIO/ONVO/firefly or another NIO Group brand",
        "rule_files": file_map(skill),
        "evaluation_files": file_map(ROOT / "qa/report-v023.schema.json") | file_map(ROOT / "qa/test_v023_quality.py") | file_map(ROOT / "qa/test_v023_evaluation.py") | file_map(ROOT / "qa/build_v023_catalog.py") | file_map(ROOT / "qa/evaluate_v023.py") | file_map(ROOT / "qa/run_v023_calls.py") | file_map(ROOT / "qa/freeze_v023.py") | file_map(BENCHMARK / "v023/claim-catalog.json") | file_map(BENCHMARK / "v023/evaluation-protocol.md") | file_map(BENCHMARK / "v023/source-verification.json"),
        "frozen_input_sha256": {f"M{index:02d}": digest(BENCHMARK / "inputs" / f"M{index:02d}.txt") for index in range(1, 31)},
        "status": "locked_before_stage_b_model_calls",
    }
    output = BENCHMARK / "v023/test-lock.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(frozen, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {output}")
    print(f"skill files: {len(frozen['rule_files'])}; evaluation files: {len(frozen['evaluation_files'])}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
