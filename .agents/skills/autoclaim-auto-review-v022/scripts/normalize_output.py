#!/usr/bin/env python3
"""Deterministically normalize format-only report differences.

This script never changes a legal category, severity, reason, basis, or action.
It only maps known conclusion aliases and restores a quote when the only
difference is whitespace and the matching source span is unique.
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

SEVERITY_RANK = {"高": 3, "中": 2, "低": 1}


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
    starts = [m.start() for m in re.finditer(re.escape(quote_compact), source_compact)]
    if len(starts) != 1:
        return None, "quote is not an exact substring and whitespace recovery is not unique"
    start = starts[0]
    end = start + len(quote_compact) - 1
    original = source[offsets[start] : offsets[end] + 1]
    return original, "quote whitespace normalized"


def normalize(source: str, report: dict) -> tuple[dict, list[str]]:
    result = json.loads(json.dumps(report, ensure_ascii=False))
    changes: list[str] = []
    issues = result.get("issues", [])
    conclusion = result.get("conclusion")
    if conclusion in {"需修改后通过", "需修改并通过", "需修改/通过"} and issues:
        result["conclusion"] = "需修改"
        changes.append("conclusion: alias mapped to 需修改")
    elif conclusion in {"通过", "通过审核", "未发现风险"} and not issues:
        result["conclusion"] = "未发现明显风险"
        changes.append("conclusion: alias mapped to 未发现明显风险")
    summary = result.get("summary")
    if isinstance(summary, str):
        for alias, canonical in SUMMARY_ALIASES.items():
            if alias in summary:
                result["summary"] = result["summary"].replace(alias, canonical)
                changes.append(f"summary: {alias} mapped to {canonical}")
    for number, issue in enumerate(issues, start=1):
        quote = issue.get("quote")
        if not isinstance(quote, str):
            continue
        restored, change = restore_quote(source, quote)
        if restored is not None and restored != quote:
            issue["quote"] = restored
            changes.append(f"issues[{number}].quote: {change}")
    # Apply the same generic merge rule as references/22 and references/23:
    # one benefit fact must not survive as both benefit_terms_conflict and
    # promotion_eligibility_conflict. This does not rewrite a legal reason;
    # it only removes an overlapping lower-priority duplicate.
    kept: list[dict] = []
    removed: list[tuple[int, str]] = []
    for original_index, issue in enumerate(result.get("issues", []), start=1):
        quote = issue.get("quote") if isinstance(issue, dict) else None
        if not isinstance(quote, str):
            kept.append(issue)
            continue
        start = source.find(quote)
        end = start + len(quote) if start >= 0 else -1
        duplicate_index = None
        for index, prior in enumerate(kept):
            prior_quote = prior.get("quote") if isinstance(prior, dict) else None
            prior_start = source.find(prior_quote) if isinstance(prior_quote, str) else -1
            prior_end = prior_start + len(prior_quote) if prior_start >= 0 and isinstance(prior_quote, str) else -1
            overlap = start >= 0 and prior_start >= 0 and max(0, min(end, prior_end) - max(start, prior_start)) > 0
            same_or_benefit_pair = (
                isinstance(prior, dict)
                and (prior.get("category") == issue.get("category")
                     or {prior.get("category"), issue.get("category")} == {"benefit_terms_conflict", "promotion_eligibility_conflict"})
            )
            if overlap and same_or_benefit_pair:
                duplicate_index = index
                break
        if duplicate_index is None:
            kept.append(issue)
            continue
        prior = kept[duplicate_index]
        prior_rank = SEVERITY_RANK.get(prior.get("severity"), 0) if isinstance(prior, dict) else 0
        current_rank = SEVERITY_RANK.get(issue.get("severity"), 0)
        # Benefit terms is the direct category for a single donated service;
        # otherwise keep the higher-priority issue and preserve its fields.
        if issue.get("category") == "benefit_terms_conflict" and prior.get("category") == "promotion_eligibility_conflict":
            kept[duplicate_index] = issue
            removed.append((original_index, "promotion_eligibility_conflict duplicate; retained benefit_terms_conflict"))
        elif not (prior.get("category") == "benefit_terms_conflict" and issue.get("category") == "promotion_eligibility_conflict") and current_rank > prior_rank:
            kept[duplicate_index] = issue
            removed.append((original_index, "overlapping lower-priority duplicate"))
        else:
            removed.append((original_index, "overlapping duplicate"))
    if len(kept) != len(result.get("issues", [])):
        result["issues"] = kept
        changes.extend(f"issues[{index}]: {reason} removed" for index, reason in removed)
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
