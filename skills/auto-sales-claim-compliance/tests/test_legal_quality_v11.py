"""V1.1 legal-quality acceptance: separate wording, proof gaps and factual conflict.

All names and advertisements are fictional. The exact wording is a synthetic
regression derived from the privately reviewed S7 case, not the source PDF.
No model calls, external legal lookup or automatic illegality findings.
"""
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from v03 import run_pipeline


class LegalQualityV11Tests(unittest.TestCase):
    def review(self, text, **kwargs):
        return run_pipeline({"text": text, **kwargs})

    @staticmethod
    def claim(report, category=None, includes=None):
        matches = [c for c in report["claims"] if
                   (category is None or c["category"] == category)
                   and (includes is None or includes in c["quote"])]
        if not matches:
            raise AssertionError(f"No claim: {category} / {includes}")
        return matches[0]

    @staticmethod
    def issue_types(claim):
        return {issue["type"] for issue in claim["issues"]}

    def test_real_case_eight_claims_have_distinct_review_paths(self):
        ad = "\n".join([
            "澄岳 S7 上市宣传",
            "高速全程无需驾驶员接管",
            "2026 年全国销量第一",
            "CLTC 纯电续航 800 公里",
            "充电 5 分钟，续航增加 200 公里",
            "现在购车仅需 19.9 万元",
            "所有用户尊享终身免费充电",
            "绝对安全，零事故保障",
        ])
        r = self.review(ad)
        self.assertEqual(r["ai_status"], "disabled")
        self.assertTrue(r["human_review_required"])
        self.assertFalse(r["product_facts_verified"])
        for quote in ("绝对安全", "零事故"):
            item = self.claim(r, "safety_guarantee", quote)
            self.assertEqual(item["risk"], "high")
            self.assertIn("wording_risk", self.issue_types(item))
        ranking = self.claim(r, "market_ranking", "销量第一")
        self.assertIn("evidence_insufficient", self.issue_types(ranking))
        self.assertNotIn("fact_conflict", self.issue_types(ranking))
        self.assertIn("wording_risk", self.issue_types(
            self.claim(r, "charging_performance", "充电 5 分钟")))
        self.assertIn("wording_risk", self.issue_types(
            self.claim(r, "pricing_and_promotion", "仅需 19.9 万元")))
        cltc = self.claim(r, "range_and_performance", "800 公里")
        self.assertNotIn("wording_risk", self.issue_types(cltc))

    def test_charging_gain_in_km_does_not_replace_missing_soc(self):
        r = self.review("充电 5 分钟，续航增加 200 公里。")
        item = self.claim(r, "charging_performance")
        self.assertEqual(item["metric"]["charge_range_km"], 200)
        self.assertIsNone(item["metric"]["soc_start"])
        self.assertIn("wording_risk", self.issue_types(item))
        self.assertNotIn("fact_conflict", self.issue_types(item))

    def test_explicit_soc_charging_is_not_missing_soc_wording(self):
        r = self.review("充电从10%到80%仅需12分钟。")
        item = self.claim(r, "charging_performance")
        self.assertEqual((item["metric"]["soc_start"], item["metric"]["soc_end"]), (10, 80))
        self.assertNotIn("wording_risk", self.issue_types(item))

    def test_unqualified_only_price_requires_verification(self):
        r = self.review("现在购车仅需19.9万元。")
        item = self.claim(r, "pricing_and_promotion")
        self.assertIn("wording_risk", self.issue_types(item))
        self.assertNotIn("fact_conflict", self.issue_types(item))

    def test_price_with_explicit_financing_qualifier_is_not_unqualified(self):
        r = self.review("限时价低至19.9万元，该价格仅限指定金融分期方案。")
        item = self.claim(r, "pricing_and_promotion")
        self.assertIn("payment", {q["type"] for q in item["qualifiers"]})
        self.assertNotIn("wording_risk", self.issue_types(item))

    def test_cltc_wltc_are_not_numeric_factual_conflict(self):
        r = self.review("CLTC续航800公里", product_model="测试车A",
                        product_facts=[{"id": "F1", "kind": "range_km",
                                        "product_model": "测试车A",
                                        "standard": "WLTC", "value": 620}])
        item = self.claim(r, "range_and_performance")
        self.assertEqual(item["fact_check"]["status"], "test_standard_mismatch_pending_review")
        self.assertNotIn("fact_conflict", self.issue_types(item))

    def test_list_price_and_promotional_price_are_not_same_metric(self):
        r = self.review("活动价低至19.9万元", product_model="测试车A",
                        product_facts=[{"id": "F1", "kind": "price_yuan",
                                        "product_model": "测试车A",
                                        "price_kind": "list_price", "value": 229000}])
        item = self.claim(r, "pricing_and_promotion")
        self.assertEqual(item["fact_check"]["status"], "condition_scope_mismatch_pending_review")
        self.assertNotIn("fact_conflict", self.issue_types(item))

    def test_qualified_l2_driver_duty_does_not_become_high_wording(self):
        r = self.review("本车提供L2组合驾驶辅助，驾驶员须持续观察道路并随时接管。")
        self.assertFalse(any("wording_risk" in self.issue_types(c) and c["risk"] == "high"
                             for c in r["claims"]))

    def test_safety_warning_does_not_become_autonomous_claim(self):
        r = self.review("使用辅助驾驶时，不得将本功能理解为无人驾驶。")
        self.assertFalse(any(c["category"] == "driving_automation"
                             and "wording_risk" in self.issue_types(c) for c in r["claims"]))

    def test_heading_same_series_unknown_trim_does_not_mean_different_model(self):
        r = self.review(
            "澄岳 S7 上市宣传\\nCLTC续航800公里",
            product_facts=[{
                "id": "D-1", "kind": "range_km", "value": 620,
                "standard": "CLTC", "product_model": "澄岳 S7 远行版",
                "source": "attachment_unverified",
            }],
        )
        item = self.claim(r, "range_and_performance")
        self.assertEqual(item["scope"]["document_model"], "S7")
        self.assertEqual(item["fact_check"]["status"],
                         "condition_scope_mismatch_pending_review")
        self.assertNotIn("fact_conflict", self.issue_types(item))

    def test_document_heading_different_series_or_brand_remains_incomparable(self):
        for spec in ("澄岳 S8 远行版", "星海 S7 远行版"):
            with self.subTest(spec=spec):
                r = self.review(
                    "澄岳 S7 上市宣传\\nCLTC续航800公里",
                    product_facts=[{
                        "id": "D-1", "kind": "range_km", "value": 620,
                        "standard": "CLTC", "product_model": spec,
                        "source": "attachment_unverified",
                    }],
                )
                item = self.claim(r, "range_and_performance")
                self.assertEqual(item["fact_check"]["status"],
                                 "product_scope_mismatch_pending_review")
                self.assertNotIn("fact_conflict", self.issue_types(item))

    def test_document_heading_explicitly_different_trim_still_incomparable(self):
        r = self.review(
            "澄岳 S7 旗舰版\\nCLTC续航800公里",
            product_facts=[{
                "id": "D-1", "kind": "range_km", "value": 620,
                "standard": "CLTC", "product_model": "澄岳 S7 远行版",
                "source": "attachment_unverified",
            }],
        )
        item = self.claim(r, "range_and_performance")
        self.assertEqual(item["fact_check"]["status"],
                         "product_scope_mismatch_pending_review")

    def test_evidence_flags_never_establish_publication_approval(self):
        r = self.review("销量第一。", evidence=[{
            "id": "E-1", "claim_quote": "销量第一", "verified": True,
        }])
        item = self.claim(r, "market_ranking")
        self.assertIn("evidence_insufficient", self.issue_types(item))
        self.assertTrue(r["human_review_required"])
        self.assertFalse(r["product_facts_verified"])
        self.assertNotEqual(r["publication_recommendation"], "approved")


if __name__ == "__main__":
    unittest.main()
