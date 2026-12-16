#!/usr/bin/env python3
"""Format-only V0.2.3 normalization.

This module restores unique whitespace-only quotes, maps conclusion aliases,
canonicalizes structural tier IDs, and creates the legacy ``issues`` projection
from the three result tiers. It never drops an independent result or changes
legal fields.
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

SUMMARY_ALIASES = {
    "需修改后通过": "需修改",
    "需修改并通过": "需修改",
    "需修改/通过": "需修改",
}


def compact_with_offsets(text: str) -> tuple[str, list[int]]:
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
    source_compact, offsets = compact_with_offsets(source)
    quote_compact, _ = compact_with_offsets(quote)
    if not quote_compact:
        return None, "quote is empty"
    starts = [match.start() for match in re.finditer(re.escape(quote_compact), source_compact)]
    if len(starts) != 1:
        return None, "quote is not an exact substring and whitespace recovery is not unique"
    start = starts[0]
    end = start + len(quote_compact) - 1
    original = source[offsets[start]: offsets[end] + 1]
    return original, "quote whitespace normalized"


def _normalize_quote_fields(source: str, item: dict, path: str, changes: list[str]) -> None:
    quote = item.get("quote")
    if isinstance(quote, str):
        restored, change = restore_quote(source, quote)
        if restored is not None and restored != quote:
            item["quote"] = restored
            changes.append(f"{path}.quote: {change}")


def _normalize_numeric_quotes(source: str, item: dict, path: str, changes: list[str]) -> None:
    quotes = item.get("source_quotes")
    if not isinstance(quotes, list):
        return
    for index, quote in enumerate(quotes):
        if not isinstance(quote, str):
            continue
        restored, change = restore_quote(source, quote)
        if restored is not None and restored != quote:
            quotes[index] = restored
            changes.append(f"{path}.source_quotes[{index}]: {change}")


def _canonicalize_ids(result: dict, changes: list[str]) -> None:
    """Canonicalize structural IDs without changing substantive fields.

    Models sometimes return S-01/V-01/C-01/N-01 despite the fixed schema's
    tier prefixes. IDs are bookkeeping, so deterministic renumbering is a
    safe format adaptation; all dimension references are updated together.
    """
    id_map: dict[str, str] = {}
    for tier, prefix in (("substantive_risks", "SR"), ("verification_items", "VR"), ("compliant_items", "CI"), ("numeric_checks", "NC")):
        items = result.get(tier)
        if not isinstance(items, list):
            continue
        for index, item in enumerate(items, start=1):
            if not isinstance(item, dict):
                continue
            old_id = item.get("id")
            new_id = f"{prefix}-{index:02d}"
            if old_id != new_id:
                if isinstance(old_id, str) and old_id:
                    id_map[old_id] = new_id
                item["id"] = new_id
                changes.append(f"{tier}[{index}].id: canonicalized to {new_id}")
    dimensions = result.get("dimension_review")
    if isinstance(dimensions, list) and id_map:
        for index, dimension in enumerate(dimensions, start=1):
            if not isinstance(dimension, dict) or not isinstance(dimension.get("item_ids"), list):
                continue
            updated = [id_map.get(item_id, item_id) for item_id in dimension["item_ids"]]
            if updated != dimension["item_ids"]:
                dimension["item_ids"] = updated
                changes.append(f"dimension_review[{index}].item_ids: updated after canonical ID mapping")


def _legacy_projection(report: dict) -> list[dict]:
    projection: list[dict] = []
    for key in ("substantive_risks", "verification_items"):
        for item in report.get(key, []) if isinstance(report.get(key), list) else []:
            if not isinstance(item, dict):
                continue
            projection.append({field: item.get(field, "") for field in ("title", "category", "severity", "quote", "reason", "basis", "action")})
    return projection


def normalize(source: str, report: dict) -> tuple[dict, list[str]]:
    result = json.loads(json.dumps(report, ensure_ascii=False))
    changes: list[str] = []
    if result.get("version") == "0.2.3":
        if result.get("conclusion") in {"需修改后通过", "需修改并通过", "需修改/通过"}:
            result["conclusion"] = "需修改"
            changes.append("conclusion: alias mapped to 需修改")
        elif result.get("conclusion") in {"通过", "通过审核", "未发现风险"}:
            result["conclusion"] = "未发现明显风险"
            changes.append("conclusion: alias mapped to 未发现明显风险")
        summary = result.get("summary")
        if isinstance(summary, str):
            for alias, canonical in SUMMARY_ALIASES.items():
                if alias in summary:
                    result["summary"] = result["summary"].replace(alias, canonical)
                    changes.append(f"summary: {alias} mapped to {canonical}")
        for tier in ("substantive_risks", "verification_items", "compliant_items"):
            items = result.get(tier, [])
            if not isinstance(items, list):
                continue
            for index, item in enumerate(items, start=1):
                if not isinstance(item, dict):
                    continue
                _normalize_quote_fields(source, item, f"{tier}[{index}]", changes)
        for index, item in enumerate(result.get("numeric_checks", []) if isinstance(result.get("numeric_checks"), list) else [], start=1):
            if isinstance(item, dict):
                _normalize_numeric_quotes(source, item, f"numeric_checks[{index}]", changes)
        _canonicalize_ids(result, changes)
        projection = _legacy_projection(result)
        if result.get("issues") != projection:
            result["issues"] = projection
            changes.append("issues: rebuilt backward-compatible projection from substantive_risks and verification_items")
        return result, changes

    # A small compatibility path for old three-field reports. It intentionally
    # does not apply V0.2.2's destructive duplicate merge rule.
    if result.get("conclusion") in {"需修改后通过", "需修改并通过", "需修改/通过"} and result.get("issues"):
        result["conclusion"] = "需修改"
        changes.append("conclusion: alias mapped to 需修改")
    elif result.get("conclusion") in {"通过", "通过审核", "未发现风险"} and not result.get("issues"):
        result["conclusion"] = "未发现明显风险"
        changes.append("conclusion: alias mapped to 未发现明显风险")
    if isinstance(result.get("summary"), str):
        for alias, canonical in SUMMARY_ALIASES.items():
            if alias in result["summary"]:
                result["summary"] = result["summary"].replace(alias, canonical)
                changes.append(f"summary: {alias} mapped to {canonical}")
    for index, item in enumerate(result.get("issues", []) if isinstance(result.get("issues"), list) else [], start=1):
        if isinstance(item, dict):
            _normalize_quote_fields(source, item, f"issues[{index}]", changes)
    return result, changes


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
