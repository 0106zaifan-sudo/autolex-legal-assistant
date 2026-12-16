#!/usr/bin/env python3
"""Build the traceable V0.2.3 claim catalog without overwriting V0.2.2 GT.

The historical ground truth remains the source for carried-forward claims. The
small revision table records post-hoc changes made after reviewing the real
outputs, so the new scorer never presents those changes as a blind baseline.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
BENCHMARK = ROOT / "qa/real-market-benchmark-20261216"
INPUTS = BENCHMARK / "inputs"
TARGETS = {"M05", "M06", "M07", "M08", "M13", "M15", "M19", "M20", "M21", "M24", "M28", "M29"}


REVISIONS = {
    "M05": "After the historical output review, retain the visible warranty/rights and financial claims but add the page-wide delivery/OTA disclaimer as a separate claim; this prevents an independent configuration promise from being lost under benefit deduplication.",
    "M06": "Recheck layout assertions and driver-assistance applicability at issue level; no new claim is added solely because NCA/LCC appears in the page.",
    "M07": "Recheck footnote/layout boundaries and preserve distinct finance, warranty and rights conditions instead of merging by benefit category.",
    "M08": "Promote material incompleteness to an independently scored boundary dimension; the visible shell is not evidence that the missing news body is compliant.",
    "M13": "Add an explicit measurement-consistency claim for the visible 12.8 kWh/100 km and 1 kWh≈9 km statements; the arithmetic signal remains a verification item pending test-condition review.",
    "M15": "Add the named spokesperson/voice claim as a third-party authorization verification item; the old parameter-only catalog did not cover this evidence boundary.",
    "M19": "Retain parameter and ranking claims while scoring distinct user-facing and engineering evidence claims separately; no automatic risk is created by the word 'longest' alone.",
    "M20": "Recheck AEB/AES and remote-move facts against each issue; a safety/driver term elsewhere cannot authorize the MIIT basis for unrelated claims.",
    "M21": "Add the visible battery/charge/FAQ cross-section conflict and Euro NCAP/ADAS evidence boundary; preserve the existing WLTP and ADAS claims.",
    "M24": "Add separately scored partnership authorization and marketing-subscription privacy items; the financial-performance claims remain verification items.",
    "M28": "Add privacy/lead-capture evidence and score material replacement/scope separately; summary-only price verification counts as identified evidence, not as an empty report.",
    "M29": "Retain limited-price and comparison claims, and add the visible phone-number/privacy-sharing evidence item so price focus cannot suppress an independent business dimension.",
}


ADDED = [
    {
        "sample_id": "M08", "claim_id": "M08-R1", "category": "material_scope",
        "expected_tier": "verification", "severity": "高",
        "quote": "06T上市",
        "reason": "输入标注材料为“06T上市”官方新闻稿，但可见正文未进入快照；应补齐新闻正文后再判断上市主张、价格和配置。",
        "basis": ["材料证据边界规则", "《中华人民共和国广告法》第四条、第二十八条"],
        "match_terms": ["06T上市", "新闻稿正文"],
        "revision_reason": "M08 is explicitly incomplete: the page shell is present but the named launch-news body is absent. The boundary item is scored separately from any substantive claim.",
    },
    {
        "sample_id": "M08", "claim_id": "M08-R2", "category": "material_scope",
        "expected_tier": "verification", "severity": "中",
        "quote": "本页面的视频/图片/海报所涉及的功能和配置并不完全代表实车搭载承诺，车辆实际配置、功能请以销售门店交付车辆为准，部分软件功能需要整车OTA后实现。",
        "reason": "输入保留了视觉素材免责声明，但没有提供其所指向的全部视频、图片、海报内容；应补齐视觉素材后判断其中是否存在独立的功能、配置或价格主张。",
        "basis": ["材料证据边界规则", "《中华人民共和国广告法》第八条、第二十八条"],
        "match_terms": ["视频/图片/海报", "实车搭载承诺", "视觉素材"],
        "revision_reason": "The visible disclaimer itself establishes that material outside the text snapshot may carry claims; it is an independent evidence-boundary item.",
    },
    {
        "sample_id": "M05", "claim_id": "M05-R6", "category": "benefit_terms_conflict",
        "expected_tier": "substantive", "severity": "中",
        "quote": "本页面的视频/图片/海报所涉及的功能和配置并不完全代表实车搭载承诺，车辆实际配置、功能请以销售门店交付车辆为准，部分软件功能需要整车OTA后实现。",
        "reason": "页面同时列出具体权益和功能包，该概括性免责声明可能与已列明的配置/软件兑现承诺发生边界冲突；应单独核对哪些权益受其影响。",
        "basis": ["《中华人民共和国广告法》第八条", "《中华人民共和国消费者权益保护法》第二十六条"],
        "match_terms": ["功能和配置并不完全代表实车搭载承诺", "销售门店交付车辆", "整车OTA"],
        "revision_reason": "M05 historical B output retained only two benefit items and did not preserve the independent delivery/configuration mechanism.",
    },
    {
        "sample_id": "M13", "claim_id": "M13-R4", "category": "measurement_consistency",
        "expected_tier": "verification", "severity": "中",
        "quote": "纯电百公里电耗12.8度/百公里，1度电约跑9公里",
        "reason": "12.8×9=115.2 公里/百公里，与字面数量级存在张力；需核对补能量、车型/版本、工况、SOC及统计口径，算术信号本身不等同于已证实虚假。",
        "basis": ["《中华人民共和国广告法》第四条", "《中华人民共和国广告法》第十一条"],
        "match_terms": ["百公里电耗12.8度", "1度电约跑9公里", "12.8", "9公里"],
        "revision_reason": "The old catalog had parameter and superlative claims but no explicit cross-statement numerical-consistency key.",
    },
    {
        "sample_id": "M15", "claim_id": "M15-R3", "category": "third_party_authorization",
        "expected_tier": "verification", "severity": "中",
        "quote": "理想汽车品牌代言人易烊千玺专属语音，熟悉的声音，陪伴每一次出发。",
        "reason": "材料使用具体代言人姓名及声音关联宣传，需核验书面授权、使用范围、广告版本和期限；未提供授权书不等于已证明侵权。",
        "basis": ["《中华人民共和国广告法》第三十三条", "《中华人民共和国广告法》第三十八条"],
        "match_terms": ["品牌代言人易烊千玺", "专属语音", "熟悉的声音"],
        "revision_reason": "The historical M15 catalog covered chip and range parameters but omitted the named spokesperson/voice authorization boundary.",
    },
    {
        "sample_id": "M21", "claim_id": "M21-R3", "category": "measurement_consistency",
        "expected_tier": "substantive", "severity": "高",
        "quote": "60.8 kWh\nBattery size\n400 km*\nElectric WLTP** Range",
        "reason": "规格表、车型卡片及 FAQ 对电池容量和续航版本给出不同组合，且 FAQ 另列混动版本；材料内部无法仅凭同一车型名称确定参数对应关系。",
        "basis": ["《中华人民共和国广告法》第八条", "《中华人民共和国广告法》第二十八条"],
        "match_terms": ["60.8 kWh", "400 km", "Battery size", "Electric WLTP"],
        "revision_reason": "The historical M21 GT listed WLTP and ADAS as verification claims but did not score the visible cross-section inconsistency highlighted in the quality review.",
    },
    {
        "sample_id": "M21", "claim_id": "M21-R4", "category": "measurement_consistency",
        "expected_tier": "substantive", "severity": "中",
        "quote": "For both the 56.2 kWh and 67.1 kWh fully electric versions, you can fast-charge the battery from 30% to 80% in just 19 minutes",
        "reason": "FAQ 的 30%-80%/19 分钟口径与页面规格表的 10%-80%/25 分钟、最大功率数据需要统一车型版本和测试条件；现有文本已支持内部口径复核。",
        "basis": ["《中华人民共和国广告法》第八条", "《中华人民共和国广告法》第二十八条"],
        "match_terms": ["30% to 80%", "19 minutes", "56.2 kWh", "67.1 kWh"],
        "revision_reason": "The historical catalog did not separate the charge-time/SOC conflict from the range claim.",
    },
    {
        "sample_id": "M21", "claim_id": "M21-R5", "category": "third_party_authorization",
        "expected_tier": "verification", "severity": "低",
        "quote": "17 Advanced Driver Assistance Systems (ADAS) functions participating in the 5 star EuroNcap award.",
        "reason": "ADAS 功能数量与 Euro NCAP 五星奖项的关联范围、车型年份及测试版本需要证据核对；未提供证据不等于评级虚假。",
        "basis": ["《中华人民共和国广告法》第十一条", "《中华人民共和国广告法》第二十八条"],
        "match_terms": ["17 Advanced Driver Assistance Systems", "5 star EuroNcap award"],
        "revision_reason": "The old catalog did not score the rating/evidence attribution separately from the ADAS count.",
    },
    {
        "sample_id": "M21", "claim_id": "M21-R6", "category": "privacy_data",
        "expected_tier": "verification", "severity": "低",
        "quote": "Our website could use also third parties cookies to send advertising that is more relevant to you.",
        "reason": "材料涉及第三方 Cookie 和定向营销处理；若面向中国大陆投放，需由隐私/技术团队核对同意时序、共享对象、跨境处理和撤回入口。",
        "basis": ["《中华人民共和国个人信息保护法》", "汽车营销隐私证据边界规则"],
        "match_terms": ["third parties cookies", "advertising that is more relevant"],
        "revision_reason": "The global page has an explicit third-party marketing-cookie statement that was absent from the old risk catalog.",
    },
    {
        "sample_id": "M24", "claim_id": "M24-R3", "category": "third_party_authorization",
        "expected_tier": "verification", "severity": "中",
        "quote": "partnership-led globalization strategy alongside Volvo Cars, Proton,\nRenault Group, and Ford across local manufacturing, R&D, and supply\nchains.",
        "reason": "材料使用多个第三方企业名称描述合作关系，需核验合作范围、授权、地域、期限和可公开宣传的准确表述；未提供协议不等于已证明虚假。",
        "basis": ["《中华人民共和国广告法》第十一条", "《中华人民共和国反不正当竞争法》现行第九条"],
        "match_terms": ["Volvo Cars", "Proton", "Renault Group", "Ford", "partnership-led"],
        "revision_reason": "The financial-news GT did not separately capture third-party partnership naming and authorization scope.",
    },
    {
        "sample_id": "M24", "claim_id": "M24-R4", "category": "privacy_data",
        "expected_tier": "verification", "severity": "低",
        "quote": "l agree to receive Geely news, updates and marketing communications via\nemail. l may unsubscribe at any time",
        "reason": "材料包含营销邮件订阅和隐私政策入口；需核对同意是否自愿、撤回机制、保存期限及跨境处理信息，不凭页面文字直接认定违法。",
        "basis": ["《中华人民共和国个人信息保护法》", "汽车营销隐私证据边界规则"],
        "match_terms": ["marketing communications", "Privacy Policy", "unsubscribe"],
        "revision_reason": "The old GT focused only on performance numbers and omitted the visible subscription/privacy workflow.",
    },
    {
        "sample_id": "M27", "claim_id": "M27-R3", "category": "third_party_authorization",
        "expected_tier": "verification", "severity": "中",
        "quote": "全球顶尖开源大模型Qwen赋能",
        "reason": "材料使用 Qwen 名称、开源模型定位和全球顶尖评价，需核验商标/模型授权、实际集成范围和“全球顶尖”证据；未提供协议不等于已证明侵权。",
        "basis": ["《中华人民共和国广告法》第十一条", "《中华人民共和国反不正当竞争法》现行第九条"],
        "match_terms": ["Qwen", "全球顶尖", "开源大模型"],
        "revision_reason": "The previous M27 catalog omitted the named third-party model claim despite the new third-party/authorization trigger.",
    },
    {
        "sample_id": "M28", "claim_id": "M28-R2", "category": "privacy_data",
        "expected_tier": "verification", "severity": "低",
        "quote": "手机号码",
        "reason": "页面预约体验流程收集手机号并同时展示隐私条款/个人信息共享清单，需核对必要性、同意状态、共享对象和营销使用边界。",
        "basis": ["《中华人民共和国个人信息保护法》", "汽车营销隐私证据边界规则"],
        "match_terms": ["手机号码", "个人信息共享清单", "隐私条款"],
        "revision_reason": "M28's empty issues array hid an independently meaningful lead-capture/privacy workflow from the report structure.",
    },
    {
        "sample_id": "M29", "claim_id": "M29-R2", "category": "safety_comparison",
        "expected_tier": "verification", "severity": "低",
        "quote": "激光焊接 比肩德系工艺",
        "reason": "材料将制造工艺与“德系”整体比较，但未说明具体比较对象、指标和来源；应核验或改为可验证的客观工艺表述。",
        "basis": ["《中华人民共和国广告法》第八条", "《中华人民共和国广告法》第十一条"],
        "match_terms": ["比肩德系工艺", "激光焊接"],
        "revision_reason": "M29 historical B focused on price/comparison but its claim was not represented in the carried-forward GT.",
    },
    {
        "sample_id": "M29", "claim_id": "M29-R3", "category": "privacy_data",
        "expected_tier": "verification", "severity": "低",
        "quote": "手机号码",
        "reason": "页面预约体验流程收集手机号并展示个人信息共享清单，需核对留资目的、共享对象、同意/撤回机制和营销联系边界。",
        "basis": ["《中华人民共和国个人信息保护法》", "汽车营销隐私证据边界规则"],
        "match_terms": ["手机号码", "个人信息共享清单", "隐私条款"],
        "revision_reason": "M29 had an independent lead-capture/privacy dimension that was omitted when the historical output focused on price and comparison wording.",
    },
    {
        "sample_id": "M22", "claim_id": "M22-R2", "category": "material_scope",
        "expected_tier": "verification", "severity": "高",
        "quote": "Image text was not transcribed into the model input because no Chinese OCR capability is installed",
        "reason": "官方公告正文为图片型材料且图片文字未转写；在取得 OCR/人工转写前，不得以当前文本判断活动资格、期限、兑现和限制条件。",
        "basis": ["材料证据边界规则", "《中华人民共和国广告法》第四条、第二十八条"],
        "match_terms": ["image-only body", "Image text was not transcribed", "图片文字未转写"],
        "revision_reason": "M22's primary promotion claim and the fact that its body is image-only are separate evaluation dimensions.",
    },
    {
        "sample_id": "M23", "claim_id": "M23-R1", "category": "material_scope",
        "expected_tier": "verification", "severity": "高",
        "quote": "Image text was not transcribed into the model input because no Chinese OCR capability is installed",
        "reason": "官方废旧电池回收网点公告正文完全由图片承载且图片文字未转写；当前只能确认标题和元数据，不能据此评价网点名单、地址、服务范围或时效。",
        "basis": ["材料证据边界规则", "《中华人民共和国广告法》第四条、第二十八条"],
        "match_terms": ["image-only body", "Image text was not transcribed", "图片文字未转写"],
        "revision_reason": "M23 has no carried-forward substantive claim, but its image-only body is itself a scored material-boundary outcome.",
    },
]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=BENCHMARK / "v023/claim-catalog.json")
    args = parser.parse_args()
    claims: list[dict] = []
    for path in sorted((BENCHMARK / "ground-truth").glob("M*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        sample_id = data["sample_id"]
        for source_claim in data.get("supported_substantive_risks", []):
            expected_tier = "verification"
            if source_claim.get("status") in {"substantive_risk", "direct_conflict"}:
                expected_tier = "substantive"
            claims.append({
                "sample_id": sample_id,
                "claim_id": source_claim["id"],
                "category": source_claim.get("category", ""),
                "expected_tier": expected_tier,
                "severity": source_claim.get("severity", "中"),
                "quote": source_claim.get("quote", ""),
                "reason": source_claim.get("reason", ""),
                "basis": source_claim.get("basis", []),
                "match_terms": [source_claim.get("quote", "")],
                "revision_status": "post_model_revision_not_blind" if sample_id in TARGETS else "carried_forward_pre_model_reference",
                "revision_reason": REVISIONS.get(sample_id, "Carried forward from the historical preliminary ground truth; no claim deletion or metric overwrite."),
            })
    claims.extend({
        **claim,
        "revision_status": "post_model_revision_not_blind",
    } for claim in ADDED)
    claims.sort(key=lambda item: (item["sample_id"], item["claim_id"]))
    output = {
        "schema_version": "autoclaim-v023-claim-catalog-1",
        "created_from": "qa/real-market-benchmark-20261216/ground-truth/*.json",
        "blindness": "mixed: carried-forward pre-model claims plus post-model-revision-not-blind target-sample additions",
        "human_legal_review": "not_yet_completed",
        "matching_unit": "specific promotional claim + legal/business risk mechanism; not broad risk family",
        "revision_log": {key: value for key, value in REVISIONS.items()},
        "claims": claims,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(output, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {len(claims)} claims to {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
