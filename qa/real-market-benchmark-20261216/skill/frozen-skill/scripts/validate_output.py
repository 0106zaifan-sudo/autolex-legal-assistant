#!/usr/bin/env python3
"""Deterministic structural, source-location, and duplicate-risk checks."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

CONCLUSIONS = {"需修改", "未发现明显风险"}
CATEGORIES = {
    "ability_overclaim",
    "superlative",
    "safety_comparison",
    "promotion_eligibility_conflict",
    "benefit_terms_conflict",
    "unconditional_safety_guarantee",
    "verified_parameter_conflict",
}
SEVERITIES = {"高", "中", "低"}
FIELDS = {"title", "category", "severity", "quote", "reason", "basis", "action"}
LAYOUT_TERMS = ("小字", "小字体", "字号", "字体大小", "显著位置", "版面", "同一版面", "脚注", "页脚")
SUMMARY_ALIASES = ("需修改后通过", "需修改并通过", "需修改/通过")
DRIVER_ASSIST_SOURCE_TERMS = (
    "L2", "L3", "L4", "组合驾驶辅助", "辅助驾驶", "自动驾驶", "智能驾驶", "智能网联",
    "城市领航辅助", "领航辅助驾驶", "领航辅助",
)
DRIVER_ASSIST_BASIS_TERMS = ("工信部", "miit.gov.cn", "智能网联汽车产品准入", "组合驾驶辅助", "45号通知")
ARTICLE_28_THREE = ("第二十八条第二款第（三）项", "第二十八条第二款（三）项")
ARTICLE_28_FOUR = ("第二十八条第二款第（四）项", "第二十八条第二款（四）项")
SCIENTIFIC_PROOF_TERMS = ("科研成果", "统计资料", "调查结果", "文摘", "引用语", "证明材料")
EFFECT_TERMS = ("使用商品或者接受服务的效果", "使用商品的效果", "接受服务的效果")


def article_28_mapping_errors(basis: str) -> list[str]:
    """Catch the two commonly confused Article 28(2) subparagraphs.

    This is deliberately a narrow citation-consistency check. It does not
    decide whether the underlying facts are proved; a missing attachment or
    an unresolved source remains a legal-review question for the model/user.
    """
    errors: list[str] = []
    has_scientific = any(term in basis for term in SCIENTIFIC_PROOF_TERMS)
    has_effect = any(term in basis for term in EFFECT_TERMS)
    if has_scientific and any(term in basis for term in ARTICLE_28_FOUR):
        errors.append("basis maps scientific/statistical proof materials to Article 28(2)(4); use (3)")
    if has_effect and any(term in basis for term in ARTICLE_28_THREE):
        errors.append("basis maps product/service use effects to Article 28(2)(3); use (4)")
    return errors


def validate(source: str, report: dict) -> list[str]:
    errors: list[str] = []
    if set(report) != {"conclusion", "summary", "issues"}:
        errors.append("top-level fields must be exactly conclusion, summary, issues")
    if report.get("conclusion") not in CONCLUSIONS:
        errors.append("invalid conclusion enum")
    if not isinstance(report.get("summary"), str):
        errors.append("summary must be a string")
    elif any(alias in report["summary"] for alias in SUMMARY_ALIASES):
        errors.append("summary uses non-canonical conclusion alias")
    issues = report.get("issues")
    if not isinstance(issues, list):
        return errors + ["issues must be an array"]
    spans: list[tuple[int, int, str, str]] = []
    for number, issue in enumerate(issues, start=1):
        if not isinstance(issue, dict) or set(issue) != FIELDS:
            errors.append(f"issue {number}: fields must be exactly {sorted(FIELDS)}")
            continue
        if issue["category"] not in CATEGORIES:
            errors.append(f"issue {number}: invalid category enum")
        if issue["severity"] not in SEVERITIES:
            errors.append(f"issue {number}: invalid severity enum")
        quote = issue["quote"]
        if not isinstance(quote, str) or quote not in source:
            errors.append(f"issue {number}: quote is not an exact source substring")
            continue
        start = source.find(quote)
        spans.append((start, start + len(quote), issue["category"], str(number)))
        if any(term in issue["reason"] for term in LAYOUT_TERMS) and not any(term in source for term in LAYOUT_TERMS):
            errors.append(f"issue {number}: reason adds unsupported layout/display fact")
        if any(term in issue["basis"] for term in DRIVER_ASSIST_BASIS_TERMS) and not any(term in source for term in DRIVER_ASSIST_SOURCE_TERMS):
            errors.append(f"issue {number}: driver-assistance-specific basis lacks explicit source fact")
        errors.extend(f"issue {number}: {message}" for message in article_28_mapping_errors(issue["basis"]))
    for index, left in enumerate(spans):
        for right in spans[index + 1 :]:
            overlap = max(0, min(left[1], right[1]) - max(left[0], right[0]))
            if overlap and (left[2] == right[2] or {left[2], right[2]} == {"benefit_terms_conflict", "promotion_eligibility_conflict"}):
                errors.append(f"issues {left[3]} and {right[3]} overlap as duplicate risk facts")
    if not issues and report.get("conclusion") != "未发现明显风险":
        errors.append("empty issues requires 未发现明显风险")
    if issues and report.get("conclusion") != "需修改":
        errors.append("non-empty issues requires 需修改")
    return errors


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("source", type=Path)
    parser.add_argument("report", type=Path)
    args = parser.parse_args()
    errors = validate(args.source.read_text(encoding="utf-8"), json.loads(args.report.read_text(encoding="utf-8")))
    print(json.dumps({"passed": not errors, "problems": errors}, ensure_ascii=False, indent=2))
    return 0 if not errors else 1


if __name__ == "__main__":
    raise SystemExit(main())
