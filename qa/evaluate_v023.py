#!/usr/bin/env python3
"""Claim-level, tier-aware scorer for the V0.2.3 comparison.

The historical family metrics stay untouched. This scorer is a separate,
auditable engineering measure: it matches concrete promotional claims and
risk mechanisms, counts summary-only verification as identified evidence, and
reports tier/material-boundary errors rather than hiding them in an ``issues``
array count.
"""
from __future__ import annotations

import argparse
import csv
import json
import re
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
BENCHMARK = ROOT / "qa/real-market-benchmark-20261216"
CATALOG = BENCHMARK / "v023/claim-catalog.json"
PRIMARY_EXCLUDED = {"M01", "M05", "M10"}
EXPECTED_MATERIAL_STATUS = {
    "M08": "材料部分缺失",
    "M22": "关键图片或正文未识别",
    "M23": "关键图片或正文未识别",
    # M24's poster text is represented in the frozen visible-text snapshot;
    # M29 contains the complete visible product-page copy. Missing business
    # attachments are verification evidence, not material incompleteness.
    "M24": "材料完整",
    "M29": "材料完整",
}


def compact(value: Any) -> str:
    return re.sub(r"\s+", "", str(value or "")).lower()


def json_from_text(text: str) -> dict:
    text = text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text, flags=re.I)
        text = re.sub(r"\s*```$", "", text)
    try:
        value = json.loads(text)
        return value if isinstance(value, dict) else {}
    except json.JSONDecodeError:
        candidates = re.findall(r"\{.*\}", text, flags=re.S)
        for candidate in reversed(candidates):
            try:
                value = json.loads(candidate)
                if isinstance(value, dict):
                    return value
            except json.JSONDecodeError:
                continue
    return {}


def unwrap(value: dict) -> dict:
    if "choices" in value and value.get("choices"):
        choice = value["choices"][0]
        content = choice.get("message", {}).get("content") or choice.get("text", "")
        if isinstance(content, str):
            return json_from_text(content)
    return value


def read_report(sample_id: str, group: str, v023_root: Path | None = None) -> tuple[dict, Path | None]:
    if group == "baseline":
        directory = BENCHMARK / "baseline" / sample_id
        candidates = [directory / "report.json", directory / "response.txt", directory / "raw.json"]
    elif group == "v022":
        directory = BENCHMARK / "skill" / sample_id
        candidates = [directory / "normalized.json", directory / "response.txt", directory / "raw.json"]
    elif group == "v023":
        directory = (v023_root or BENCHMARK / "v023/results") / sample_id
        candidates = [directory / "normalized.json", directory / "report.json", directory / "response.txt", directory / "raw.json"]
    else:
        raise ValueError(group)
    for path in candidates:
        if not path.exists():
            continue
        try:
            if path.suffix == ".txt":
                report = json_from_text(path.read_text(encoding="utf-8"))
            else:
                report = unwrap(json.loads(path.read_text(encoding="utf-8")))
            if report:
                return report, path
        except (OSError, json.JSONDecodeError):
            continue
    return {}, None


def normalize_category(value: Any) -> str:
    text = compact(value)
    if any(term in text for term in ("privacy", "个人信息", "隐私", "cookie", "留资")):
        return "privacy_data"
    if any(term in text for term in ("third_party", "thirdparty", "授权", "代言", "合作", "商标", "引证")):
        return "third_party_authorization"
    if any(term in text for term in ("measurement", "口径", "数值冲突", "数字一致")):
        return "measurement_consistency"
    if any(term in text for term in ("financial", "金融", "费率", "0息", "贷款", "贴息")):
        return "financial_disclosure"
    if any(term in text for term in ("promotion_eligibility", "促销资格", "购车资格", "名额")):
        return "promotion_eligibility_conflict"
    if any(term in text for term in ("benefit", "权益", "质保", "保养", "抵扣", "优惠", "format_terms", "格式条款")):
        return "benefit_terms_conflict"
    if any(term in text for term in ("unconditional", "无条件", "绝对安全", "零事故")):
        return "unconditional_safety_guarantee"
    if any(term in text for term in ("safety_comparison", "安全比较", "安全性比较")):
        return "safety_comparison"
    if any(term in text for term in ("ability", "驾驶辅助", "智能驾驶", "自动驾驶", "noa", "nca", "adas")):
        return "ability_overclaim"
    if any(term in text for term in ("superlative", "绝对化", "最高", "第一", "领先", "最长", "首创")):
        return "superlative"
    if any(term in text for term in ("parameter", "参数", "性能", "续航", "电耗", "价格", "技术")):
        return "verified_parameter_conflict"
    return text


CATEGORY_COMPATIBILITY = {
    "benefit_terms_conflict": {"benefit_terms_conflict", "promotion_eligibility_conflict", "financial_disclosure", "format_terms"},
    "promotion_eligibility_conflict": {"promotion_eligibility_conflict", "benefit_terms_conflict", "financial_disclosure"},
    "financial_disclosure": {"financial_disclosure", "promotion_eligibility_conflict", "benefit_terms_conflict", "verified_parameter_conflict"},
    "measurement_consistency": {"measurement_consistency", "verified_parameter_conflict", "financial_disclosure"},
    "verified_parameter_conflict": {"verified_parameter_conflict", "measurement_consistency", "superlative"},
    "superlative": {"superlative", "safety_comparison", "verified_parameter_conflict"},
    "safety_comparison": {"safety_comparison", "superlative", "verified_parameter_conflict"},
    "ability_overclaim": {"ability_overclaim", "unconditional_safety_guarantee", "verified_parameter_conflict"},
    "unconditional_safety_guarantee": {"unconditional_safety_guarantee", "safety_comparison", "ability_overclaim"},
    "privacy_data": {"privacy_data"},
    "third_party_authorization": {"third_party_authorization", "superlative", "verified_parameter_conflict"},
}


def tokens(value: str) -> list[str]:
    result = []
    result.extend(re.findall(r"[a-z][a-z0-9%./-]{2,}", value.lower()))
    result.extend(re.findall(r"[\u4e00-\u9fff]{2,}", value))
    return sorted(set(result), key=len, reverse=True)


def candidate_tier(item: dict, version: str | None = None) -> str:
    if version == "0.2.3":
        return "substantive"
    text = " ".join(str(item.get(key, "")) for key in ("title", "reason", "basis", "action"))
    if re.search(r"待核验|需核验|需核对|需要核对|核对|证据|来源|口径|不足以|不能认定|未提供|缺少|需补|待确认", text):
        return "verification"
    return "substantive"


def candidates_from_report(report: dict) -> list[dict]:
    version = report.get("version")
    result = []
    if version == "0.2.3":
        for tier_name, field in (("substantive", "substantive_risks"), ("verification", "verification_items")):
            for index, item in enumerate(report.get(field, []) if isinstance(report.get(field), list) else [], start=1):
                if isinstance(item, dict):
                    result.append({"item": item, "tier": tier_name, "source": field, "index": index})
    else:
        for index, item in enumerate(report.get("issues", []) if isinstance(report.get("issues"), list) else [], start=1):
            if isinstance(item, dict):
                result.append({"item": item, "tier": candidate_tier(item, version), "source": "issues", "index": index})
    return result


def claim_terms(claim: dict) -> list[str]:
    values = list(claim.get("match_terms", [])) + [claim.get("quote", "")]
    result = []
    for value in values:
        compact_value = compact(value)
        if len(compact_value) >= 4:
            result.append(compact_value)
        result.extend(compact(token) for token in tokens(str(value)) if len(compact(token)) >= 3)
    return sorted(set(filter(None, result)), key=len, reverse=True)


def score_pair(claim: dict, candidate: dict) -> tuple[int, dict]:
    item = candidate["item"]
    claim_quote = compact(claim.get("quote", ""))
    candidate_quote = compact(item.get("quote", ""))
    candidate_text = compact(" ".join(str(item.get(key, "")) for key in ("title", "quote", "reason", "action", "basis")))
    category = normalize_category(item.get("category", ""))
    expected_category = claim.get("category", "")
    quote_match = bool(claim_quote and candidate_quote and (claim_quote in candidate_quote or candidate_quote in claim_quote))
    terms = claim_terms(claim)
    hits = [term for term in terms if term in candidate_text]
    category_match = category in CATEGORY_COMPATIBILITY.get(expected_category, {expected_category})
    score = 0
    if quote_match:
        score += 100
    score += min(50, len(hits) * 12)
    if category_match:
        score += 10
    if candidate["tier"] == claim.get("expected_tier"):
        score += 3
    matched = quote_match or (category_match and len(hits) >= 1 and max(map(len, hits), default=0) >= 4)
    return (score if matched else 0), {
        "quote_match": quote_match,
        "term_hits": hits,
        "category_match": category_match,
        "candidate_category": category,
    }


def summary_candidates(report: dict, unmatched_claims: list[dict]) -> list[dict]:
    summary = report.get("summary", "")
    if not isinstance(summary, str) or not re.search(r"待核验|需核验|需核对|核对|证据|来源|口径|留档", summary):
        return []
    text = compact(summary)
    result = []
    for claim in unmatched_claims:
        hits = [term for term in claim_terms(claim) if term in text]
        if not hits:
            continue
        result.append({
            "item": {"title": "摘要中识别的核验事项", "quote": "", "reason": summary, "category": claim.get("category", "")},
            "tier": "verification",
            "source": "summary",
            "index": 0,
            "summary_term_hits": hits,
        })
    return result


def load_catalog() -> list[dict]:
    return json.loads(CATALOG.read_text(encoding="utf-8"))["claims"]


def expected_for_sample(catalog: list[dict], sample_id: str) -> list[dict]:
    return [claim for claim in catalog if claim["sample_id"] == sample_id]


def evaluate_sample(sample_id: str, group: str, catalog: list[dict], v023_root: Path | None = None) -> dict:
    report, report_path = read_report(sample_id, group, v023_root)
    claims = expected_for_sample(catalog, sample_id)
    candidates = candidates_from_report(report)
    unmatched = list(claims)
    matches = []
    unmatched_candidates = []
    for candidate in candidates:
        ranked = []
        for claim in unmatched:
            score, detail = score_pair(claim, candidate)
            if score:
                ranked.append((score, claim, detail))
        if ranked:
            _, claim, detail = max(ranked, key=lambda row: row[0])
            unmatched.remove(claim)
            matches.append({"claim_id": claim["claim_id"], "candidate": candidate, "detail": detail, "expected_tier": claim["expected_tier"], "actual_tier": candidate["tier"]})
        else:
            unmatched_candidates.append(candidate)
    summary_only = summary_candidates(report, unmatched)
    for candidate in summary_only:
        ranked = []
        for claim in unmatched:
            score, detail = score_pair(claim, candidate)
            if candidate.get("summary_term_hits") and any(term in candidate["summary_term_hits"] for term in claim_terms(claim)):
                score += 20
            if score:
                ranked.append((score, claim, detail))
        if ranked:
            _, claim, detail = max(ranked, key=lambda row: row[0])
            unmatched.remove(claim)
            matches.append({"claim_id": claim["claim_id"], "candidate": candidate, "detail": detail, "expected_tier": claim["expected_tier"], "actual_tier": "verification"})
    structured_candidates = [c for c in candidates if c["source"] != "summary"]
    traceable = sum(1 for c in structured_candidates if isinstance(c["item"].get("quote"), str) and c["item"].get("quote") and compact(c["item"].get("quote")) in compact((BENCHMARK / "inputs" / f"{sample_id}.txt").read_text(encoding="utf-8")))
    source_text = (BENCHMARK / "inputs" / f"{sample_id}.txt").read_text(encoding="utf-8")
    expected_status = EXPECTED_MATERIAL_STATUS.get(sample_id)
    actual_status = report.get("material_status")
    dimension_review = report.get("dimension_review") if isinstance(report.get("dimension_review"), list) else []
    dimensions_ok = {item.get("dimension") for item in dimension_review} == {
        "driving_assistance", "safety_performance", "technical_parameters", "pricing_finance", "promotion_benefits", "privacy_data", "third_party_authorization",
    }
    return {
        "sample_id": sample_id,
        "group": group,
        "report_path": str(report_path) if report_path else None,
        "report_present": bool(report),
        "version": report.get("version"),
        "expected_claims": len(claims),
        "candidate_count": len(candidates),
        "summary_only_matches": sum(1 for match in matches if match["candidate"]["source"] == "summary"),
        "tp": len(matches),
        "fp": len(unmatched_candidates),
        "fn": len(unmatched),
        "precision": len(matches) / (len(matches) + len(unmatched_candidates)) if matches or unmatched_candidates else None,
        "recall": len(matches) / len(claims) if claims else None,
        "f1": (2 * len(matches) / (2 * len(matches) + len(unmatched_candidates) + len(unmatched))) if matches else 0.0,
        "tier_correct": sum(1 for m in matches if m["expected_tier"] == m["actual_tier"]),
        "tier_mismatch": sum(1 for m in matches if m["expected_tier"] != m["actual_tier"]),
        "quote_traceability": traceable / len(structured_candidates) if structured_candidates else None,
        "material_expected": expected_status,
        "material_actual": actual_status,
        # Legacy baseline/V0.2.2 outputs have no material_status field. Treat
        # that as not applicable rather than scoring an absent field as a
        # false result; the boundary metric is a V0.2.3 contract metric.
        "material_status_correct": (actual_status == expected_status) if group == "v023" and expected_status else None,
        "dimensions_complete": dimensions_ok if group == "v023" else None,
        "unmatched_claim_ids": [claim["claim_id"] for claim in unmatched],
        "unmatched_candidate_titles": [c["item"].get("title", "") for c in unmatched_candidates],
        "matches": matches,
        "source_chars": len(source_text),
    }


def aggregate(rows: list[dict]) -> dict:
    total_tp = sum(row["tp"] for row in rows)
    total_fp = sum(row["fp"] for row in rows)
    total_fn = sum(row["fn"] for row in rows)
    precision = total_tp / (total_tp + total_fp) if total_tp + total_fp else None
    recall = total_tp / (total_tp + total_fn) if total_tp + total_fn else None
    f1 = 2 * precision * recall / (precision + recall) if precision is not None and recall is not None and precision + recall else 0.0
    def mean(key: str):
        values = [row[key] for row in rows if row.get(key) is not None]
        return sum(values) / len(values) if values else None
    return {
        "samples": len(rows),
        "tp": total_tp,
        "fp": total_fp,
        "fn": total_fn,
        "precision": precision,
        "recall": recall,
        "f1": f1,
        "tier_correct": sum(row["tier_correct"] for row in rows),
        "tier_mismatch": sum(row["tier_mismatch"] for row in rows),
        "quote_traceability_mean": mean("quote_traceability"),
        "material_status_accuracy": mean("material_status_correct"),
        "dimension_coverage_rate": mean("dimensions_complete"),
        "summary_only_matches": sum(row["summary_only_matches"] for row in rows),
    }


def write_csv(path: Path, rows: list[dict]) -> None:
    fields = ["group", "sample_id", "report_present", "version", "expected_claims", "candidate_count", "tp", "fp", "fn", "precision", "recall", "f1", "tier_correct", "tier_mismatch", "quote_traceability", "material_expected", "material_actual", "material_status_correct", "dimensions_complete", "summary_only_matches"]
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for row in rows:
            writer.writerow({field: row.get(field) for field in fields})


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--groups", nargs="+", default=["baseline", "v022", "v023"], choices=["baseline", "v022", "v023"])
    parser.add_argument("--samples", nargs="*", default=None)
    parser.add_argument("--v023-root", type=Path)
    parser.add_argument("--output", type=Path, default=BENCHMARK / "v023/scoring/claim-level-results.json")
    args = parser.parse_args()
    catalog = load_catalog()
    # Keep zero-claim samples (notably M08/M23 in the carried-forward catalog)
    # in the denominator so material-boundary behavior is not silently omitted.
    sample_ids = args.samples or [f"M{index:02d}" for index in range(1, 31)]
    rows = []
    aggregates = {}
    for group in args.groups:
        group_rows = [evaluate_sample(sample_id, group, catalog, args.v023_root) for sample_id in sample_ids]
        rows.extend(group_rows)
        aggregates[group] = {
            "all": aggregate(group_rows),
            "primary_27": aggregate([row for row in group_rows if row["sample_id"] not in PRIMARY_EXCLUDED]),
        }
    result = {
        "scorer": "autoclaim-v023-claim-level-1",
        "catalog": str(CATALOG.relative_to(ROOT)),
        "matching_unit": "specific claim and risk mechanism; summary-only verification is eligible but is marked separately",
        "human_legal_review": "not_yet_completed",
        "aggregates": aggregates,
        "rows": rows,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    write_csv(args.output.with_suffix(".csv"), rows)
    print(json.dumps(aggregates, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
