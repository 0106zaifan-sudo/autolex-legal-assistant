import json
import unittest
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VALIDATOR_PATH = ROOT / ".agents/skills/autoclaim-auto-review-v022/scripts/validate_output.py"
spec = spec_from_file_location("validate_output_legal_quality", VALIDATOR_PATH)
validate_output = module_from_spec(spec)
assert spec.loader
spec.loader.exec_module(validate_output)


def issue(*, category: str, quote: str, basis: str, reason: str = "材料中的具体表述需结合证据核对") -> dict:
    return {
        "title": "回归问题",
        "category": category,
        "severity": "中",
        "quote": quote,
        "reason": reason,
        "basis": basis,
        "action": "补充与主张对应的条件、方法和来源；不得据缺失材料直接认定事实虚假",
    }


class LegalQualityFixTests(unittest.TestCase):
    def test_article_28_three_is_for_scientific_proof_materials(self):
        source = "公开测试数据显示本车达到行业首创水平。"
        correct = {
            "conclusion": "需修改",
            "summary": "证明材料来源待核验",
            "issues": [issue(
                category="verified_parameter_conflict",
                quote="公开测试数据显示",
                basis="《中华人民共和国广告法》第二十八条第二款第（三）项；当前仅需核对科研成果、统计资料或调查结果的来源和真实性，不据缺少附件认定已经虚构",
            )],
        }
        self.assertEqual(validate_output.validate(source, correct), [])

        wrong = json.loads(json.dumps(correct, ensure_ascii=False))
        wrong["issues"][0]["basis"] = "《中华人民共和国广告法》第二十八条第二款第（四）项，科研成果、统计资料等证明材料"
        errors = validate_output.validate(source, wrong)
        self.assertTrue(any("scientific/statistical proof materials" in error for error in errors))

    def test_article_28_four_is_for_product_or_service_effects(self):
        source = "该车使用效果远超同级。"
        correct = {
            "conclusion": "需修改",
            "summary": "使用效果主张待核验",
            "issues": [issue(
                category="verified_parameter_conflict",
                quote="使用效果远超同级",
                basis="《中华人民共和国广告法》第二十八条第二款第（四）项，使用商品或者接受服务的效果；需核对测试条件，不据缺少报告认定虚构",
            )],
        }
        self.assertEqual(validate_output.validate(source, correct), [])

        wrong = json.loads(json.dumps(correct, ensure_ascii=False))
        wrong["issues"][0]["basis"] = "《中华人民共和国广告法》第二十八条第二款第（三）项，使用商品或者接受服务的效果"
        errors = validate_output.validate(source, wrong)
        self.assertTrue(any("product/service use effects" in error for error in errors))

    def test_missing_evidence_is_not_proof_of_article_28_three(self):
        source = "全球首款全系标配全线控底盘的纯电轿跑"
        report = {
            "conclusion": "需修改",
            "summary": "首创事实及证明材料待核验",
            "issues": [issue(
                category="superlative",
                quote=source,
                basis="《中华人民共和国广告法》第八条、第二十八条；材料未提供科研成果或统计资料附件，当前仅要求核对认定时间、比较范围和来源，不直接认定第二十八条第二款第（三）项已经成立",
            )],
        }
        self.assertEqual(validate_output.validate(source, report), [])

    def test_probability_limited_safety_claim_is_not_unconditional_by_validator(self):
        source = "几乎不可能失控"
        report = {
            "conclusion": "需修改",
            "summary": "安全性能数据待核验",
            "issues": [issue(
                category="verified_parameter_conflict",
                quote=source,
                basis="《中华人民共和国广告法》第八条、第二十八条；应核对测试工况、统计口径、车型范围和数据来源，未据措辞本身认定零事故保证",
            )],
        }
        self.assertEqual(validate_output.validate(source, report), [])

    def test_probability_without_conditions_requires_same_claim_verification(self):
        rules = (ROOT / ".agents/skills/autoclaim-auto-review-v022/references/23-跨模型输出适配.md").read_text(encoding="utf-8")
        self.assertIn("没有任何工况、数据或来源", rules)
        self.assertIn("低优先级 `verified_parameter_conflict`", rules)
        self.assertIn("不认定性能虚假", rules)

    def test_conditioned_safety_performance_can_pass(self):
        source = "在封闭测试场、干燥路面且由专业驾驶员操作时，失控概率低于0.1%，测试报告编号为A-2026-01。"
        report = {"conclusion": "未发现明显风险", "summary": "已披露工况、来源和限制条件", "issues": []}
        self.assertEqual(validate_output.validate(source, report), [])

    def test_explicit_unconditional_safety_remains_available(self):
        source = "永远不会发生碰撞事故"
        report = {
            "conclusion": "需修改",
            "summary": "无条件安全结果保证",
            "issues": [issue(
                category="unconditional_safety_guarantee",
                quote=source,
                basis="《中华人民共和国广告法》第四条、第八条、第二十八条",
                reason="承诺车辆永远不会发生碰撞事故，未附条件限定",
            )],
        }
        self.assertEqual(validate_output.validate(source, report), [])

    def test_global_first_claim_with_enterprise_records_does_not_require_third_party_citation(self):
        source = "全球首款全系标配全线控底盘的纯电轿跑"
        report = {
            "conclusion": "需修改",
            "summary": "首创事实依据待核验",
            "issues": [issue(
                category="superlative",
                quote=source,
                basis="《中华人民共和国广告法》第八条、第二十八条；企业自测资料的认定时间、技术定义、比较范围和方法待核对，不当然要求第三方出处",
            )],
        }
        self.assertEqual(validate_output.validate(source, report), [])

    def test_extension_uses_contextual_ad_characterization(self):
        skill = (ROOT / ".agents/skills/autoclaim-auto-review-v022/SKILL.md").read_text(encoding="utf-8")
        rule = (ROOT / ".agents/skills/autoclaim-auto-review-v022/references/00-广告定性.md").read_text(encoding="utf-8")
        self.assertIn("传播场景", skill)
        self.assertIn("不是法律规定的通用“三项豁免条件”", skill)
        self.assertIn("不是法律规定的通用“三项豁免条件”", rule)
        self.assertNotIn("任一条件不满足，即按广告处理", rule)

    def test_schema_categories_remain_in_sync_without_new_business_category(self):
        schema = json.loads((ROOT / "qa/report-v022.schema.json").read_text(encoding="utf-8"))
        categories = set(schema["properties"]["issues"]["items"]["properties"]["category"]["enum"])
        self.assertEqual(categories, validate_output.CATEGORIES)


if __name__ == "__main__":
    unittest.main()
