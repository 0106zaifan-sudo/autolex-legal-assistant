#!/usr/bin/env python3
"""Convert the compact Stability R1 model object into the full report object.

The model does not emit IDs, dimension_review, numeric expressions/results, or
the legacy issues projection. This module derives those structural fields and
never edits a legal judgment or silently removes an item.
"""
from __future__ import annotations

import argparse
import copy
import importlib.util
import json
import re
from pathlib import Path

try:
    from numeric_audit import audit_text
except ModuleNotFoundError:  # Support direct import by the offline test runner.
    _numeric_path = Path(__file__).with_name("numeric_audit.py")
    _numeric_spec = importlib.util.spec_from_file_location("stability_r1_numeric_audit", _numeric_path)
    if not _numeric_spec or not _numeric_spec.loader:
        raise
    _numeric_module = importlib.util.module_from_spec(_numeric_spec)
    _numeric_spec.loader.exec_module(_numeric_module)
    audit_text = _numeric_module.audit_text

VERSION = "0.2.3-stability-r1"
DIMENSIONS = (
    "driving_assistance", "safety_performance", "technical_parameters",
    "pricing_finance", "promotion_benefits", "privacy_data",
    "third_party_authorization",
)
PREFIXES = (
    ("substantive_risks", "SR"),
    ("verification_items", "VR"),
    ("compliant_items", "CI"),
)


def _compact_with_offsets(text: str) -> tuple[str, list[int]]:
    compact: list[str] = []
    offsets: list[int] = []
    for index, char in enumerate(text):
        if not char.isspace():
            compact.append(char)
            offsets.append(index)
    return "".join(compact), offsets


def restore_quote(source: str, quote: str) -> tuple[str | None, str | None]:
    if quote in source:
        return quote, None
    source_compact, offsets = _compact_with_offsets(source)
    quote_compact, _ = _compact_with_offsets(quote)
    if not quote_compact:
        return None, "quote is empty"
    starts = [match.start() for match in re.finditer(re.escape(quote_compact), source_compact)]
    if len(starts) != 1:
        return None, "quote is not an exact substring and whitespace recovery is not unique"
    start = starts[0]
    end = start + len(quote_compact) - 1
    return source[offsets[start]: offsets[end] + 1], "quote whitespace normalized"


def _as_text(value: object) -> str:
    return value if isinstance(value, str) else ""


def _item_dimensions(item: dict) -> list[str]:
    values = item.get("dimensions")
    if not isinstance(values, list):
        return []
    return list(dict.fromkeys(value for value in values if isinstance(value, str)))


def _final_item(source: str, item: dict, item_id: str, *, verification: bool, changes: list[str]) -> tuple[dict, list[str]]:
    raw_quote = _as_text(item.get("quote"))
    quote, change = restore_quote(source, raw_quote)
    if quote is not None and quote != raw_quote:
        changes.append(f"{item_id}.quote: {change}")
    final = {
        "id": item_id,
        "title": _as_text(item.get("title")),
        "category": _as_text(item.get("category")),
        "severity": _as_text(item.get("severity")),
        "quote": quote if quote is not None else raw_quote,
        "reason": _as_text(item.get("reason")),
        "basis": _as_text(item.get("basis")),
        "action": _as_text(item.get("action")),
    }
    if verification:
        final.update({
            "what_to_verify": _as_text(item.get("verify")),
            "why_needed": _as_text(item.get("why")),
            "business_owner": _as_text(item.get("owner")),
            "potential_legal_impact": _as_text(item.get("impact")),
        })
    return final, _item_dimensions(item)


def _final_compliant(source: str, item: dict, item_id: str, changes: list[str]) -> tuple[dict, list[str]]:
    raw_quote = _as_text(item.get("quote"))
    quote, change = restore_quote(source, raw_quote)
    if quote is not None and quote != raw_quote:
        changes.append(f"{item_id}.quote: {change}")
    final = {
        "id": item_id,
        "title": _as_text(item.get("title")),
        "quote": quote if quote is not None else raw_quote,
        "reason": _as_text(item.get("reason")),
        "basis": _as_text(item.get("basis")),
        "conditions": _as_text(item.get("conditions")),
    }
    return final, _item_dimensions(item)


def _legacy_projection(result: dict) -> list[dict]:
    projection: list[dict] = []
    for key in ("substantive_risks", "verification_items"):
        items = result.get(key) if isinstance(result.get(key), list) else []
        for item in items:
            projection.append({field: item.get(field, "") for field in (
                "title", "category", "severity", "quote", "reason", "basis", "action",
            )})
    return projection


def _numeric_checks(source: str, observations: list[dict]) -> list[dict]:
    signals = audit_text(source)
    used: set[int] = set()
    checks: list[dict] = []
    for signal in signals:
        selected: dict | None = None
        selected_index: int | None = None
        for index, observation in enumerate(observations):
            if not isinstance(observation, dict):
                continue
            quotes = observation.get("source_quotes")
            if isinstance(quotes, list) and any(
                isinstance(quote, str) and quote and any(quote in source_quote or source_quote in quote for source_quote in signal["source_quotes"])
                for quote in quotes
            ):
                selected = observation
                selected_index = index
                break
        if selected_index is not None:
            used.add(selected_index)
        significance = _as_text((selected or {}).get("legal_significance"))
        checks.append({
            "id": f"NC-{len(checks) + 1:02d}",
            "expression": signal["expression"],
            "result": f"程序计算信号：{signal['status']}",
            "status": signal["status"],
            "source_quotes": signal["source_quotes"],
            "note": (significance + "；" if significance else "") + "算术信号不等同于已证实虚假，仍需核对车型、工况和统计口径。",
        })
    for index, observation in enumerate(observations):
        if index in used or not isinstance(observation, dict):
            continue
        raw_quotes = observation.get("source_quotes")
        if not isinstance(raw_quotes, list) or not raw_quotes:
            continue
        source_quotes = [quote for quote in raw_quotes if isinstance(quote, str)]
        significance = _as_text(observation.get("legal_significance"))
        checks.append({
            "id": f"NC-{len(checks) + 1:02d}",
            "expression": "程序未识别预设的可计算关系",
            "result": "保留模型标记的数字口径事项",
            "status": "needs_context",
            "source_quotes": source_quotes,
            "note": significance or "需业务提供数字来源、适用车型、测试条件和统计口径。",
        })
    return checks


def normalize(source: str, report: dict) -> tuple[dict, list[str]]:
    result = copy.deepcopy(report)
    changes: list[str] = []
    if result.get("version") != VERSION:
        raise ValueError(f"version must be {VERSION}")

    final: dict = {
        "version": VERSION,
        "conclusion": _as_text(result.get("conclusion")),
        "summary": _as_text(result.get("summary")),
        "material_status": _as_text(result.get("material_status")),
        "dimension_review": [],
        "substantive_risks": [],
        "verification_items": [],
        "compliant_items": [],
        "numeric_checks": [],
    }
    item_dimensions: dict[str, list[str]] = {}
    for tier, prefix in PREFIXES:
        items = result.get(tier)
        if not isinstance(items, list):
            items = []
        for index, item in enumerate(items, start=1):
            if not isinstance(item, dict):
                item = {}
            item_id = f"{prefix}-{index:02d}"
            if tier == "compliant_items":
                normalized, dims = _final_compliant(source, item, item_id, changes)
            else:
                normalized, dims = _final_item(
                    source,
                    item,
                    item_id,
                    verification=tier == "verification_items",
                    changes=changes,
                )
            final[tier].append(normalized)
            item_dimensions[item_id] = dims
            changes.append(f"{tier}[{index}].id: generated by program")

    raw_dimensions = result.get("dimensions")
    if not isinstance(raw_dimensions, list):
        raw_dimensions = []
    by_dimension = {
        item.get("dimension"): item
        for item in raw_dimensions
        if isinstance(item, dict) and isinstance(item.get("dimension"), str)
    }
    for dimension in DIMENSIONS:
        review = by_dimension.get(dimension, {})
        item_ids = [item_id for item_id, dims in item_dimensions.items() if dimension in dims]
        final["dimension_review"].append({
            "dimension": dimension,
            "status": _as_text(review.get("status")),
            "evidence": _as_text(review.get("note")),
            "item_ids": item_ids,
        })
    changes.append("dimension_review: generated from compact dimensions and item dimensions")

    observations = result.get("numeric_observations")
    final["numeric_checks"] = _numeric_checks(source, observations if isinstance(observations, list) else [])
    changes.append("numeric_checks: generated by deterministic numeric audit")
    final["issues"] = _legacy_projection(final)
    changes.append("issues: generated backward-compatible projection")
    return final, changes


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("source", type=Path)
    parser.add_argument("report", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--changes", type=Path)
    args = parser.parse_args()
    source = args.source.read_text(encoding="utf-8")
    report = json.loads(args.report.read_text(encoding="utf-8"))
    normalized, changes = normalize(source, report)
    args.output.write_text(json.dumps(normalized, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if args.changes:
        args.changes.write_text(json.dumps(changes, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
