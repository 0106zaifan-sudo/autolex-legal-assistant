"""Cross-document checks grounded in exact primary and supporting passages.

Outputs only scoped discrepancies, not proof of falsity or authorization to publish.
Raw supporting content is used transiently and never sent to a language model.
"""
from __future__ import annotations

import re

from attachments import _pages
from review import SOURCES

# Model identifiers must match on BOTH the advertisement and the attachment.
# Generic words such as CLTC and L2 are not vehicle identities.
_MODEL = re.compile(r"(?<![A-Za-z0-9])([A-Za-z]{1,4}[\s-]?\d{1,4}[A-Za-z]?)(?![A-Za-z0-9])", re.I)
_DRIVER_DENIAL = re.compile(
    r"无需\s*(?:驾驶员|驾驶人|人工)?\s*接管|不需要\s*(?:驾驶员|驾驶人|人工)\s*接管"
    r"|全(?:自动)?驾驶|无人驾驶|不用(?:看路|接管)"
)
_DRIVER_DUTY = re.compile(
    r"驾驶员.{0,44}(?:仍承担|持续观察|准备接管|及时接管|必要时.{0,6}接管)"
    r"|(?:需|须|应|必要时).{0,15}驾驶员.{0,22}接管"
)
_FINANCING = re.compile(r"金融(?:分期|方案)?|指定.{0,8}分期|贷款|按揭|分期方案")
_CHARGE_RIGHTS = re.compile(r"免费充电权益|充电权益|免费充电")
_RIGHTS_LIMIT = re.compile(r"首任|首任非营运|每年.{0,20}度|权益期限|有效期.{0,20}(?:年|月)")
_DURATION = re.compile(r"(?:期限|有效期|自.{0,15}起).{0,28}\d+\s*年")
_AMOUNT = re.compile(r"(?<![\d.])(\d+(?:\.\d+)?)\s*(万元|万|元)(?![\d.])")
_MODEL_EXCLUDE = re.compile(r"^L[0-5]$|^V\d+$|^G\d{3,}$", re.I)

def model_ids(text: str) -> set[str]:
    return {
        code.replace(" ", "").replace("-", "").upper()
        for code in _MODEL.findall(text or "")
        if not _MODEL_EXCLUDE.fullmatch(code.strip())
    }

def _paragraphs(content: bytes, filename: str):
    try:
        for page, text in _pages(content, "." + filename.rsplit(".", 1)[-1].lower()):
            lines = [(i, line.strip()) for i, line in enumerate(text.splitlines(), 1) if line.strip()]
            yield page, text, lines
    except (UnicodeError, ValueError, RuntimeError, RecursionError, ImportError):
        return

def _excerpt(lines, expression, *, near=None):
    for line_index, (_, line) in enumerate(lines):
        if expression.search(line) and (near is None or near(lines, line_index)):
            return lines[line_index][0], line[:180]
    return None

def _nearby(lines, index, radius=2):
    return " ".join(line for _, line in lines[max(index-radius, 0):index+radius+1])

def _same_price(line, target):
    for number, unit in _AMOUNT.findall(line):
        amount = float(number) * (10000 if unit in ("万", "万元") else 1)
        if abs(amount - target) < .01:
            return True
    return False

def _make_issue(kind, reason, doc, page, line, excerpt, laws):
    return {
        "type": "reference_discrepancy",
        "category": kind,
        "reason": reason,
        "action": "核对相关附件的产品及适用条件，确认两段表述能否适用于同一宣传对象。",
        "legal_basis_ids": list(laws),
        "reference": {
            "source_id": doc["id"], "filename": doc["filename"],
            "page": page, "line": line, "quote": excerpt,
        },
    }

def cross_reference(findings, main_text, attachment_files, extracted):
    """Return source-grounded candidate discrepancies for each finding ID.

    Each report item is linked to an exact supporting document page/line.
    If a model identity cannot be corroborated, skip the proposed mismatch.
    """
    main_models = model_ids(main_text)
    if not main_models or not attachment_files:
        return {}
    result = {}
    for doc, (role, filename, content) in zip(
        extracted["attachments"], attachment_files, strict=True
    ):
        for page, text, lines in _paragraphs(content, filename):
            if not lines or not main_models.intersection(model_ids(text)):
                continue
            for finding in findings:
                category = finding["category"]
                quote = finding["quote"]
                issue = None

                if category == "range_and_performance":
                    metric = finding.get("metric", {})
                    if metric.get("kind") != "range_km" or not metric.get("standard"):
                        continue
                    for fact in extracted["extracted_facts"]:
                        if (fact.get("source_id") != doc["id"] or fact.get("kind") != "range_km"
                            or (fact.get("source_location") or {}).get("page") != page
                            or str(fact.get("standard", "")).upper() != str(metric["standard"]).upper()
                            or abs(fact["value"] - metric["value"]) < 1e-5):
                            continue
                        if (fact.get("product_model")
                            and not main_models.intersection(model_ids(fact["product_model"]))):
                            continue
                        # If the configuration is unknown, this is a comparison
                        # lead, not an established numeric factual conflict.
                        if finding.get("fact_check", {}).get("status") == "numeric_conflict_pending_human_review":
                            continue
                        location = fact.get("source_location", {})
                        excerpt = location.get("quote", "")
                        if not excerpt:
                            continue
                        scope = fact.get("product_model") or "相同型号"
                        reason = (
                            f"宣传称{quote}；《{filename}》第{page or 1}页记载"
                            f"“{excerpt}”（适用范围：{scope}）。"
                            f"两处数值不同，需确认宣传车辆与该技术资料是否属于同一配置。"
                        )
                        issue = _make_issue("range_and_performance", reason, doc, page,
                                            location.get("line"), excerpt, ("AD-8",))
                        break

                elif category == "driving_automation" and _DRIVER_DENIAL.search(quote):
                    if not re.search(r"L\s*2|组合驾驶辅助|驾驶辅助", text, re.I):
                        continue
                    driver = _excerpt(lines, _DRIVER_DUTY)
                    if driver:
                        line, excerpt = driver
                        reason = (
                            f"宣传表述“{quote}”与《{filename}》第{page or 1}页"
                            f"“{excerpt}”对驾驶员接管责任的描述存在差异，"
                            "应核对产品功能等级与使用边界。"
                        )
                        issue = _make_issue(category, reason, doc, page, line, excerpt,
                                            ("MIIT-2025", "AD-8"))

                elif category == "pricing_and_promotion":
                    metric = finding.get("metric", {})
                    if metric.get("kind") != "price_yuan":
                        continue
                    if _FINANCING.search(main_text[max(0, finding["span"]["start"]-70):
                                                      finding["span"]["end"]+100]):
                        continue
                    for index, (line, excerpt) in enumerate(lines):
                        if not _same_price(excerpt, metric["value"]):
                            continue
                        if not _FINANCING.search(_nearby(lines, index, 2)):
                            continue
                        reason = (
                            f"宣传价格“{quote}”未展示《{filename}》第{page or 1}页"
                            f"“{excerpt}”所关联的金融或分期适用条件，"
                            "需核对活动方案及宣传中的价格适用范围。"
                        )
                        issue = _make_issue(category, reason, doc, page, line, excerpt,
                                            ("AD-8", "AD-4"))
                        break

                elif category == "service_commitment" and "终身" in quote:
                    start, end = finding["span"]["start"], finding["span"]["end"]
                    if "充电" not in main_text[max(0, start-20):end+16]:
                        continue
                    if not _CHARGE_RIGHTS.search(text) or not _RIGHTS_LIMIT.search(text):
                        continue
                    # A right may be subject to multiple distinct conditions.
                    lines_with_limit = [
                        (line, content) for line, content in lines
                        if _RIGHTS_LIMIT.search(content)
                    ]
                    duration = next(((i, x) for i, x in lines_with_limit if _DURATION.search(x)), None)
                    if not duration:
                        continue
                    line, excerpt = duration
                    secondary = next((x for _, x in lines_with_limit if "首任" in x or "每年" in x), "")
                    details = f"；另记载“{secondary}”" if secondary else ""
                    reason = (
                        f"宣传“{quote}”与《{filename}》第{page or 1}页"
                        f"“{excerpt}”的权益期限不同{details}，"
                        "需要核对实际适用用户、有效期及充电额度。"
                    )
                    issue = _make_issue(category, reason, doc, page, line, excerpt,
                                        ("AD-8", "AD-4"))

                if issue:
                    result.setdefault(finding["id"], []).append(issue)
    return result


def attach_reference_checks(findings, references):
    """Augment assessed claims without converting discrepancies into violations."""
    summary = []
    for finding in findings:
        checks = references.get(finding["id"], [])
        if not checks:
            continue
        previous = finding["issues"]
        issue_categories = set()
        card_issues = []
        for check in checks:
            if check["category"] not in issue_categories:
                card_issues.append(check)
                issue_categories.add(check["category"])
            ref = check["reference"]
            finding["evidence_relations"].append({
                "source_id": ref["source_id"],
                "status": "scope_or_terms_discrepancy_pending_review",
                "basis": "verbatim_reference_excerpt",
                "filename": ref["filename"],
                "source_location": {"page": ref["page"], "line": ref["line"], "quote": ref["quote"]},
                "reference_excerpt": ref["quote"],
            })
            for law in check["legal_basis_ids"]:
                if law not in [item["id"] for item in finding["legal_bases"]]:
                    finding["legal_bases"].append(dict(id=law, **SOURCES[law]))
            summary.append({"claim_id": finding["id"], **check})
        # Preserve definite numeric conflicts as top priority; otherwise let
        # a grounded attachment discrepancy precede generic wording/absence.
        index = 1 if any(item["type"] == "fact_conflict" for item in previous) else 0
        previous[index:index] = card_issues
        finding["outcome"] = previous[0]["type"]
    return summary
