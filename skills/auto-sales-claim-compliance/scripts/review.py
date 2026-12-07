#!/usr/bin/env python3
"""Deterministic offline screening for China auto marketing copy.

Not a legal opinion, live legal lookup, or factual verification.
"""
from __future__ import annotations
import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

VERSION = "0.1.0"
LEGAL_SNAPSHOT = "2026-12-07"
MAX_TEXT_LENGTH = 50000

SOURCES = {
    "AD-4": {"title": "中华人民共和国广告法", "provision": "第四条",
             "url": "https://www.samr.gov.cn/zw/zfxxgk/fdzdgknr/fgs/art/2023/art_5474cf75173c45d6a0379730fb4e8d97.html",
             "note": "广告真实性及不得欺骗、误导消费者"},
    "AD-8": {"title": "中华人民共和国广告法", "provision": "第八条",
             "url": "https://www.samr.gov.cn/zw/zfxxgk/fdzdgknr/fgs/art/2023/art_5474cf75173c45d6a0379730fb4e8d97.html",
             "note": "商品性能、功能、价格、允诺等表述须准确清楚明白"},
    "AD-9-3": {"title": "中华人民共和国广告法", "provision": "第九条第三项",
               "url": "https://www.samr.gov.cn/zw/zfxxgk/fdzdgknr/fgs/art/2023/art_5474cf75173c45d6a0379730fb4e8d97.html",
               "note": "对国家级、最高级、最佳等用语的限制；需结合语境核验"},
    "AD-11": {"title": "中华人民共和国广告法", "provision": "第十一条",
              "url": "https://www.samr.gov.cn/zw/zfxxgk/fdzdgknr/fgs/art/2023/art_5474cf75173c45d6a0379730fb4e8d97.html",
              "note": "引证数据资料真实性、准确性、出处和适用范围"},
    "AD-28": {"title": "中华人民共和国广告法", "provision": "第二十八条",
              "url": "https://www.samr.gov.cn/zw/zfxxgk/fdzdgknr/fgs/art/2023/art_5474cf75173c45d6a0379730fb4e8d97.html",
              "note": "虚假广告认定须考虑实际情况及对购买行为的影响"},
    "AUCL-9": {"title": "中华人民共和国反不正当竞争法（2025年修订）", "provision": "第九条",
               "url": "https://ipc.court.gov.cn/zh-cn/news/view-6249.html",
               "note": "虚假或者引人误解的商业宣传"},
    "MIIT-2025": {"title": "工信部联通装〔2025〕45号及附件1技术指南", "provision": "附件1：规范营销宣传行为",
                  "url": "https://www.miit.gov.cn/zwgk/zcwj/wjfb/tz/art/2025/art_1f663dddc5ee4754bb833586b2bf0853.html",
                  "note": "组合驾驶辅助功能宣传不得暗示可作为自动驾驶使用；需核验附件原文"},
}

PATTERNS = {
    "restricted_superlative": re.compile(r"国家级|最高级|最佳"),
    "ranking_claim": re.compile(r"全国第一|行业第一|全球第一|全网第一|销量第一|第一名"),
    "driving_overclaim": re.compile(r"全自动驾驶|完全自动驾驶|无人驾驶|无需接管|不用看路|无需驾驶员|不需要驾驶员|解放双手|自动驾驶"),
    "range_claim": re.compile(r"(?:CLTC|WLTC|NEDC|纯电|综合|实际|实测)?\s*续航[^，。；;\n]{0,28}?(?:[2-9]\d{2}|1\d{3})\s*(?:km|KM|公里)", re.I),
    "price_claim": re.compile(r"(?:只要|仅需|起售价|售价|到手价|低至|首付|限时价|优惠价|购车价)[^，。；;\n]{0,24}?\d+(?:\.\d+)?\s*(?:万元|万|元)"),
    "commitment_claim": re.compile(r"终身免费|永久免费|永不收费|免费升级|保证升级|必定升级"),
    "safety_guarantee": re.compile(r"100\s*%\s*安全|零事故|绝对安全|永不发生事故"),
}
RISK_ORDER = {"high": 3, "medium": 2, "needs_review": 1}


def clause_for(text: str, start: int, end: int) -> str:
    left = max((text.rfind(sep, 0, start) for sep in "。！？；;\n"), default=-1) + 1
    rights = [pos for sep in "。！？；;\n" if (pos := text.find(sep, end)) != -1]
    return text[left:min(rights) if rights else len(text)]


def driving_negated(clause: str, phrase: str) -> bool:
    if phrase != "自动驾驶":
        return False
    return bool(re.search(r"(?:并非|不是|不等于|不能作为|不代表|并不属于|不可作为|非)\s*自动驾驶", clause))


def evidence_links(evidence: list[dict[str, Any]], quote: str) -> list[dict[str, Any]]:
    return [
        {"id": e["id"], "status": "submitted_unverified", "type": e.get("type", "unspecified")}
        for e in evidence
        if isinstance(e.get("claim_quote"), str) and e["claim_quote"]
        and (quote in e["claim_quote"] or e["claim_quote"] in quote)
    ]


def review(payload: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(payload, dict):
        raise ValueError("input must be a JSON object")
    text = payload.get("text")
    if not isinstance(text, str) or not text.strip():
        raise ValueError("text must be a nonempty string")
    if len(text) > MAX_TEXT_LENGTH:
        raise ValueError(f"text exceeds {MAX_TEXT_LENGTH} characters")
    evidence = payload.get("evidence", [])
    if not isinstance(evidence, list) or any(not isinstance(e, dict) or not isinstance(e.get("id"), str) for e in evidence):
        raise ValueError("evidence must be a list of objects with id")
    findings: list[dict[str, Any]] = []
    seen: set[tuple[str, int, int]] = set()

    def add(category: str, match: re.Match[str], risk: str, refs: list[str], reason: str,
            revision: str, documents: list[str]) -> None:
        key = (category, match.start(), match.end())
        if key in seen:
            return
        seen.add(key)
        quote = text[match.start():match.end()]
        findings.append({
            "id": "", "category": category, "risk": risk,
            "status": "potential_risk_requires_review" if risk == "high" else "pending_factual_and_legal_verification",
            "quote": quote, "span": {"start": match.start(), "end": match.end()},
            "reason": reason, "legal_bases": [dict(id=r, **SOURCES[r]) for r in refs],
            "submitted_evidence": evidence_links(evidence, quote),
            "requested_evidence": documents,
            "revision_suggestion": revision,
        })

    for match in PATTERNS["restricted_superlative"].finditer(text):
        add("absolute_term", match, "high", ["AD-9-3"],
            "出现广告法列举的绝对化用语；需结合完整语境和适用例外人工核验。",
            "删除或改为有出处、适用条件且可证明的具体产品指标。", ["完整宣传版面", "比较口径与技术证据"])

    for match in PATTERNS["ranking_claim"].finditer(text):
        add("market_ranking", match, "medium", ["AD-4", "AD-11", "AUCL-9"],
            "排名类主张需要注明对象、地区、时间、统计口径及可靠来源。",
            "给出可核验出处、统计口径及适用时间；无法核验时删去。", ["排名报告及发布机构", "数据范围与时间"])

    for match in PATTERNS["driving_overclaim"].finditer(text):
        clause = clause_for(text, match.start(), match.end())
        if driving_negated(clause, match.group()):
            continue
        assist = bool(re.search(r"(?:L\s*[012]|辅助驾驶|组合驾驶辅助|驾驶辅助)", clause, re.I))
        risk = "high" if assist else "needs_review"
        add("driving_automation", match, risk, ["MIIT-2025", "AD-4", "AD-8"],
            ("在辅助驾驶上下文中出现可能被理解为自动驾驶的表述。" if assist else
             "涉及自动驾驶能力主张，需先核对真实自动化等级、获批功能与适用场景；不能凭关键词认定不合规。"),
            "使用产品实际获准的功能名称，并准确说明驾驶员义务、系统边界和使用条件。",
            ["产品准入资料", "用户手册相关章节", "功能测试报告", "实际功能命名"])

    for match in PATTERNS["range_claim"].finditer(text):
        clause = clause_for(text, match.start(), match.end())
        contains_conditions = bool(re.search(r"CLTC|WLTC|NEDC|工况|测试条件|测试标准", clause, re.I))
        add("range_and_performance", match, "medium", ["AD-8", "AD-11", "AUCL-9"],
            "续航数值须匹配具体车型配置及测试结果。" + ("仍须核对测试报告与适用配置。" if contains_conditions else "当前表述未见清楚的测试工况信息。"),
            "补充车型版本、测试工况及必要限定语，并使用已确认的检测数据。",
            ["适用车型配置", "检测报告", "测试标准及工况"])

    for match in PATTERNS["price_claim"].finditer(text):
        clause = clause_for(text, match.start(), match.end())
        has_terms = bool(re.search(r"截止|截至|有效期|适用|条件|具体以|详见|限时|起售|起价", clause))
        add("pricing_and_promotion", match, "medium", ["AD-8", "AD-4"],
            "价格/优惠口径应核对车型、地区、有效期和附加条件。" + ("已有部分限定语，仍需核对真实优惠规则。" if has_terms else "未识别到完整的适用限制。"),
            "明确适用车型、地区、活动期限、优惠条件和实际支付规则。",
            ["有效价格表", "活动规则", "适用车型/地区与活动日期"])

    for match in PATTERNS["commitment_claim"].finditer(text):
        add("service_commitment", match, "medium", ["AD-8", "AD-4", "AUCL-9"],
            "终身/永久/免费/保证升级承诺应核对合同权益、适用范围和履行能力。",
            "写明权益范围、限制条件、服务期限；对未来功能不作未经确认的保证。",
            ["服务条款", "OTA功能规划及正式承诺依据", "权益适用范围"])

    for match in PATTERNS["safety_guarantee"].finditer(text):
        add("safety_guarantee", match, "high", ["AD-4", "AD-28", "AUCL-9"],
            "对车辆安全作绝对性效果保证，存在明显误导风险；不直接作违法认定。",
            "删除绝对安全承诺；如需描述安全性能，采用有条件、可验证的指标。",
            ["产品安全测试及统计数据", "主张适用范围"])

    findings.sort(key=lambda f: (f["span"]["start"], f["span"]["end"], f["category"]))
    for i, finding in enumerate(findings, 1):
        finding["id"] = f"F-{i:03d}"
    if not findings:
        overall, recommendation = "no_rule_hit", "manual_review_still_required"
    else:
        overall = max((f["risk"] for f in findings), key=RISK_ORDER.__getitem__)
        recommendation = ("hold_for_legal_review" if overall == "high" else
                          "collect_product_evidence_and_review" if overall == "medium" else
                          "manual_context_verification")
    return {
        "skill": "auto-sales-claim-compliance", "version": VERSION,
        "review_mode": "deterministic_offline_screening", "legal_snapshot_date": LEGAL_SNAPSHOT,
        "material_id": str(payload.get("material_id", "unnamed")),
        "product_model": payload.get("product_model"),
        "channel": payload.get("channel"),
        "overall_risk": overall,
        "publication_recommendation": recommendation,
        "finding_count": len(findings),
        "findings": findings,
        "scope_note": "仅执行内置关键词和模式风险初筛；未命中不等于合规。未核验法规现行效力、产品事实、证据真实性、广告上下文及所有地方规则。",
        "human_review_required": True,
        "next_steps": ["核对完整宣传材料及广告属性", "向产品/市场/销售收集对应证明材料",
                       "复核法规及政策现行效力和适用范围", "由法务确认最终审核结论"],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Offline car advertising preliminary compliance screening")
    parser.add_argument("--input", "-i", type=Path, help="JSON input file; omit for stdin")
    parser.add_argument("--output", "-o", type=Path, help="JSON output file; omit for stdout")
    args = parser.parse_args()
    try:
        raw = args.input.read_text(encoding="utf-8") if args.input else sys.stdin.read()
        report = review(json.loads(raw))
        formatted = json.dumps(report, ensure_ascii=False, indent=2) + "\n"
        if args.output:
            args.output.write_text(formatted, encoding="utf-8")
        else:
            sys.stdout.write(formatted)
        return 0
    except (OSError, ValueError, json.JSONDecodeError) as e:
        sys.stderr.write(f"INPUT_ERROR: {e}\n")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
