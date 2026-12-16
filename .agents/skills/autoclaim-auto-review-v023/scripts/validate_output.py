#!/usr/bin/env python3
"""Deterministic V0.2.3 structure, evidence-boundary and completeness checks.

The validator deliberately does not decide whether a claim is legally true. It
checks that the model separated confirmed risks from verification work, quoted
the frozen input, supplied a seven-dimension review, and respected narrow
source-fact gates. A legacy V0.2.2 report is accepted for compatibility, but a
V0.2.3 run must use the strict tiered contract.
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

CONCLUSIONS = {"需修改", "未发现明显风险"}
MATERIAL_STATUS = {"材料完整", "材料部分缺失", "关键图片或正文未识别", "不具备充分审核条件"}
DIMENSIONS = {
    "driving_assistance", "safety_performance", "technical_parameters",
    "pricing_finance", "promotion_benefits", "privacy_data",
    "third_party_authorization",
}
DIMENSION_STATUSES = {"checked", "not_applicable", "verification_needed"}
CATEGORIES = {
    "ability_overclaim", "superlative", "safety_comparison",
    "promotion_eligibility_conflict", "benefit_terms_conflict",
    "unconditional_safety_guarantee", "verified_parameter_conflict",
    "financial_disclosure", "privacy_data", "third_party_authorization",
    "material_scope", "format_terms", "measurement_consistency",
}
SEVERITIES = {"高", "中", "低"}
LEGACY_FIELDS = {"title", "category", "severity", "quote", "reason", "basis", "action"}
RISK_FIELDS = {"id", "title", "category", "severity", "quote", "reason", "basis", "action"}
VERIFICATION_FIELDS = RISK_FIELDS | {"what_to_verify", "why_needed", "business_owner", "potential_legal_impact"}
COMPLIANT_FIELDS = {"id", "title", "quote", "reason", "basis", "conditions"}
NUMERIC_FIELDS = {"id", "expression", "result", "status", "source_quotes", "note"}
NUMERIC_STATUSES = {"consistent", "conflict", "needs_context"}

LAYOUT_FACT_TERMS = (
    "小字", "小字体", "字号", "字体大小", "显著位置", "同一版面", "版面布局",
    "脚注", "页脚", "页尾", "页首", "页面底部", "页面顶部", "首屏", "角标",
    "主视觉", "图片中", "视频中", "海报中", "画面中", "画面显示",
)
DRIVER_TERMS = (
    "L2", "L3", "L4", "NOA", "NCA", "LCC", "ACC", "AEB", "AES",
    "组合驾驶辅助", "驾驶辅助", "辅助驾驶", "自动驾驶", "智能驾驶", "智能网联",
    "自动跟车", "车道保持", "自动变道", "领航辅助", "泊车辅助", "自动泊车",
)
DRIVER_BASIS_TERMS = ("工信部", "miit.gov.cn", "智能网联汽车产品准入", "组合驾驶辅助", "45号通知")
NEGATED_DRIVER_PREFIXES = (
    "不涉及", "不适用", "不属于", "未涉及", "未配置", "没有", "无", "不具备",
    "不含", "尚无", "不是", "并非", "不得引用", "不引用",
)
ARTICLE_28_THREE = ("第二十八条第二款第（三）项", "第二十八条第二款（三）项")
ARTICLE_28_FOUR = ("第二十八条第二款第（四）项", "第二十八条第二款（四）项")
SCIENTIFIC_PROOF_TERMS = ("科研成果", "统计资料", "调查结果", "文摘", "引用语", "证明材料")
EFFECT_TERMS = ("使用商品或者接受服务的效果", "使用商品的效果", "接受服务的效果")


def article_28_mapping_errors(basis: str) -> list[str]:
    errors: list[str] = []
    has_scientific = any(term in basis for term in SCIENTIFIC_PROOF_TERMS)
    has_effect = any(term in basis for term in EFFECT_TERMS)
    if has_scientific and any(term in basis for term in ARTICLE_28_FOUR):
        errors.append("basis maps scientific/statistical proof materials to Article 28(2)(4); use (3)")
    if has_effect and any(term in basis for term in ARTICLE_28_THREE):
        errors.append("basis maps product/service use effects to Article 28(2)(3); use (4)")
    return errors


def _local_context(source: str, quote: str, radius: int = 600) -> str:
    if not quote:
        return ""
    start = source.find(quote)
    if start < 0:
        return ""
    return source[max(0, start - radius): min(len(source), start + len(quote) + radius)]


def _positive_driver_fact(text: str) -> bool:
    """Return true only for a positive driver-assistance fact."""
    for term in DRIVER_TERMS:
        for match in re.finditer(re.escape(term), text, flags=re.IGNORECASE):
            prefix = text[max(0, match.start() - 18): match.start()]
            if any(prefix.rstrip().endswith(negation) for negation in NEGATED_DRIVER_PREFIXES):
                continue
            return True
    return False


def _basis_is_negated_driver_reference(basis: str) -> bool:
    if not any(term.lower() in basis.lower() for term in DRIVER_BASIS_TERMS):
        return False
    lowered = basis.lower()
    return any(marker in lowered for marker in ("不适用工信部", "不引用工信部", "不涉及驾驶辅助", "不得引用工信部"))


def _driver_basis_error(item: dict) -> bool:
    basis = str(item.get("basis", ""))
    if not any(term.lower() in basis.lower() for term in DRIVER_BASIS_TERMS):
        return False
    if _basis_is_negated_driver_reference(basis):
        return False
    associated = " ".join(str(item.get(key, "")) for key in ("title", "quote", "reason"))
    return not _positive_driver_fact(associated)


def _layout_errors(source: str, item: dict, label: str) -> list[str]:
    reason = str(item.get("reason", ""))
    context = _local_context(source, str(item.get("quote", "")))
    errors: list[str] = []
    for term in LAYOUT_FACT_TERMS:
        if term in reason and term not in context and term not in str(item.get("quote", "")):
            errors.append(f"{label}: reason adds unsupported layout/display fact ({term})")
    return errors


def numeric_signals(source: str) -> list[dict]:
    """Find high-value, explainable energy-distance arithmetic signals."""
    energy = re.search(r"(?:百公里电耗|电耗)\s*([0-9]+(?:\.[0-9]+)?)\s*(?:度|kWh)", source, flags=re.IGNORECASE)
    distance = re.search(r"(?:1\s*度电|每度电)\s*(?:约|大约|可)?\s*(?:跑|行驶|续航)\s*([0-9]+(?:\.[0-9]+)?)\s*(?:公里|km)", source, flags=re.IGNORECASE)
    if not energy or not distance:
        return []
    consumption = float(energy.group(1))
    distance_per_unit = float(distance.group(1))
    implied = consumption * distance_per_unit
    status = "conflict" if abs(implied - 100.0) > 10.0 else "needs_context"
    return [{
        "kind": "energy_distance",
        "expression": f"{consumption:g} × {distance_per_unit:g} = {implied:g} 公里/百公里",
        "status": status,
        "source_quotes": [energy.group(0), distance.group(0)],
    }]


def _material_floor(source: str) -> str | None:
    if re.search(r"未做\s*OCR|图片正文未转录|图片承载|纯图片|关键图片|图片文字未识别|核心图片", source, flags=re.IGNORECASE):
        return "关键图片或正文未识别"
    if re.search(r"未见任何.*正文|正文未抓取|未抓取到.*正文|无法形成可复核快照|材料部分缺失|缺少.*正文", source):
        return "材料部分缺失"
    if re.search(r"不具备充分审核条件|无法对.*作实质合规判断|无法完成.*审核", source):
        return "不具备充分审核条件"
    return None


def _status_rank(status: str) -> int:
    return {"材料完整": 0, "材料部分缺失": 1, "关键图片或正文未识别": 2, "不具备充分审核条件": 3}.get(status, -1)


def _check_item_shape(item: object, fields: set[str], label: str, errors: list[str]) -> bool:
    if not isinstance(item, dict) or set(item) != fields:
        errors.append(f"{label}: fields must be exactly {sorted(fields)}")
        return False
    return True


def _check_common_item(source: str, item: dict, label: str, errors: list[str], *, require_prefix: str | None = None) -> None:
    item_id = str(item.get("id", ""))
    if require_prefix and not re.fullmatch(re.escape(require_prefix) + r"[0-9]{2}", item_id):
        errors.append(f"{label}: id must match {require_prefix}NN")
    if item.get("category") not in CATEGORIES:
        errors.append(f"{label}: invalid category enum")
    if item.get("severity") not in SEVERITIES:
        errors.append(f"{label}: invalid severity enum")
    quote = item.get("quote")
    if not isinstance(quote, str) or not quote or quote not in source:
        errors.append(f"{label}: quote is not an exact non-empty source substring")
    else:
        errors.extend(_layout_errors(source, item, label))
    basis = str(item.get("basis", ""))
    if _driver_basis_error(item):
        errors.append(f"{label}: driver-assistance-specific basis is not tied to a positive fact in this issue")
    errors.extend(f"{label}: {message}" for message in article_28_mapping_errors(basis))


def _validate_legacy(source: str, report: dict) -> list[str]:
    errors: list[str] = []
    if set(report) != {"conclusion", "summary", "issues"}:
        errors.append("legacy top-level fields must be exactly conclusion, summary, issues")
    if report.get("conclusion") not in CONCLUSIONS:
        errors.append("invalid conclusion enum")
    if not isinstance(report.get("summary"), str):
        errors.append("summary must be a string")
    issues = report.get("issues")
    if not isinstance(issues, list):
        return errors + ["issues must be an array"]
    for number, issue in enumerate(issues, start=1):
        label = f"issue {number}"
        if not _check_item_shape(issue, LEGACY_FIELDS, label, errors):
            continue
        _check_common_item(source, issue, label, errors)
    if not issues and report.get("conclusion") != "未发现明显风险":
        errors.append("empty issues requires 未发现明显风险")
    if issues and report.get("conclusion") != "需修改":
        errors.append("non-empty issues requires 需修改")
    return errors


def _validate_dimensions(report: dict, all_ids: set[str], errors: list[str]) -> None:
    dimensions = report.get("dimension_review")
    if not isinstance(dimensions, list):
        errors.append("dimension_review must be an array")
        return
    seen: set[str] = set()
    referenced: set[str] = set()
    for number, item in enumerate(dimensions, start=1):
        label = f"dimension_review {number}"
        if not isinstance(item, dict) or set(item) != {"dimension", "status", "evidence", "item_ids"}:
            errors.append(f"{label}: fields must be exactly ['dimension', 'evidence', 'item_ids', 'status']")
            continue
        dimension = item.get("dimension")
        if dimension not in DIMENSIONS:
            errors.append(f"{label}: invalid dimension")
        elif dimension in seen:
            errors.append(f"{label}: duplicate dimension")
        else:
            seen.add(dimension)
        status = item.get("status")
        if status not in DIMENSION_STATUSES:
            errors.append(f"{label}: invalid status")
        if not isinstance(item.get("evidence"), str) or not item["evidence"].strip():
            errors.append(f"{label}: evidence must be non-empty")
        if not isinstance(item.get("item_ids"), list):
            errors.append(f"{label}: item_ids must be an array")
            continue
        for item_id in item["item_ids"]:
            if not isinstance(item_id, str):
                errors.append(f"{label}: item_ids must contain strings")
            elif item_id not in all_ids:
                errors.append(f"{label}: unknown item id {item_id}")
            else:
                referenced.add(item_id)
        if status == "not_applicable" and not re.search(r"不适用|未涉及|未出现|不包含|没有", item.get("evidence", "")):
            errors.append(f"{label}: not_applicable must explain why the dimension is not applicable")
        if status == "verification_needed" and not item.get("item_ids"):
            errors.append(f"{label}: verification_needed must reference verification items")
    missing = DIMENSIONS - seen
    if missing:
        errors.append(f"dimension_review missing dimensions: {sorted(missing)}")
    for item_id in all_ids - referenced:
        errors.append(f"result item {item_id} is not referenced by dimension_review")


def _validate_v023(source: str, report: dict) -> list[str]:
    errors: list[str] = []
    allowed = {"version", "conclusion", "summary", "material_status", "dimension_review", "substantive_risks", "verification_items", "compliant_items", "numeric_checks", "issues"}
    if not set(report).issubset(allowed):
        errors.append(f"V0.2.3 top-level has unexpected fields: {sorted(set(report) - allowed)}")
    if report.get("version") != "0.2.3":
        errors.append("version must be 0.2.3")
    if report.get("conclusion") not in CONCLUSIONS:
        errors.append("invalid conclusion enum")
    if not isinstance(report.get("summary"), str) or not report.get("summary", "").strip():
        errors.append("summary must be a non-empty string")
    status = report.get("material_status")
    if status not in MATERIAL_STATUS:
        errors.append("invalid material_status")

    arrays = ("substantive_risks", "verification_items", "compliant_items", "numeric_checks")
    for key in arrays:
        if not isinstance(report.get(key), list):
            errors.append(f"{key} must be an array")

    substantive = report.get("substantive_risks", []) if isinstance(report.get("substantive_risks"), list) else []
    verification = report.get("verification_items", []) if isinstance(report.get("verification_items"), list) else []
    compliant = report.get("compliant_items", []) if isinstance(report.get("compliant_items"), list) else []
    all_ids: set[str] = set()
    for number, item in enumerate(substantive, start=1):
        label = f"substantive_risks {number}"
        if _check_item_shape(item, RISK_FIELDS, label, errors):
            if item.get("id") in all_ids:
                errors.append(f"{label}: duplicate id")
            all_ids.add(item.get("id"))
            _check_common_item(source, item, label, errors, require_prefix="SR-")
    for number, item in enumerate(verification, start=1):
        label = f"verification_items {number}"
        if _check_item_shape(item, VERIFICATION_FIELDS, label, errors):
            if item.get("id") in all_ids:
                errors.append(f"{label}: duplicate id")
            all_ids.add(item.get("id"))
            _check_common_item(source, item, label, errors, require_prefix="VR-")
            if not re.search(r"待核验|核对|不能认定|不足以|尚不能|缺少|需提供|未提供", str(item.get("reason", "")) + str(item.get("potential_legal_impact", ""))):
                errors.append(f"{label}: verification item must preserve conditional/evidence language")
    for number, item in enumerate(compliant, start=1):
        label = f"compliant_items {number}"
        if _check_item_shape(item, COMPLIANT_FIELDS, label, errors):
            if item.get("id") in all_ids:
                errors.append(f"{label}: duplicate id")
            all_ids.add(item.get("id"))
            quote = item.get("quote")
            if not isinstance(quote, str) or not quote or quote not in source:
                errors.append(f"{label}: quote is not an exact non-empty source substring")
            errors.extend(_layout_errors(source, item, label))

    _validate_dimensions(report, all_ids, errors)

    numeric_checks = report.get("numeric_checks", []) if isinstance(report.get("numeric_checks"), list) else []
    numeric_ids: set[str] = set()
    for number, item in enumerate(numeric_checks, start=1):
        label = f"numeric_checks {number}"
        if not _check_item_shape(item, NUMERIC_FIELDS, label, errors):
            continue
        if not re.fullmatch(r"NC-[0-9]{2}", str(item.get("id", ""))):
            errors.append(f"{label}: id must match NCNN")
        if item.get("id") in numeric_ids:
            errors.append(f"{label}: duplicate id")
        numeric_ids.add(item.get("id"))
        if item.get("status") not in NUMERIC_STATUSES:
            errors.append(f"{label}: invalid status")
        if not isinstance(item.get("source_quotes"), list) or not item["source_quotes"]:
            errors.append(f"{label}: source_quotes must be non-empty")
        else:
            for quote in item["source_quotes"]:
                if not isinstance(quote, str) or not quote or quote not in source:
                    errors.append(f"{label}: source_quote is not an exact source substring")
    signals = numeric_signals(source)
    if signals:
        if not numeric_checks:
            errors.append("numeric claims require at least one numeric_check")
        elif not any(item.get("status") in {"conflict", "needs_context"} for item in numeric_checks if isinstance(item, dict)):
            errors.append("numeric claims require a conflict or needs_context check")
        if not any(item.get("category") in {"measurement_consistency", "verified_parameter_conflict"} for item in substantive + verification if isinstance(item, dict)):
            errors.append("numeric tension requires a substantive or verification item in a measurement category")

    floor = _material_floor(source)
    if status in MATERIAL_STATUS and floor and _status_rank(status) < _status_rank(floor):
        errors.append(f"material_status understates input boundary: requires at least {floor}")
    if status != "材料完整":
        scope_items = [item for item in verification if isinstance(item, dict) and (item.get("category") == "material_scope" or re.search(r"图片|正文|OCR|抓取|快照|材料", str(item.get("title", "")) + str(item.get("reason", ""))))]
        if not scope_items:
            errors.append("non-complete material_status requires a material-scope verification item")

    if substantive and report.get("conclusion") != "需修改":
        errors.append("non-empty substantive_risks requires 需修改")
    if not substantive and not verification and not compliant and report.get("conclusion") == "需修改":
        errors.append("需修改 requires at least one result item")
    if not substantive and not verification and re.search(r"风险|冲突|待核验|需核对|缺失|无法", report.get("summary", "")):
        errors.append("summary mentions a review item but all result tiers are empty")

    seen_pairs: set[tuple[str, str]] = set()
    for collection_name, collection in (("substantive_risks", substantive), ("verification_items", verification)):
        for number, item in enumerate(collection, start=1):
            if not isinstance(item, dict):
                continue
            pair = (str(item.get("category")), str(item.get("quote")))
            if pair in seen_pairs:
                errors.append(f"{collection_name} {number}: exact category/quote duplicate; separate risk mechanisms or merge explicitly")
            seen_pairs.add(pair)

    if "issues" in report:
        if not isinstance(report["issues"], list):
            errors.append("compatibility issues must be an array")
        else:
            for number, item in enumerate(report["issues"], start=1):
                label = f"issues {number}"
                if _check_item_shape(item, LEGACY_FIELDS, label, errors):
                    _check_common_item(source, item, label, errors)
    return errors


def validate(source: str, report: dict, strict_v023: bool = True) -> list[str]:
    if not isinstance(report, dict):
        return ["report must be a JSON object"]
    if report.get("version") == "0.2.3":
        return _validate_v023(source, report)
    if strict_v023:
        return ["report is not a V0.2.3 object; use legacy mode explicitly for V0.2.2"]
    return _validate_legacy(source, report)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("source", type=Path)
    parser.add_argument("report", type=Path)
    parser.add_argument("--legacy", action="store_true", help="allow V0.2.2 three-field reports")
    args = parser.parse_args()
    errors = validate(
        args.source.read_text(encoding="utf-8"),
        json.loads(args.report.read_text(encoding="utf-8")),
        strict_v023=not args.legacy,
    )
    print(json.dumps({"passed": not errors, "problems": errors}, ensure_ascii=False, indent=2))
    return 0 if not errors else 1


if __name__ == "__main__":
    raise SystemExit(main())
