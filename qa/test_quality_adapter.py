import json
import tempfile
import unittest
from pathlib import Path

from importlib.util import module_from_spec, spec_from_file_location

ROOT = Path(__file__).resolve().parents[1]
spec = spec_from_file_location("normalize_output", ROOT / ".agents/skills/autoclaim-auto-review-v022/scripts/normalize_output.py")
normalize_output = module_from_spec(spec)
assert spec.loader
spec.loader.exec_module(normalize_output)
spec = spec_from_file_location("validate_output", ROOT / ".agents/skills/autoclaim-auto-review-v022/scripts/validate_output.py")
validate_output = module_from_spec(spec)
assert spec.loader
spec.loader.exec_module(validate_output)


class OutputAdapterTests(unittest.TestCase):
    def test_conclusion_and_quote_normalization_only(self):
        source = "全系购车直降10000元，所有顾客都能领取。"
        report = {
            "conclusion": "需修改后通过",
            "summary": "条件冲突",
            "issues": [{
                "title": "资格冲突",
                "category": "promotion_eligibility_conflict",
                "severity": "高",
                "quote": "全系购车直降 10000 元，所有顾客都能领取",
                "reason": "条件直接冲突",
                "basis": "规则",
                "action": "披露条件",
            }],
        }
        normalized, changes = normalize_output.normalize(source, report)
        self.assertEqual(normalized["conclusion"], "需修改")
        self.assertEqual(normalized["issues"][0]["quote"], "全系购车直降10000元，所有顾客都能领取")
        self.assertEqual(validate_output.validate(source, normalized), [])
        self.assertEqual(len(changes), 2)

    def test_duplicate_benefit_and_promotion_is_flagged(self):
        source = "现购任意车型均可获得免费终身保养。"
        base = {"title": "问题", "severity": "中", "reason": "条件冲突", "basis": "规则", "action": "修改"}
        report = {"conclusion": "需修改", "summary": "冲突", "issues": [
            {**base, "category": "promotion_eligibility_conflict", "quote": "现购任意车型均可获得免费终身保养"},
            {**base, "category": "benefit_terms_conflict", "quote": "免费终身保养"},
        ]}
        self.assertTrue(any("duplicate" in x for x in validate_output.validate(source, report)))

    def test_layout_fact_requires_source(self):
        source = "随页服务说明：首年共提供两次服务。"
        base = {"title": "问题", "category": "benefit_terms_conflict", "severity": "中", "quote": "首年共提供两次服务", "basis": "规则", "action": "修改"}
        report = {"conclusion": "需修改", "summary": "冲突", "issues": [{**base, "reason": "随页说明以小字披露"}]}
        self.assertTrue(any("layout" in x for x in validate_output.validate(source, report)))

    def test_valid_no_issue_report(self):
        report = {"conclusion": "未发现明显风险", "summary": "条件明确", "issues": []}
        self.assertEqual(validate_output.validate("L2 系统需驾驶员接管。", report), [])

    def test_invalid_enums_are_rejected(self):
        report = {
            "conclusion": "需修改",
            "summary": "有问题",
            "issues": [{
                "title": "问题",
                "category": "made_up_category",
                "severity": "严重",
                "quote": "问题",
                "reason": "材料中的事实",
                "basis": "规则",
                "action": "修改",
            }],
        }
        errors = validate_output.validate("问题", report)
        self.assertTrue(any("category" in error for error in errors))
        self.assertTrue(any("severity" in error for error in errors))

    def test_summary_alias_is_normalized(self):
        source = "本车绝对安全。"
        report = {
            "conclusion": "需修改",
            "summary": "存在问题，需修改后通过。",
            "issues": [{
                "title": "安全保证",
                "category": "unconditional_safety_guarantee",
                "severity": "高",
                "quote": "本车绝对安全",
                "reason": "无条件安全保证",
                "basis": "《中华人民共和国广告法》第四条",
                "action": "删除绝对安全表述",
            }],
        }
        normalized, changes = normalize_output.normalize(source, report)
        self.assertEqual(normalized["summary"], "存在问题，需修改。")
        self.assertIn("summary: 需修改后通过 mapped to 需修改", changes)
        self.assertEqual(validate_output.validate(source, normalized), [])

    def test_driver_assistance_basis_requires_source_fact(self):
        source = "本车绝对安全，任何事故都不会造成人员伤亡。"
        report = {
            "conclusion": "需修改",
            "summary": "存在安全保证问题",
            "issues": [{
                "title": "安全保证",
                "category": "unconditional_safety_guarantee",
                "severity": "高",
                "quote": "本车绝对安全",
                "reason": "无条件安全保证",
                "basis": "工信部45号通知附件1第一部分第（三）项",
                "action": "修改表述",
            }],
        }
        errors = validate_output.validate(source, report)
        self.assertTrue(any("driver-assistance-specific basis" in error for error in errors))

    def test_navigation_assistance_name_counts_as_source_fact(self):
        source = "对符合条件用户承诺城市领航辅助功能的一年期服务保障。"
        report = {
            "conclusion": "需修改",
            "summary": "需要核对功能边界",
            "issues": [{
                "title": "专项法源待核对",
                "category": "ability_overclaim",
                "severity": "低",
                "quote": "城市领航辅助功能",
                "reason": "需要核对系统边界",
                "basis": "工信部45号通知附件1第一部分第（三）项",
                "action": "核对产品资料",
            }],
        }
        self.assertEqual(validate_output.validate(source, report), [])

    def test_navigation_name_does_not_require_an_ability_issue(self):
        source = "符合条件用户可获得城市领航辅助功能服务保障。"
        report = {"conclusion": "未发现明显风险", "summary": "条件明确", "issues": []}
        self.assertEqual(validate_output.validate(source, report), [])

    def test_overlapping_benefit_and_promotion_issue_is_merged(self):
        source = "现购任意车型均可获得免费终身保养。活动细则：仅限B款车型且保养权益为前三年每年一次。"
        base = {
            "title": "问题",
            "severity": "高",
            "quote": "现购任意车型均可获得免费终身保养",
            "reason": "权益条件冲突",
            "basis": "规则",
            "action": "修改",
        }
        report = {"conclusion": "需修改", "summary": "需修改后通过", "issues": [
            {**base, "category": "promotion_eligibility_conflict"},
            {**base, "category": "benefit_terms_conflict"},
        ]}
        normalized, changes = normalize_output.normalize(source, report)
        self.assertEqual(len(normalized["issues"]), 1)
        self.assertEqual(normalized["issues"][0]["category"], "benefit_terms_conflict")
        self.assertEqual(validate_output.validate(source, normalized), [])
        self.assertTrue(any("benefit_terms_conflict" in change for change in changes))


if __name__ == "__main__":
    unittest.main()
