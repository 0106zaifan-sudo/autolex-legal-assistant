#!/usr/bin/env python3
"""Offline knowledge selection and R1-compatible prompt assembly. No network/API."""
from __future__ import annotations
import argparse
import hashlib
import json
import re
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT.parent / "autoclaim-auto-review-v023-stability-r1"
REVIEWED_ON = date(2026, 12, 19)
# This candidate shares 2025/2026 R1 rules; deliberately do not offer older historical legal opinions.
MIN_REVIEW_DATE = date(2026, 2, 12)
RULES = {
    "driving": r"辅助驾驶|组合驾驶辅助|自动驾驶|智能驾驶|领航|泊车辅助|自动泊车|自动跟车|车道保持|自动变道|(?<![A-Za-z0-9])(?:NOA|NCA|LCC|ACC|AEB|AES|L[234]|OTA)(?![A-Za-z0-9])|软件在线升级|软件升级|autonomous driving|driving assistance|driver assistance",
    "technical": r"续[航驶]|电耗|油耗|能耗|百公里|充电|补能|(?<![A-Za-z0-9])SOC(?![A-Za-z0-9])|功率|加速|碰撞|制动|刹车|安全|测试|工况|CLTC|WLTP|NEDC|kWh|\bkW\b|battery|range|charging|consumption|crash|test report",
    "battery": r"电池|蓄电池|热失控|不起火|自燃|电芯|battery|cell",
    "finance": r"价格|起售价|车价|售价|指导价|促销|优惠|折扣|补贴|置换|定[金款]|现金|金融|贷款|首付|月供|费率|利率|[0０零]\s*[息利]|保险|返现|团购|购置税|分期|贴息|手续费|服务费|price|financ|loan|discount|deposit|APR",
    "loan": r"贷款|金融|首付|月供|年化|费率|利率|[0０零]\s*[息利]|分期|贴息|还款|融资|贷[款息]|financ|loan|APR",
    "promotion": r"抽奖|有奖|中奖|奖品|赠送|免费|优惠|促销|权益|礼[券包]|积分|名额|限时|购车礼|giveaway|promotion",
    "warranty": r"质保|三包|保养|保修|售后|终身|延保|维保|维修|兜底|赔付|换新|退换|保值回购|warranty|maintenance|guarantee",
    "privacy": r"手机号(?:码)?|联系电话|联系方式|留资|试驾|预约|表单|个人信息|隐私|同意|用户协议|SDK|Cookie|cookies|privac|personal data|phone number|test drive|注册|营销外呼|人脸|声纹|生物识别|车辆定位|实时定位|位置数据|位置权限|行踪|车外摄像|车内摄像|智能座舱|车载语音|DMS|OMS|数据出境|车机数据|驾驶数据|车辆数据|事故记录",
    "car_data": r"人脸|声纹|生物识别|车辆定位|实时定位|位置数据|位置权限|行踪|车外摄像|车内摄像|智能座舱|车载语音|DMS|OMS|数据出境|车机数据|驾驶数据|车辆数据|事故记录|车外视频|车内视频|车内录音",
    "comparison": r"排名|首创|首发|首款|首个|首次|行业第[一1]|全国第[一1]|全球第[一1]|销量|领先|顶尖|(?:行业|全球|同级|全网)?(?:唯一|最高|最佳|最先进|最安全)|冠军|对比|比肩|竞品|引证|统计|检测报告|测试数据|\bTOP\s*\d|\bNO\.?\s*1\b|leading|world.first|ranking|sales|comparison",
    "ip": r"商标|专利|注册标记|®|联名|授权|合作|供应商|代言|肖像|声音|开源|芯片|Qwen|model name|licen[cs]|patent|trademark|endorse",
    "internet": r"https?://|官网|网站|网页|小程序|公众号|抖音|直播|测评|短视频|App\b|互联网|落地页|视频|页面|二维码|website|livestream",
    "material": r"图片|视频|正文|OCR|动态|截图|脚注|小字|字号|海报|材料缺失|未识别|未抓取|附件|image.only|screenshot|fetch",
}
CARDS = {
    "driving":"27-智能驾驶与OTA.md",
    "technical":"28-技术参数与测试证据.md",
    "finance":"29-汽车金融与价格.md",
    "warranty":"30-汽车三包与售后权益.md",
    "privacy":"31-留资隐私与汽车数据.md",
    "comparison":"32-比较引证与执法案例.md",
}
BASE_ALWAYS = [
    "00-广告定性.md","01-广告形式合规.md","02-政治与公共价值.md",
    "03-虚假与误导.md","04-绝对化用语.md","05-格式条款与消费者权益.md",
    "06-不正当竞争.md","21-汽车营销专项.md",
    "22-汽车广告审查去重与输出.md","23-跨模型输出适配.md",
]
# These are retrieval hints, not a substantive risk finder.
def selected_modules(source: str) -> tuple[list[str], dict[str, str]]:
    matches={}
    for name, pattern in RULES.items():
        m=re.search(pattern, source, re.I)
        if m: matches[name]=m.group(0)
    selected=set(matches)
    selected.add("core")
    if "battery" in selected: selected.add("technical")
    if "loan" in selected or "promotion" in selected: selected.add("finance")
    if "car_data" in selected: selected.add("privacy")
    if "ip" in selected: selected.add("comparison")
    return ["core"]+[name for name in RULES if name in selected], matches

def verify_base() -> None:
    data=json.loads((ROOT/"base-lock.json").read_text(encoding="utf-8"))
    for name, expected in data["sha256"].items():
        path=BASE/name
        if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest()!=expected:
            raise ValueError(f"Frozen R1 dependency missing or changed: {name}")

def registry() -> dict:
    return json.loads((ROOT/"references/source-registry.json").read_text(encoding="utf-8"))

def source_rows(as_of: date, modules: list[str]) -> tuple[list[dict],list[dict]]:
    chosen=[]; excluded=[]
    for row in registry()["sources"]:
        if not set(modules).intersection(row["modules"]):
            continue
        start=date.fromisoformat(row["available_from"])
        end=date.fromisoformat(row["valid_until_exclusive"]) if row["valid_until_exclusive"] else None
        reason="not_yet_available" if as_of<start else "retired" if end and as_of>=end else None
        if row["verification"] == "official_index_excerpt":
            reason = "full_page_pending_review"
        if reason:
            excluded.append({"id":row["id"],"reason":reason})
        else:
            chosen.append(row)
    return chosen,excluded

def base_references(modules: list[str]) -> list[str]:
    names=list(BASE_ALWAYS)
    if "promotion" in modules or "finance" in modules:
        names.append("14-促销有奖销售.md")
    if "internet" in modules or "privacy" in modules:
        names.append("15-互联网广告.md")
    if "ip" in modules:
        names += ["16-代言与推荐.md","17-商标与专利.md","24-第三方合作授权与代言.md"]
    if "internet" in modules:
        names.append("20-广告行为与管理责任.md")
    if "finance" in modules or "privacy" in modules or "warranty" in modules:
        names.append("25-金融权益与隐私.md")
    if "material" in modules or "technical" in modules:
        names.append("26-证据边界与材料完整性.md")
    return list(dict.fromkeys(names))

def runtime_text(path: Path) -> str:
    text=path.read_text(encoding="utf-8")
    # Pin checks ensure exact inherited strings; corrections are applied in memory only.
    fixes={
        "PROMPT_RUNTIME.md":[("《广告法》第四条、第八条、第九条、第二十六/二十八条","《广告法》第四条、第八条、第九条、第二十八条；格式条款另依《消费者权益保护法》第二十六条和《民法典》相关条款")],
        "05-格式条款与消费者权益.md":[("免除或减轻经营者责任","不公平、不合理地免除或减轻经营者责任")],
        "17-商标与专利.md":[("注册商标标明\"注册商标\"或注册标记","注册商标可以标明注册商标或注册标记；未标记本身不构成违反一般义务"),("未使用与他人注册商标相同或近似的商标","核对是否未经授权、超范围使用他人商标并满足具体侵权构成")],
        "26-证据边界与材料完整性.md":[("只有在材料内部已经显示互相矛盾、能力等级超出或无条件结果保证时，才列实质风险","材料已显示内部矛盾、能力边界问题、无条件保证或其他有直接事实支持的明确表述缺陷时，可列实质风险")],
    }
    for old,new in fixes.get(path.name,[]):
        if old not in text:
            raise ValueError(f"Expected correction target missing: {path.name}")
        text=text.replace(old,new)
    return text

def reference_excerpt(name: str, modules: list[str]) -> tuple[str, list[str]]:
    """Load exact sections and log them; full immutable references remain available for audit."""
    content=runtime_text(BASE/"references"/name)
    if name not in {"21-汽车营销专项.md", "22-汽车广告审查去重与输出.md"}:
        return content, ["full"]
    sections=re.split(r"(?m)(?=^## )",content)
    selected=[]
    if name.startswith("21-"):
        if "driving" in modules:
            selected.append("## 一、组合驾驶辅助功能")
        if "finance" in modules or "warranty" in modules:
            selected.append("## 二、汽车价格及促销")
        if "technical" in modules or "warranty" in modules:
            selected.append("## 三、汽车性能、充电和权益承诺")
        # Stage 4/5's duplicated output and gates are provided by CORE, the new cards and R1 reference 23.
    else:
        selected=["## 合并原则","## 审核优先级校准（不改变原版风险识别）","## 法源引注精度"]
        # R1 reference 23 is the complete version-specific output contract.
    actual=[part for part in sections if part.startswith(tuple(title+"\n" for title in selected))]
    found=[part.splitlines()[0] for part in actual]
    if set(found)!=set(selected):
        raise ValueError(f"Frozen section missing: {name}: {selected} vs {found}")
    prefix=sections[0]
    return prefix+"\n".join(actual),found

def source_capsule(row: dict) -> str:
    return f'{row["id"]} | {row["title"]}（{row["version"]}，{row["kind"]}，{row["verification"]}） | {row["scope"]} | {row["official_url"]}'

def build(source: str, as_of: date, *, check_base: bool=True) -> dict:
    if not source.strip(): raise ValueError("Empty review input")
    if as_of<MIN_REVIEW_DATE: raise ValueError("Date predates supported candidate rules; use separately verified historical law")
    if check_base: verify_base()
    modules,matches=selected_modules(source)
    eligible,excluded=source_rows(as_of,modules)
    ref_names=base_references(modules)
    card_names=[card for module,card in CARDS.items() if module in modules]
    active=[r for r in eligible if r["kind"]!="官方历史案例"]
    cases=[r for r in eligible if r["kind"]=="官方历史案例"]
    parts=[
        "你是中国大陆汽车企业内部法务。知识候选版 0.2.4-knowledge；沿用冻结 R1 JSON 协议。只依据待审输入，不读取其他文件、互联网或历史评测答案。",
        (ROOT/"CORE.md").read_text(encoding="utf-8"),
        f"审查日期 {as_of.isoformat()}；官方来源核验日 {REVIEWED_ON.isoformat()}。"
        + ("此日期晚于核验日，仅作已知公布日期推演，正式使用需重新核验。" if as_of>REVIEWED_ON else ""),
        "以下为本次可选法源，不是自动引用依据。继承规则或卡片里的名称仅为检索线索：不得将未列入此处的版本当作审查日有效依据。元数据来源仅用于核对标准名称、版本和适用性，不能编造正文或作处罚依据。\n"+"\n".join(source_capsule(r) for r in active),
    ]
    if excluded:
        parts.append("按日排除法源 ID（禁止作为当前依据）："+"、".join(f'{r["id"]}:{r["reason"]}' for r in excluded))
    if cases:
        parts.append("公开历史案例提示（仅用于理解审查方法，不能作为本次法律依据或事实；不复制处罚结论）：\n"+"\n".join(source_capsule(r) for r in cases))
    slices={}
    for name in ref_names:
        excerpt,headings=reference_excerpt(name,modules)
        slices[name]=headings
        parts.append(f"--- R1 references/{name} ---\n"+excerpt)
    for name in card_names:
        parts.append(f"--- V0.2.4 references/{name} ---\n"+(ROOT/"references"/name).read_text(encoding="utf-8"))
    parts.append("最高优先级：遵循本层事实及日期规则，七维复核和三级风险输出，使用本次原文逐字引用，保持 R1 JSON 协议 version=0.2.3-stability-r1；不生成 ID、issues、numeric_checks，也不以关键词直接判定违法。")
    system="\n\n".join(parts)
    user=("请审核下列材料，仅输出 R1 紧凑 JSON，区分风险、核验项与代表性正常表述。"
          "只据输入事实处理，审查范围缺失须说明。\n--- BEGIN MATERIAL ---\n"+source+"\n--- END MATERIAL ---")
    return {"knowledge_version":"0.2.4-knowledge","output_protocol":"0.2.3-stability-r1",
            "as_of":as_of.isoformat(),"registry_reviewed_on":REVIEWED_ON.isoformat(),
            "input_sha256":hashlib.sha256(source.encode()).hexdigest(),
            "base_sha_verified":check_base,
            "retrieval":{"modules":modules,"matched_terms":matches,"inherited_references":ref_names,"inherited_reference_sections":slices,"knowledge_cards":card_names,
                         "source_ids":[r["id"] for r in active],"case_ids":[r["id"] for r in cases],
                         "excluded":excluded,"note":"Keyword retrieval only; not a legal result or guarantee of coverage."},
            "system_chars":len(system),"system_utf8_bytes":len(system.encode()),
            "request_preview":{"model":"qwen4-max","messages":[{"role":"system","content":system},{"role":"user","content":user}],
                               "temperature":0.2,"top_p":0.9,"max_tokens":8000,"stream":False,"enable_thinking":False},
            "live_model_calls":0}

def main() -> None:
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("input",type=Path);ap.add_argument("--as-of",required=True,type=date.fromisoformat)
    ap.add_argument("--output",type=Path)
    args=ap.parse_args()
    result=build(args.input.read_text(encoding="utf-8"),args.as_of)
    payload=json.dumps(result,ensure_ascii=False,indent=2)+"\n"
    if args.output:
        with args.output.open("x",encoding="utf-8") as f: f.write(payload)
    else: print(payload,end="")
if __name__=="__main__": main()
