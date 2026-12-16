#!/usr/bin/env python3
"""Raw and final validators for AutoClaim Stability R1.

The final report reuses the frozen V0.2.3 legal/evidence checks after an
in-memory version mapping. The candidate-specific raw validator enforces that
the model did not emit program-owned fields.
"""
from __future__ import annotations

import copy
import importlib.util
import json
import re
from pathlib import Path

VERSION = "0.2.3-stability-r1"
DIMENSIONS = {
    "driving_assistance", "safety_performance", "technical_parameters",
    "pricing_finance", "promotion_benefits", "privacy_data",
    "third_party_authorization",
}
STATUSES = {"checked", "not_applicable", "verification_needed"}
MATERIAL_STATUS = {"材料完整", "材料部分缺失", "关键图片或正文未识别", "不具备充分审核条件"}
CATEGORIES = {
    "ability_overclaim", "superlative", "safety_comparison",
    "promotion_eligibility_conflict", "benefit_terms_conflict",
    "unconditional_safety_guarantee", "verified_parameter_conflict",
    "financial_disclosure", "privacy_data", "third_party_authorization",
    "material_scope", "format_terms", "measurement_consistency",
}
SEVERITIES = {"高", "中", "低"}
RAW_FIELDS = {
    "version", "conclusion", "summary", "material_status", "dimensions",
    "substantive_risks", "verification_items", "compliant_items",
    "numeric_observations",
}
RAW_DIMENSION_FIELDS = {"dimension", "status", "note"}
RAW_RISK_FIELDS = {"title", "category", "severity", "quote", "reason", "basis", "action", "dimensions"}
RAW_VERIFICATION_FIELDS = RAW_RISK_FIELDS | {"verify", "why", "owner", "impact"}
RAW_COMPLIANT_FIELDS = {"title", "quote", "reason", "basis", "conditions", "dimensions"}
RAW_NUMERIC_FIELDS = {"source_quotes", "legal_significance"}


def _load_frozen_validator():
    repo = Path(__file__).resolve().parents[4]
    path = repo / ".agents/skills/autoclaim-auto-review-v023/scripts/validate_output.py"
    spec = importlib.util.spec_from_file_location("frozen_v023_validator", path)
    if not spec or not spec.loader:
        raise RuntimeError("cannot load frozen V0.2.3 validator")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


FROZEN = _load_frozen_validator()


def _raw_item_common(source: str, item: dict, label: str, errors: list[str]) -> None:
    if item.get("category") not in CATEGORIES:
        errors.append(f"{label}: invalid category enum")
    if item.get("severity") not in SEVERITIES:
        errors.append(f"{label}: invalid severity enum")
    quote = item.get("quote")
    if not isinstance(quote, str) or not quote or quote not in source:
        errors.append(f"{label}: quote is not an exact non-empty source substring")
    else:
        errors.extend(FROZEN._layout_errors(source, item, label))
    if FROZEN._driver_basis_error(item):
        errors.append(f"{label}: driver-assistance-specific basis is not tied to a positive fact in this issue")
    if not isinstance(item.get("dimensions"), list) or not item["dimensions"]:
        errors.append(f"{label}: dimensions must contain at least one dimension")
    else:
        for dimension in item["dimensions"]:
            if dimension not in DIMENSIONS:
                errors.append(f"{label}: invalid item dimension {dimension}")


def _material_errors(source: str, status: str, verification: list[dict], errors: list[str]) -> None:
    floor = FROZEN._material_floor(source)
    if status in MATERIAL_STATUS and floor and FROZEN._status_rank(status) < FROZEN._status_rank(floor):
        errors.append(f"material_status understates input boundary: requires at least {floor}")
    if status != "材料完整":
        scope_items = [item for item in verification if item.get("category") == "material_scope"]
        if not scope_items:
            errors.append("non-complete material_status requires a material-scope verification item")


def validate_raw(source: str, report: dict) -> list[str]:
    errors: list[str] = []
    if set(report) != RAW_FIELDS:
        errors.append(f"raw top-level fields must be exactly {sorted(RAW_FIELDS)}")
    if report.get("version") != VERSION:
        errors.append(f"raw version must be {VERSION}")
    if report.get("conclusion") not in {"需修改", "未发现明显风险"}:
        errors.append("invalid conclusion enum")
    summary = report.get("summary")
    if not isinstance(summary, str) or not summary.strip():
        errors.append("summary must be a non-empty string")
    elif len(summary) > 600:
        errors.append("summary exceeds compact output limit")
    status = report.get("material_status")
    if status not in MATERIAL_STATUS:
        errors.append("invalid material_status")

    dimensions = report.get("dimensions")
    if not isinstance(dimensions, list) or len(dimensions) != 7:
        errors.append("dimensions must contain exactly seven entries")
        dimensions = []
    seen_dimensions: set[str] = set()
    for number, item in enumerate(dimensions, start=1):
        label = f"dimensions {number}"
        if not isinstance(item, dict) or set(item) != RAW_DIMENSION_FIELDS:
            errors.append(f"{label}: fields must be exactly {sorted(RAW_DIMENSION_FIELDS)}")
            continue
        dimension = item.get("dimension")
        if dimension not in DIMENSIONS or dimension in seen_dimensions:
            errors.append(f"{label}: invalid or duplicate dimension")
        seen_dimensions.add(dimension)
        if item.get("status") not in STATUSES:
            errors.append(f"{label}: invalid status")
        if not isinstance(item.get("note"), str) or not item["note"].strip():
            errors.append(f"{label}: note must be non-empty")
        if item.get("status") == "not_applicable" and not re.search(r"不适用|未涉及|未出现|不包含|没有", item.get("note", "")):
            errors.append(f"{label}: not_applicable note must explain why")

    substantive = report.get("substantive_risks")
    verification = report.get("verification_items")
    compliant = report.get("compliant_items")
    observations = report.get("numeric_observations")
    for key, value in (("substantive_risks", substantive), ("verification_items", verification), ("compliant_items", compliant), ("numeric_observations", observations)):
        if not isinstance(value, list):
            errors.append(f"{key} must be an array")
    substantive = substantive if isinstance(substantive, list) else []
    verification = verification if isinstance(verification, list) else []
    compliant = compliant if isinstance(compliant, list) else []
    observations = observations if isinstance(observations, list) else []
    for number, item in enumerate(substantive, start=1):
        label = f"substantive_risks {number}"
        if not isinstance(item, dict) or set(item) != RAW_RISK_FIELDS:
            errors.append(f"{label}: fields must be exactly {sorted(RAW_RISK_FIELDS)}")
            continue
        _raw_item_common(source, item, label, errors)
    for number, item in enumerate(verification, start=1):
        label = f"verification_items {number}"
        if not isinstance(item, dict) or set(item) != RAW_VERIFICATION_FIELDS:
            errors.append(f"{label}: fields must be exactly {sorted(RAW_VERIFICATION_FIELDS)}")
            continue
        _raw_item_common(source, item, label, errors)
        if not re.search(r"待核验|核对|不能认定|不足以|尚不能|缺少|需提供|未提供", str(item.get("reason", "")) + str(item.get("impact", ""))):
            errors.append(f"{label}: verification item must preserve conditional/evidence language")
    for number, item in enumerate(compliant, start=1):
        label = f"compliant_items {number}"
        if not isinstance(item, dict) or set(item) != RAW_COMPLIANT_FIELDS:
            errors.append(f"{label}: fields must be exactly {sorted(RAW_COMPLIANT_FIELDS)}")
            continue
        quote = item.get("quote")
        if not isinstance(quote, str) or not quote or quote not in source:
            errors.append(f"{label}: quote is not an exact non-empty source substring")
        else:
            errors.extend(FROZEN._layout_errors(source, item, label))
        if not isinstance(item.get("dimensions"), list) or not item["dimensions"]:
            errors.append(f"{label}: dimensions must contain at least one dimension")
    for number, item in enumerate(observations, start=1):
        label = f"numeric_observations {number}"
        if not isinstance(item, dict) or set(item) != RAW_NUMERIC_FIELDS:
            errors.append(f"{label}: fields must be exactly {sorted(RAW_NUMERIC_FIELDS)}")
            continue
        quotes = item.get("source_quotes")
        if not isinstance(quotes, list) or not quotes:
            errors.append(f"{label}: source_quotes must be non-empty")
        else:
            for quote in quotes:
                if not isinstance(quote, str) or not quote or quote not in source:
                    errors.append(f"{label}: source_quote is not an exact source substring")
        if not isinstance(item.get("legal_significance"), str) or not item["legal_significance"].strip():
            errors.append(f"{label}: legal_significance must be non-empty")

    # The arithmetic itself is program-owned, but the model must explicitly
    # acknowledge each deterministic signal and state its legal/measurement
    # significance.  Otherwise the program would manufacture a legal review
    # item that the model never considered.
    for signal in FROZEN.numeric_signals(source):
        matched = any(
            isinstance(item, dict)
            and isinstance(item.get("source_quotes"), list)
            and any(
                isinstance(quote, str)
                and any(quote in source_quote or source_quote in quote for source_quote in signal["source_quotes"])
                for quote in item.get("source_quotes", [])
            )
            for item in observations
        )
        if not matched:
            errors.append("numeric signal requires a model numeric_observation with source_quotes and legal_significance")

    if len(seen_dimensions) == 7:
        for dimension in dimensions:
            if dimension.get("status") == "verification_needed" and not any(
                isinstance(item, dict) and dimension["dimension"] in item.get("dimensions", []) for item in verification
            ):
                errors.append(f"dimensions {dimension['dimension']}: verification_needed has no verification item")
    if substantive and report.get("conclusion") != "需修改":
        errors.append("non-empty substantive_risks requires 需修改")
    if not substantive and not verification and re.search(r"风险|冲突|待核验|需核对|缺失|无法", summary or ""):
        errors.append("summary mentions a review item but all raw result tiers are empty")
    for item in substantive + verification + compliant:
        if isinstance(item, dict) and len(summary or "") > 0 and any(
            isinstance(item.get("quote"), str) and len(item["quote"]) >= 20 and item["quote"] in summary
            for _ in [0]
        ):
            errors.append("summary repeats a full result quote; keep summary concise")
            break
    _material_errors(source, status, [item for item in verification if isinstance(item, dict)], errors)
    return errors


def validate_final(source: str, report: dict) -> list[str]:
    errors: list[str] = []
    if report.get("version") != VERSION:
        errors.append(f"final version must be {VERSION}")
    if "dimensions" in report or "numeric_observations" in report:
        errors.append("final report contains model-owned raw fields")
    projected = []
    for key in ("substantive_risks", "verification_items"):
        for item in report.get(key, []) if isinstance(report.get(key), list) else []:
            projected.append({field: item.get(field, "") for field in (
                "title", "category", "severity", "quote", "reason", "basis", "action",
            )})
    if report.get("issues") != projected:
        errors.append("issues is not the exact program projection")
    frozen_report = copy.deepcopy(report)
    frozen_report["version"] = "0.2.3"
    errors.extend(FROZEN.validate(source, frozen_report))
    return errors


def validate(source: str, report: dict, *, raw: bool = False) -> list[str]:
    if not isinstance(report, dict):
        return ["report must be a JSON object"]
    return validate_raw(source, report) if raw or "dimensions" in report else validate_final(source, report)


def main() -> int:
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("source", type=Path)
    parser.add_argument("report", type=Path)
    parser.add_argument("--raw", action="store_true")
    args = parser.parse_args()
    errors = validate(args.source.read_text(encoding="utf-8"), json.loads(args.report.read_text(encoding="utf-8")), raw=args.raw)
    print(json.dumps({"passed": not errors, "problems": errors}, ensure_ascii=False, indent=2))
    return 0 if not errors else 1


if __name__ == "__main__":
    raise SystemExit(main())
