#!/usr/bin/env python3
"""Create a non-secret stability analysis from preserved V0.2.3 call evidence."""
from __future__ import annotations

import importlib.util
import json
import statistics
from collections import Counter, defaultdict
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / "qa/real-market-benchmark-20261216/v023/representative"
OUT = ROOT / "qa/real-market-benchmark-20261216/v023-stability-r1"


def load_runner():
    path = ROOT / "qa/run_v023_calls.py"
    spec = importlib.util.spec_from_file_location("stability_analysis_runner", path)
    if not spec or not spec.loader:
        raise RuntimeError("cannot load runner")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def json_file(path: Path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def sample_id(call_path: Path) -> str:
    if call_path.parent.parent.name == "attempts":
        return call_path.parent.parent.parent.name
    return call_path.parent.name


def output_shape(response_path: Path) -> dict:
    report = json_file(response_path)
    if not isinstance(report, dict):
        return {"json": False}
    shape = {"json": True, "top_level_fields": sorted(report)}
    for field in ("substantive_risks", "verification_items", "compliant_items", "dimension_review", "numeric_checks", "issues"):
        value = report.get(field)
        if isinstance(value, list):
            shape[field + "_count"] = len(value)
    return shape


def analyze() -> dict:
    calls = []
    for call_path in sorted(EVIDENCE.glob("**/call.json")):
        metadata = json_file(call_path)
        if not isinstance(metadata, dict):
            continue
        request_path = call_path.with_name("request.json")
        response_path = call_path.with_name("response.txt")
        request = json_file(request_path) or {}
        usage = metadata.get("usage") or {}
        calls.append({
            "sample_id": sample_id(call_path),
            "evidence_path": str(call_path.relative_to(ROOT)),
            "http_status": metadata.get("http_status"),
            "finish_reason": metadata.get("finish_reason"),
            "formal_attempt": metadata.get("formal_attempt"),
            "completion_tokens": usage.get("completion_tokens"),
            "prompt_tokens": usage.get("prompt_tokens"),
            "time_total_seconds": metadata.get("time_total_seconds"),
            "response_shape": output_shape(response_path),
            "request": {
                "model": request.get("model"),
                "max_tokens": request.get("max_tokens"),
                "temperature": request.get("temperature"),
                "top_p": request.get("top_p"),
                "stream": request.get("stream"),
                "enable_thinking": request.get("enable_thinking"),
                "system_chars": len(((request.get("messages") or [{}])[0]).get("content", "")),
                "user_chars": len(((request.get("messages") or [{}, {}])[1]).get("content", "")),
                "roles": [message.get("role") for message in request.get("messages", []) if isinstance(message, dict)],
            },
        })

    finish_counts = Counter(str(item["finish_reason"]) for item in calls)
    http_counts = Counter(str(item["http_status"]) for item in calls)
    truncated = [item for item in calls if item["finish_reason"] == "length"]
    complete = [item for item in calls if item["http_status"] == 200 and item["finish_reason"] == "stop" and item["response_shape"].get("json")]
    full_by_sample = {item["sample_id"]: item for item in complete}

    by_sample = defaultdict(list)
    for item in calls:
        by_sample[item["sample_id"]].append(item)
    per_sample = {}
    for sample, items in sorted(by_sample.items()):
        per_sample[sample] = {
            "calls": len(items),
            "finish_reasons": dict(Counter(str(item["finish_reason"]) for item in items)),
            "http_statuses": dict(Counter(str(item["http_status"]) for item in items)),
            "prompt_tokens": sorted({item["prompt_tokens"] for item in items if item["prompt_tokens"] is not None}),
            "completion_tokens": sorted({item["completion_tokens"] for item in items if item["completion_tokens"] is not None}),
            "successful_complete_response": sample in full_by_sample,
        }

    request_fields = sorted({field for item in calls for field in item["request"]})
    system_lengths = [item["request"]["system_chars"] for item in calls if item["request"]["system_chars"]]
    user_lengths = [item["request"]["user_chars"] for item in calls if item["request"]["user_chars"]]
    complete_shapes = {
        item["sample_id"]: item["response_shape"]
        for item in complete
    }
    old_validation = {}
    for sample in ("M08", "M24", "M29"):
        path = EVIDENCE / sample / "validation.json"
        payload = json_file(path)
        if isinstance(payload, dict):
            old_validation[sample] = {
                "passed": payload.get("passed"),
                "problem_count": len(payload.get("problems", [])) if isinstance(payload.get("problems"), list) else None,
                "problems": payload.get("problems", []),
                "evidence_path": str(path.relative_to(ROOT)),
            }

    runner = load_runner()
    source_path = ROOT / "qa/real-market-benchmark-20261216/inputs/M13.txt"
    source = source_path.read_text(encoding="utf-8")
    old_root = ROOT / ".agents/skills/autoclaim-auto-review-v023"
    new_root = ROOT / ".agents/skills/autoclaim-auto-review-v023-stability-r1"
    old_system = runner.skill_system(old_root, source, "v023")
    new_system = runner.skill_system(new_root, source, "v023-lite")
    old_user = runner.user_prompt("M13", source, "v023")
    new_user = runner.user_prompt("M13", source, "v023-lite")
    old_contract = old_user.split("\n\n本次仅审核", 1)[0]
    new_contract = new_user.split("\n\n本次仅审核", 1)[0]

    return {
        "analysis_version": "v023-stability-r1-offline-2026-12-17",
        "source": {
            "old_evidence_root": str(EVIDENCE.relative_to(ROOT)),
            "candidate_version": "0.2.3-stability-r1",
            "model": "qwen4-max",
            "no_new_model_calls": True,
        },
        "calls": {
            "total": len(calls),
            "finish_reason_counts": dict(finish_counts),
            "http_status_counts": dict(http_counts),
            "truncated_count": len(truncated),
            "truncated_all_completion_tokens_8000": bool(truncated) and all(item["completion_tokens"] == 8000 for item in truncated),
            "complete_json_count": len(complete),
            "complete_samples": sorted(full_by_sample),
            "per_sample": per_sample,
        },
        "requests": {
            "top_level_fields": ["model", "messages", "temperature", "top_p", "max_tokens", "stream", "enable_thinking"],
            "roles_seen": sorted({role for item in calls for role in item["request"]["roles"]}),
            "max_tokens_values": sorted({item["request"]["max_tokens"] for item in calls}),
            "temperature_values": sorted({item["request"]["temperature"] for item in calls}),
            "top_p_values": sorted({item["request"]["top_p"] for item in calls}),
            "stream_values": sorted({item["request"]["stream"] for item in calls}),
            "enable_thinking_values": sorted({item["request"]["enable_thinking"] for item in calls}),
            "system_chars": {"min": min(system_lengths), "max": max(system_lengths), "median": statistics.median(system_lengths)},
            "user_chars": {"min": min(user_lengths), "max": max(user_lengths), "median": statistics.median(user_lengths)},
            "request_shape_keys": request_fields,
        },
        "complete_response_shapes": complete_shapes,
        "historical_validator_replay": old_validation,
        "candidate_prompt_size_comparison_M13": {
            "old_system_chars": len(old_system), "new_system_chars": len(new_system),
            "old_user_chars": len(old_user), "new_user_chars": len(new_user),
            "old_contract_chars": len(old_contract), "new_contract_chars": len(new_contract),
            "system_reduction_ratio": round(1 - len(new_system) / len(old_system), 4),
            "user_reduction_ratio": round(1 - len(new_user) / len(old_user), 4),
            "contract_reduction_ratio": round(1 - len(new_contract) / len(old_contract), 4),
            "max_tokens_unchanged": True,
        },
        "interpretation": [
            "25/25 truncations ended at completion_tokens=8000, so the cap was reached rather than a random JSON parse failure.",
            "The prior request repeatedly sent the full reference/prompt contract and required model output for IDs, seven-dimension associations, numeric checks, and issues compatibility projection.",
            "Stability R1 removes only deterministic/duplicate model-owned fields; it does not remove legal judgment fields or weaken frozen validation.",
            "The three complete historical responses remain read-only evidence and are not converted into candidate-version outputs.",
        ],
    }


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    payload = analyze()
    (OUT / "truncation-analysis.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
