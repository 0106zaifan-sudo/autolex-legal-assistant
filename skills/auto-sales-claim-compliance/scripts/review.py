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

VERSION = "0.2.0"
LEGAL_SNAPSHOT = "2026-12-07"
MAX_TEXT_LENGTH = 50000

REVISION_TEMPLATES = {
    "absolute_term": "【车型配置】的【产品指标】为【已核实数值及单位】。",
    "market_ranking": "据【来源】统计，【车型】在【时间、地区和比较范围】按【指标】排名【名次】。",
    "driving_automation": "【车型】提供【获准功能名称】，适用于【使用条件】。驾驶员须【驾驶职责】。",
    "range_and_performance": "【车型配置】在【测试工况】下的续航里程为【已核实里程】公里。",
    "pricing_and_promotion": "【车型】在【地区】的活动价格为【已确认金额】，适用期限为【日期】，享受该价格须满足【条件】。",
    "service_commitment": "【适用用户】可在【期限】内享受【服务内容】，费用及适用条件为【正式权益条款】。",
    "safety_guarantee": "【车型】在【测试条件】下的【安全指标】为【已核实结果】。",
    "charging_performance": "【车型及电池版本】在【温度及充电设施条件】下，从【起始 SOC】充至【结束 SOC】需【实测时间】。",
    "comparative_performance": "根据【对比报告】，【车型配置】与【对比车型配置】在【同一测试条件】下的【指标】分别为【数值】和【数值】。",
}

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
    "ranking_claim": re.compile(r"全国第一|行业第一|同级第一|全球第一|全网第一|销量第一|第一名"),
    "driving_overclaim": re.compile(r"全自动驾驶|完全自动驾驶|无人驾驶|无需接管|不用看路|无需驾驶员|不需要驾驶员|解放双手|全程不用管|自动驾驶"),
    "range_claim": re.compile(r"(?:CLTC|WLTC|NEDC|纯电|综合|实际|实测)?\s*续航[^，。；;\n]{0,28}?(?:(?:[2-9]\d{2}|1\d{3})\s*(?:km|KM|公里)|[一二三四五六七八九]百(?:[零一二三四五六七八九十]{0,3})?公里)", re.I),
    "price_claim": re.compile(r"(?:只要|仅需|起售价|售价|到手价|低至|首付|限时价|优惠价|购车价)[^，。；;\n]{0,24}?\d+(?:\.\d+)?\s*(?:万元|万|元)"),
    "commitment_claim": re.compile(r"终身免费|永久免费|永不收费|免费升级|保证升级|必定升级"),
    "safety_guarantee": re.compile(r"100\s*%\s*安全|零事故|绝对安全|永不发生事故|永不起火"),
    "charging_claim": re.compile(
        r"(?:充电|快充)[^。！？；;\n]{0,32}?\d{1,3}\s*(?:分钟|分|min|小时|h)"
        r"[^。！？；;\n]{0,25}?(?:\d{1,3}\s*%|(?:续航|补能)[^。！？；;\n]{0,12}\d{2,4}\s*(?:km|公里))"
        r"|\d{1,3}\s*(?:分钟|分|min|小时|h)\s*(?:充电|快充)[^。！？；;\n]{0,20}?\d{1,3}\s*%"
        r"|(?<![\d.])(?:从\s*)?(?P<soc_start>\d{1,2})\s*%\s*(?:到|至|升至|充至)\s*"
        r"(?P<soc_end>100|[1-9]?\d)\s*%\s*[，,、]?\s*(?:仅需|只需|耗时|用时|最快)\s*\d{1,3}\s*(?:分钟|分|min)",
        re.I,
    ),
}
RISK_ORDER = {"high": 3, "medium": 2, "needs_review": 1}


def clause_bounds(text: str, start: int, end: int) -> tuple[int, int]:
    left = max((text.rfind(sep, 0, start) for sep in "。！？；;!?\n\f"), default=-1) + 1
    rights = [pos for sep in "。！？；;!?\n\f" if (pos := text.find(sep, end)) != -1]
    return left, min(rights, default=len(text))


def clause_for(text: str, start: int, end: int) -> str:
    left, right = clause_bounds(text, start, end)
    return text[left:right]


def assertion_negated(clause: str, phrase: str, occurrence: int | None = None) -> bool:
    """Conservative lexical guard: negated warnings are not product promises.

    This is deliberately incomplete. Semantic review still needs a human/LLM.
    """
    i = clause.find(phrase) if occurrence is None else occurrence
    if i < 0:
        return False
    # Negation must belong to this occurrence. A later assertion has its own scope.
    prefix = re.split(r"[，,]\s*(?:但(?:是)?|却|然而|不过|相反|而是)", clause[:i])[-1]
    local = re.split(r"[，,、]", prefix)[-1]
    if re.search(r"(?:并非|不是|非|不等于|不属于|不具备|不支持|不可能|无法保证|不承诺|"
                 r"不能(?:实现|保证)?|不可(?:实现)?|不得|禁止|请勿|切勿|勿|不要|不提供|不享受|"
                 r"不宣传|不宣称|不保证|无法(?:实现|达到)|没有|未提供|未达到|未承诺|绝非)\s*$", local):
        return True
    if re.search(r"(?:切勿|不得|不要|请勿|勿|不应|避免|不能|不可|不可以|禁止)"
                 r"[^，,。！？；;\n]{0,22}(?:视为|当作|作为|理解为|称为|误认为|认为|以为|宣称|宣传)"
                 r"[^，,。！？；;\n]{0,18}$", prefix):
        return True
    if re.search(r"(?:禁止|不得|切勿|请勿)(?:宣称|声称|宣传)[^，,。！？；;\n]{0,38}$", prefix):
        return True
    if re.search(r"(?:介绍|科普|讲解|比较|区分|探讨)[^。！？；;\n]{0,25}" + re.escape(phrase) + r"[^。！？；;\n]{0,25}(?:区别|差异|概念)", clause):
        return True
    return False


def driving_negated(clause: str, phrase: str, occurrence: int | None = None) -> bool:
    return assertion_negated(clause, phrase, occurrence)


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
        left, right = clause_bounds(text, match.start(), match.end())
        if key in seen or assertion_negated(text[left:right], match.group(), match.start() - left):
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
            REVISION_TEMPLATES["absolute_term"], ["完整宣传版面", "比较口径与技术证据"])

    for match in PATTERNS["ranking_claim"].finditer(text):
        if match.group() == "行业第一" and text[match.end():].startswith("梯队"):
            continue
        add("market_ranking", match, "medium", ["AD-4", "AD-11", "AUCL-9"],
            "排名类主张需要注明对象、地区、时间、统计口径及可靠来源。",
            REVISION_TEMPLATES["market_ranking"], ["排名报告及发布机构", "数据范围与时间"])

    for match in PATTERNS["driving_overclaim"].finditer(text):
        left, right = clause_bounds(text, match.start(), match.end())
        clause = text[left:right]
        if driving_negated(clause, match.group(), match.start() - left):
            continue
        assist = bool(re.search(r"(?:L\s*[012](?![\d.])|辅助驾驶|组合驾驶辅助|驾驶辅助)",
                                re.split(r"[，,]\s*(?:但是?|却|然而|不过)", clause[:match.end() - left])[-1] +
                                clause[match.end() - left:], re.I))
        # A bounded, explicitly scoped disclaimer can qualify a nearby headline.
        window_left = max(0, match.start() - 100, text.rfind('\f', 0, match.start()) + 1,
                          text.rfind('\n\n', 0, match.start()) + 1)
        window_right = min(len(text), match.end() + 100)
        for separator in ('\f', '\n\n'):
            pos = text.find(separator, match.end())
            if pos != -1:
                window_right = min(window_right, pos)
        cross_line_qualification = bool(
            match.group() in ("全自动驾驶", "完全自动驾驶") and
            re.search(r"(?:本功能|此功能|该功能)?(?:仅为|仅支持|只支持|只有)\s*"
                      r"L\s*[012]\s*(?:级)?\s*(?:组\s*合\s*)?辅\s*助\s*驾\s*驶",
                      text[window_left:window_right], re.I)
        )
        risk = "high" if assist or cross_line_qualification else "needs_review"
        add("driving_automation", match, risk, ["MIIT-2025", "AD-4", "AD-8"],
            ("同一宣传材料含L0-L2辅助驾驶限定语，与全自动驾驶主张可能产生冲突；应核实标题和限定语的相对位置及消费者理解。"
             if cross_line_qualification else
             "在辅助驾驶上下文中出现可能被理解为自动驾驶的表述。"
             if assist else
             "涉及自动驾驶能力主张，需先核对真实自动化等级、获批功能与适用场景；不能凭关键词认定不合规。"),
            REVISION_TEMPLATES["driving_automation"],
            ["产品准入资料", "用户手册相关章节", "功能测试报告", "实际功能命名"])

    for match in PATTERNS["range_claim"].finditer(text):
        clause = clause_for(text, match.start(), match.end())
        contains_conditions = bool(re.search(r"CLTC|WLTC|NEDC|工况|测试条件|测试标准", clause, re.I))
        add("range_and_performance", match, "medium", ["AD-8", "AD-11", "AUCL-9"],
            "续航数值须匹配具体车型配置及测试结果。" + ("仍须核对测试报告与适用配置。" if contains_conditions else "当前表述未见清楚的测试工况信息。"),
            REVISION_TEMPLATES["range_and_performance"],
            ["适用车型配置", "检测报告", "测试标准及工况"])

    for match in PATTERNS["price_claim"].finditer(text):
        clause = clause_for(text, match.start(), match.end())
        has_terms = bool(re.search(r"截止|截至|有效期|适用|条件|具体以|详见|限时|起售|起价", clause))
        add("pricing_and_promotion", match, "medium", ["AD-8", "AD-4"],
            "价格/优惠口径应核对车型、地区、有效期和附加条件。" + ("已有部分限定语，仍需核对真实优惠规则。" if has_terms else "未识别到完整的适用限制。"),
            REVISION_TEMPLATES["pricing_and_promotion"],
            ["有效价格表", "活动规则", "适用车型/地区与活动日期"])

    for match in PATTERNS["commitment_claim"].finditer(text):
        add("service_commitment", match, "medium", ["AD-8", "AD-4", "AUCL-9"],
            "终身/永久/免费/保证升级承诺应核对合同权益、适用范围和履行能力。",
            REVISION_TEMPLATES["service_commitment"],
            ["服务条款", "OTA功能规划及正式承诺依据", "权益适用范围"])

    for match in PATTERNS["safety_guarantee"].finditer(text):
        add("safety_guarantee", match, "high", ["AD-4", "AD-28", "AUCL-9"],
            "对车辆安全作绝对性效果保证，存在明显误导风险；不直接作违法认定。",
            REVISION_TEMPLATES["safety_guarantee"],
            ["产品安全测试及统计数据", "主张适用范围"])

    for match in PATTERNS["charging_claim"].finditer(text):
        if match["soc_start"] is not None and int(match["soc_start"]) >= int(match["soc_end"]):
            continue
        add("charging_performance", match, "medium", ["AD-8", "AD-11", "AUCL-9"],
            "补能效率主张需要核对电池容量、SOC区间、温度及充电设施条件，文案不得省略关键限定。",
            REVISION_TEMPLATES["charging_performance"],
            ["适用车型及电池配置", "充电测试报告", "SOC范围及充电桩条件"])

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
