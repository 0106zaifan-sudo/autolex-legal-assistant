"""Offline tests for the V0.2.3 Stability R1 compact-output boundary.

These tests deliberately exercise both positive and negative cases.  They do
not call Bailian and do not treat a structurally valid report as a legal
opinion.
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
SKILL = ROOT / ".agents/skills/autoclaim-auto-review-v023-stability-r1"
DIMENSIONS = [
    "driving_assistance", "safety_performance", "technical_parameters",
    "pricing_finance", "promotion_benefits", "privacy_data",
    "third_party_authorization",
]


def load_module(name: str, path: Path):
    spec = spec_from_file_location(name, path)
    assert spec and spec.loader
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


normalize = load_module("normalize_v023_stability", SKILL / "scripts/normalize_output.py")
validate = load_module("validate_v023_stability", SKILL / "scripts/validate_output.py")
runner = load_module("runner_v023_stability", ROOT / "qa/run_v023_calls.py")


def raw_dimensions(*, driving: str = "checked", promotion: str = "checked", technical: str = "checked") -> list[dict]:
    statuses = {
        "driving_assistance": (driving, "已检查驾驶辅助相关内容。" if driving == "checked" else "材料中未涉及驾驶辅助。"),
        "safety_performance": ("not_applicable", "材料中未涉及该维度。"),
        "technical_parameters": (technical, "已检查技术参数及其口径。" if technical == "checked" else "材料中未涉及技术参数。"),
        "pricing_finance": ("not_applicable", "材料中未涉及价格或金融。"),
        "promotion_benefits": (promotion, "已检查权益条件，存在待核验事项。" if promotion == "verification_needed" else "材料中未涉及促销权益。"),
        "privacy_data": ("not_applicable", "材料中未涉及个人信息处理。"),
        "third_party_authorization": ("not_applicable", "材料中未涉及第三方合作或授权。"),
    }
    return [{"dimension": dimension, "status": statuses[dimension][0], "note": statuses[dimension][1]} for dimension in DIMENSIONS]


def risk(*, quote: str, dimensions: list[str], basis: str = "《中华人民共和国广告法》第四条", reason: str = "材料中的具体表述需要依据规则审查。") -> dict:
    return {
        "title": "待审查表述", "category": "ability_overclaim", "severity": "中",
        "quote": quote, "reason": reason, "basis": basis,
        "action": "根据核验结果修改或补充限定条件。", "dimensions": dimensions,
    }


def verification(*, quote: str, dimensions: list[str], category: str = "benefit_terms_conflict", reason: str = "需核验业务材料；缺少证据不足以认定虚假。") -> dict:
    return {
        "title": "证据待核验", "category": category, "severity": "中",
        "quote": quote, "reason": reason,
        "basis": "《中华人民共和国广告法》第四条；内部证据边界规则",
        "action": "在发布前补充并留存核验材料。", "verify": "核对原始协议、测试报告或业务数据。",
        "why": "核验结果可能改变风险定性和处理方式。", "owner": "法务与业务材料负责人",
        "impact": "尚不能认定违法；若无法提供，保留相应业务风险并修改表述。",
        "dimensions": dimensions,
    }


def compliant(*, quote: str, dimensions: list[str]) -> dict:
    return {
        "title": "具备限定条件的代表性表述", "quote": quote,
        "reason": "原文已明确给出限定条件，未据此推断超出材料范围的事实。",
        "basis": "内部证据边界规则", "conditions": "仅在原文条件不被后续活动细则改变时成立。",
        "dimensions": dimensions,
    }


def base_raw(source: str) -> dict:
    return {
        "version": "0.2.3-stability-r1", "conclusion": "未发现明显风险",
        "summary": "已完成七维检查；仅保留代表性表述和必要的证据边界。",
        "material_status": "材料完整", "dimensions": raw_dimensions(),
        "substantive_risks": [], "verification_items": [], "compliant_items": [],
        "numeric_observations": [],
    }


class StabilityR1Tests(unittest.TestCase):
    def test_compact_model_object_is_normalized_and_validated(self):
        source = "本车支持NOA功能。现购任意车型均可获得权益。脚注：首年一次。"
        report = base_raw(source)
        report["conclusion"] = "需修改"
        report["dimensions"] = raw_dimensions(driving="checked", promotion="verification_needed")
        report["substantive_risks"] = [risk(
            quote="本车支持NOA功能", dimensions=["driving_assistance"],
            basis="工信部45号通知附件1第一部分第（三）项",
            reason="需要核对该驾驶辅助功能的实际边界和适用条件。",
        )]
        report["verification_items"] = [verification(
            quote="现购任意车型均可获得权益。", dimensions=["promotion_benefits"],
        )]
        report["compliant_items"] = [compliant(quote="脚注：首年一次。", dimensions=["promotion_benefits"])]
        self.assertEqual(validate.validate_raw(source, report), [])
        normalized, changes = normalize.normalize(source, report)
        self.assertEqual(normalized["substantive_risks"][0]["id"], "SR-01")
        self.assertEqual(normalized["verification_items"][0]["id"], "VR-01")
        self.assertEqual(normalized["compliant_items"][0]["id"], "CI-01")
        driving = next(item for item in normalized["dimension_review"] if item["dimension"] == "driving_assistance")
        promotion = next(item for item in normalized["dimension_review"] if item["dimension"] == "promotion_benefits")
        self.assertEqual(driving["item_ids"], ["SR-01"])
        self.assertEqual(promotion["item_ids"], ["VR-01", "CI-01"])
        self.assertTrue(any("issues" in change for change in changes))
        self.assertEqual(validate.validate_final(source, normalized), [])

    def test_raw_contract_rejects_program_owned_fields(self):
        source = "普通汽车宣传。"
        report = base_raw(source)
        report["issues"] = []
        errors = validate.validate_raw(source, report)
        self.assertTrue(any("raw top-level fields" in error for error in errors))

    def test_unsupported_layout_fact_is_still_rejected(self):
        source = "现购任意车型均可获得权益。随页服务说明：首年一次。"
        report = base_raw(source)
        report["conclusion"] = "需修改"
        report["substantive_risks"] = [risk(
            quote="现购任意车型均可获得权益。", dimensions=["promotion_benefits"],
            reason="页面底部小字披露了限制条件。",
        )]
        errors = validate.validate_raw(source, report)
        self.assertTrue(any("unsupported layout/display fact" in error for error in errors))

    def test_negative_driver_semantics_and_unrelated_global_term_are_not_promoted(self):
        source = "本材料不涉及驾驶辅助；车辆配备AEB。座椅舒适度行业领先。"
        report = base_raw(source)
        report["dimensions"] = raw_dimensions(driving="checked")
        report["conclusion"] = "需修改"
        report["substantive_risks"] = [risk(
            quote="座椅舒适度行业领先。", dimensions=["safety_performance"],
            basis="工信部45号通知附件1第一部分第（三）项",
            reason="该问题仅涉及座椅舒适度，并未涉及驾驶辅助能力。",
        )]
        errors = validate.validate_raw(source, report)
        self.assertTrue(any("driver-assistance-specific basis" in error for error in errors))

        negative = base_raw("本材料不涉及驾驶辅助；普通安全性能说明。")
        negative["dimensions"] = raw_dimensions(driving="not_applicable")
        self.assertEqual(validate.validate_raw("本材料不涉及驾驶辅助；普通安全性能说明。", negative), [])

    def test_external_evidence_gap_does_not_become_material_missing(self):
        source = "本车支持NOA功能。测试报告尚未提供。"
        report = base_raw(source)
        report["conclusion"] = "需修改"
        report["dimensions"] = raw_dimensions(driving="verification_needed")
        report["verification_items"] = [verification(
            quote="测试报告尚未提供。", dimensions=["driving_assistance"], category="verified_parameter_conflict",
            reason="需核验测试报告；尚未提供报告不足以认定宣传虚假。",
        )]
        self.assertEqual(validate.validate_raw(source, report), [])
        normalized, _ = normalize.normalize(source, report)
        self.assertEqual(validate.validate_final(source, normalized), [])
        self.assertEqual(normalized["material_status"], "材料完整")

    def test_numeric_observation_is_computed_by_program_and_keeps_context(self):
        source = "纯电百公里电耗12.8度；每度电约跑9公里。"
        report = base_raw(source)
        report["conclusion"] = "需修改"
        report["dimensions"] = raw_dimensions(technical="verification_needed")
        report["verification_items"] = [verification(
            quote=source, dimensions=["technical_parameters"], category="measurement_consistency",
            reason="需核验车型、测试工况和统计口径；数值关系本身不足以认定虚假。",
        )]
        report["numeric_observations"] = [{
            "source_quotes": ["百公里电耗12.8度", "每度电约跑9公里"],
            "legal_significance": "表面存在口径冲突，需核对车型、工况和统计口径。",
        }]
        self.assertEqual(validate.validate_raw(source, report), [])
        normalized, _ = normalize.normalize(source, report)
        self.assertEqual(normalized["numeric_checks"][0]["expression"], "12.8 × 9 = 115.2 公里/百公里")
        self.assertEqual(normalized["numeric_checks"][0]["status"], "conflict")
        self.assertEqual(validate.validate_final(source, normalized), [])

    def test_numeric_signal_cannot_be_silently_dropped_from_raw_model_output(self):
        source = "纯电百公里电耗12.8度；每度电约跑9公里。"
        report = base_raw(source)
        report["dimensions"] = raw_dimensions(technical="verification_needed")
        report["verification_items"] = [verification(
            quote=source, dimensions=["technical_parameters"], category="measurement_consistency",
            reason="需核验车型、工况和统计口径；缺少上下文不足以认定虚假。",
        )]
        errors = validate.validate_raw(source, report)
        self.assertTrue(any("numeric signal requires" in error for error in errors))

    def test_candidate_prompt_is_materially_shorter_and_keeps_max_tokens(self):
        source = (ROOT / "qa/real-market-benchmark-20261216/inputs/M13.txt").read_text(encoding="utf-8")
        candidate_root = ROOT / ".agents/skills/autoclaim-auto-review-v023-stability-r1"
        old_root = ROOT / ".agents/skills/autoclaim-auto-review-v023"
        old_system = runner.skill_system(old_root, source, "v023")
        new_system = runner.skill_system(candidate_root, source, "v023-lite")
        self.assertIn("stability-r1", new_system)
        self.assertLess(len(new_system), len(old_system) * 0.95)
        self.assertIn("numeric_observations", new_system)
        self.assertIn("references/21-汽车营销专项.md", new_system)
        request = runner.write_request(Path(tempfile.mkdtemp()), new_system, runner.user_prompt("M13", source, "v023-lite"))
        payload = json.loads(request.read_text(encoding="utf-8"))
        self.assertEqual(payload["max_tokens"], 8000)
        self.assertFalse(payload["stream"])

    def test_candidate_word_generator_accepts_normalized_report(self):
        source = "本车支持NOA功能。"
        report = base_raw(source)
        report["conclusion"] = "需修改"
        report["substantive_risks"] = [risk(
            quote=source, dimensions=["driving_assistance"],
            basis="工信部45号通知附件1第一部分第（三）项",
            reason="需要核对驾驶辅助功能边界。",
        )]
        normalized, _ = normalize.normalize(source, report)
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            input_path = root / "report.json"
            output_path = root / "report.docx"
            input_path.write_text(json.dumps(normalized, ensure_ascii=False), encoding="utf-8")
            completed = subprocess.run(
                ["node", str(SKILL / "scripts/generate_report.js"), str(input_path), str(output_path)],
                capture_output=True, text=True, check=False,
            )
            self.assertEqual(completed.returncode, 0, completed.stderr)
            self.assertGreater(output_path.stat().st_size, 1000)

    def test_runner_does_not_hide_raw_contract_failure_after_normalization(self):
        source_text = "普通汽车宣传。"
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source_path = root / "M-test.txt"
            run_dir = root / "run"
            source_path.write_text(source_text, encoding="utf-8")
            run_dir.mkdir()
            invalid = base_raw(source_text)
            invalid["issues"] = []
            (run_dir / "response.txt").write_text(json.dumps(invalid, ensure_ascii=False), encoding="utf-8")
            runner.postprocess(run_dir, source_path, "v023-lite")
            raw_result = json.loads((run_dir / "raw-validation.json").read_text(encoding="utf-8"))
            final_result = json.loads((run_dir / "validation.json").read_text(encoding="utf-8"))
            self.assertFalse(raw_result["passed"])
            self.assertFalse(final_result["passed"])
            self.assertTrue(any(problem.startswith("raw:") for problem in final_result["problems"]))


if __name__ == "__main__":
    unittest.main()
