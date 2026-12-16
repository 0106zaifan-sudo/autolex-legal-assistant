"""Offline regression tests for the AutoClaim V0.2.3 quality layer.

These tests exercise the deterministic contract and evidence boundaries only;
they do not claim that a legal conclusion is correct merely because it is
well-formed.  The fixtures are deliberately small counterexamples for the
real-market defects identified in the V0.2.2 review.
"""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
V023 = ROOT / ".agents/skills/autoclaim-auto-review-v023"


def load_module(name: str, path: Path):
    spec = spec_from_file_location(name, path)
    module = module_from_spec(spec)
    assert spec.loader
    spec.loader.exec_module(module)
    return module


validate_output = load_module("validate_output_v023", V023 / "scripts/validate_output.py")
normalize_output = load_module("normalize_output_v023", V023 / "scripts/normalize_output.py")
numeric_audit = load_module("numeric_audit_v023", V023 / "scripts/numeric_audit.py")


DIMENSIONS = [
    "driving_assistance",
    "safety_performance",
    "technical_parameters",
    "pricing_finance",
    "promotion_benefits",
    "privacy_data",
    "third_party_authorization",
]


def dimensions(item_ids_by_dimension: dict[str, list[str]] | None = None):
    item_ids_by_dimension = item_ids_by_dimension or {}
    result = []
    for dimension in DIMENSIONS:
        item_ids = item_ids_by_dimension.get(dimension, [])
        if item_ids:
            result.append({
                "dimension": dimension,
                "status": "verification_needed" if any(i.startswith("VR-") for i in item_ids) else "checked",
                "evidence": "已识别材料相关表述，关联结果项复核。",
                "item_ids": item_ids,
            })
        else:
            result.append({
                "dimension": dimension,
                "status": "not_applicable",
                "evidence": "材料中未涉及该维度，记录为不适用。",
                "item_ids": [],
            })
    return result


def risk(item_id: str, quote: str, *, category: str = "ability_overclaim", basis: str = "《中华人民共和国广告法》第四条", title: str = "待审查表述", reason: str = "材料中的具体表述需要依据规则审查。"):
    return {
        "id": item_id,
        "title": title,
        "category": category,
        "severity": "中",
        "quote": quote,
        "reason": reason,
        "basis": basis,
        "action": "根据核验结果修改或补充限定条件。",
    }


def verification(item_id: str, quote: str, *, category: str = "material_scope", title: str = "证据待核验"):
    return {
        "id": item_id,
        "title": title,
        "category": category,
        "severity": "中",
        "quote": quote,
        "reason": "材料信息不足，需核验后才能作出确定判断；不能仅据证据缺失认定虚假。",
        "basis": "《中华人民共和国广告法》第四条；内部证据边界规则",
        "action": "在发布前补充并留存核验材料。",
        "what_to_verify": "核对原始页面、业务数据或授权文件。",
        "why_needed": "核验结果可能改变风险定性和处理方式。",
        "business_owner": "法务与业务材料负责人",
        "potential_legal_impact": "若无法提供，相关事项保留为证据待核验，不直接等同于虚假宣传。",
    }


def compliant(item_id: str, quote: str):
    return {
        "id": item_id,
        "title": "已具备限定条件的代表性表述",
        "quote": quote,
        "reason": "原文已明确给出适用条件，未据此推断超出材料范围的事实。",
        "basis": "内部证据边界规则",
        "conditions": "仅在原文限定条件不被后续页面或活动细则改变时成立。",
    }


def base_report(source: str, *, status: str = "材料完整", substantive=None, verification_items=None, compliant_items=None, numeric_checks=None, summary="已完成七维度复核"):
    substantive = substantive or []
    verification_items = verification_items or []
    compliant_items = compliant_items or []
    numeric_checks = numeric_checks or []
    ids = {}
    for item in substantive:
        ids.setdefault(item.get("category") if item.get("category") in DIMENSIONS else "technical_parameters", []).append(item["id"])
    for item in verification_items:
        ids.setdefault(item.get("category") if item.get("category") in DIMENSIONS else "technical_parameters", []).append(item["id"])
    for item in compliant_items:
        ids.setdefault("safety_performance", []).append(item["id"])
    return {
        "version": "0.2.3",
        "conclusion": "需修改" if substantive else "未发现明显风险",
        "summary": summary,
        "material_status": status,
        "dimension_review": dimensions(ids),
        "substantive_risks": substantive,
        "verification_items": verification_items,
        "compliant_items": compliant_items,
        "numeric_checks": numeric_checks,
    }


class V023ValidatorTests(unittest.TestCase):
    def test_layout_fact_is_not_inferred_from_plain_text(self):
        source = "现购任意车型均可获得权益。随页服务说明：首年一次。"
        report = base_report(
            source,
            substantive=[risk("SR-01", "现购任意车型均可获得权益。", category="benefit_terms_conflict", reason="页面底部小字披露了限制条件。")],
        )
        errors = validate_output.validate(source, report)
        self.assertTrue(any("unsupported layout/display fact" in error for error in errors))

    def test_explicit_footnote_context_is_allowed(self):
        source = "现购任意车型均可获得权益。脚注：首年一次。"
        report = base_report(
            source,
            substantive=[risk("SR-01", "现购任意车型均可获得权益。", category="benefit_terms_conflict", reason="脚注说明首年一次，但主文案未同步限定。")],
        )
        self.assertEqual(validate_output.validate(source, report), [])

    def test_negative_driver_statement_allows_explicit_non_applicability(self):
        source = "本材料不涉及驾驶辅助；普通安全性能说明。"
        report = base_report(
            source,
            substantive=[risk(
                "SR-01",
                "普通安全性能说明",
                category="unconditional_safety_guarantee",
                basis="不适用工信部45号通知；应适用《中华人民共和国广告法》第四条",
                reason="不涉及驾驶辅助，仍需按一般安全宣传规则审查。",
            )],
        )
        self.assertEqual(validate_output.validate(source, report), [])

    def test_global_driver_term_does_not_authorize_unrelated_issue(self):
        source = "车辆配备AEB。座椅舒适度行业领先。"
        report = base_report(
            source,
            substantive=[risk(
                "SR-01",
                "座椅舒适度行业领先",
                category="superlative",
                basis="工信部45号通知附件1第一部分第（三）项",
                reason="该表述涉及座椅舒适度，并未涉及驾驶辅助能力。",
            )],
        )
        errors = validate_output.validate(source, report)
        self.assertTrue(any("driver-assistance-specific basis" in error for error in errors))

    def test_each_supported_driver_term_can_trigger_issue_level_basis(self):
        terms = ["NOA", "NCA", "领航辅助", "自动跟车", "车道保持", "AEB", "AES"]
        for term in terms:
            with self.subTest(term=term):
                source = f"本车支持{term}功能。"
                report = base_report(
                    source,
                    substantive=[risk(
                        "SR-01",
                        f"本车支持{term}功能",
                        basis="工信部45号通知附件1第一部分第（三）项",
                        reason=f"需要核对{term}的适用边界。",
                    )],
                )
                self.assertEqual(validate_output.validate(source, report), [])

    def test_numeric_audit_and_required_result(self):
        source = "纯电百公里电耗12.8度；每度电约跑9公里。"
        signals = numeric_audit.audit_text(source)
        self.assertEqual(len(signals), 1)
        self.assertEqual(signals[0]["status"], "conflict")
        report = base_report(
            source,
            verification_items=[verification("VR-01", source, category="measurement_consistency", title="电耗与每度电续航口径待核验")],
            numeric_checks=[{
                "id": "NC-01",
                "expression": "12.8 × 9 = 115.2 公里/百公里",
                "result": "表面存在口径冲突",
                "status": "conflict",
                "source_quotes": ["百公里电耗12.8度", "每度电约跑9公里"],
                "note": "需核对不同车型、测试条件、能量回收及统计口径；计算信号本身不等同于虚假宣传。",
            }],
            summary="发现数值关系，需要对测试条件和统计口径进行核验。",
        )
        self.assertEqual(validate_output.validate(source, report), [])

    def test_numeric_signal_cannot_be_silently_dropped(self):
        source = "纯电百公里电耗12.8度；每度电约跑9公里。"
        report = base_report(source, summary="已完成复核")
        errors = validate_output.validate(source, report)
        self.assertTrue(any("numeric claims require" in error for error in errors))

    def test_incomplete_material_requires_scope_item(self):
        source = "未见任何正文；页面仅显示标题。"
        report = base_report(
            source,
            status="材料部分缺失",
            verification_items=[verification("VR-01", "未见任何正文", title="核心正文缺失")],
            summary="材料部分缺失，结论范围受限。",
        )
        self.assertEqual(validate_output.validate(source, report), [])

    def test_image_boundary_requires_stronger_status(self):
        source = "关键图片承载价格和权益信息，图片文字未识别。"
        report = base_report(
            source,
            status="材料部分缺失",
            verification_items=[verification("VR-01", "关键图片承载价格和权益信息", title="图片正文未识别")],
        )
        errors = validate_output.validate(source, report)
        self.assertTrue(any("material_status understates" in error for error in errors))

    def test_summary_risk_cannot_be_hidden_with_empty_arrays(self):
        source = "材料已完整提供。"
        report = base_report(source, summary="摘要：存在待核验风险，但问题已压缩为空。")
        errors = validate_output.validate(source, report)
        self.assertTrue(any("summary mentions" in error for error in errors))

    def test_normalizer_preserves_independent_same_category_items(self):
        source = "第一表述行业领先。第二表述行业领先。"
        report = base_report(
            source,
            substantive=[
                risk("SR-01", "第一表述行业领先", category="superlative"),
                risk("SR-02", "第二表述行业领先", category="superlative"),
            ],
        )
        normalized, changes = normalize_output.normalize(source, report)
        self.assertEqual(len(normalized["substantive_risks"]), 2)
        self.assertEqual(len(normalized["issues"]), 2)
        self.assertTrue(any("projection" in change for change in changes))
        self.assertEqual(validate_output.validate(source, normalized), [])

    def test_normalizer_canonicalizes_structural_ids_and_references(self):
        source = "本车支持NOA功能。"
        report = base_report(
            source,
            substantive=[risk(
                "S-01",
                "本车支持NOA功能",
                basis="工信部45号通知附件1第一部分第（三）项",
                reason="需要核对NOA功能边界。",
            )],
        )
        report["dimension_review"][0]["item_ids"] = ["S-01"]
        normalized, changes = normalize_output.normalize(source, report)
        self.assertEqual(normalized["substantive_risks"][0]["id"], "SR-01")
        self.assertEqual(normalized["dimension_review"][0]["item_ids"], ["SR-01"])
        self.assertTrue(any("canonicalized" in change for change in changes))
        self.assertEqual(validate_output.validate(source, normalized), [])

    def test_legacy_report_is_explicitly_supported_only_in_legacy_mode(self):
        source = "普通汽车宣传。"
        legacy = {"conclusion": "未发现明显风险", "summary": "条件明确", "issues": []}
        self.assertTrue(validate_output.validate(source, legacy))
        self.assertEqual(validate_output.validate(source, legacy, strict_v023=False), [])

    def test_word_generator_accepts_tiered_and_legacy_inputs(self):
        source = "本车支持NOA功能。"
        report = base_report(
            source,
            substantive=[risk("SR-01", "本车支持NOA功能", reason="需要核对NOA功能边界。", basis="工信部45号通知附件1第一部分第（三）项")],
        )
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            input_path = root / "report.json"
            output_path = root / "report.docx"
            input_path.write_text(json.dumps(report, ensure_ascii=False), encoding="utf-8")
            completed = subprocess.run(
                ["node", str(V023 / "scripts/generate_report.js"), str(input_path), str(output_path)],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(completed.returncode, 0, completed.stderr)
            self.assertTrue(output_path.exists())
            self.assertGreater(output_path.stat().st_size, 1000)


if __name__ == "__main__":
    unittest.main()
