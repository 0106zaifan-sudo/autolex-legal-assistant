"""External validity smoke test using short, genuine public official ad excerpts.

Sources checked 2026-12-10. Each sample is limited to a brief verbatim
excerpt; see source URLs. The public webpages can change after capture.
A classification is a REVIEW FLAG, NEVER a finding of illegal advertising.
Does not test images, OCR, dynamic small print, model truth or real SOC tests.
"""
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from v03 import run_pipeline

PUBLIC_SAMPLES = {
    "byd_seal_07_ev": {
        "source": "https://www.byd.com/cn/ocean-home/models/haibao/haibao-07-EV",
        "copy": "海豹07EV\n闪充 5 分钟充好，9 分钟充饱。\n纯电续航705KM（CLTC）。",
    },
    "byd_sealion_05_dmi": {
        "source": "https://www.byd.com/cn/ocean-home/models/haishi/new-haishi-05-dm-i",
        "copy": "全新海狮05DM-i\nCLTC纯电续航305km。\n从30%充电到80%最快仅需16分钟。",
    },
    "tesla_supercharging": {
        "source": "https://www.tesla.cn/supercharger",
        "copy": "超级充电技术能够快速为车辆补充电量，最快充电 15 分钟即可获得大约 250 公里的续航。",
    },
}


class PublicOfficialCopyTests(unittest.TestCase):
    def review(self, name):
        return run_pipeline({"text": PUBLIC_SAMPLES[name]["copy"]})

    def test_official_byd_seal_07_ev_detects_charging_and_range(self):
        r = self.review("byd_seal_07_ev")
        categories = {c["category"] for c in r["claims"]}
        self.assertIn("charging_performance", categories)
        self.assertIn("range_and_performance", categories)
        self.assertTrue(r["human_review_required"])
        self.assertFalse(r["product_facts_verified"])
        self.assertEqual(r["assessment"]["outcome_counts"]["fact_conflict"], 0)

    def test_official_byd_sealion_explicit_soc_does_not_trigger_missing_soc(self):
        r = self.review("byd_sealion_05_dmi")
        charging = [c for c in r["claims"] if c["category"] == "charging_performance"]
        self.assertTrue(charging, r["claims"])
        # If SOC is in the original sentence, it must not be erased.
        self.assertTrue(any(c["metric"].get("soc_start") == 30 and
                            c["metric"].get("soc_end") == 80 for c in charging), charging)
        self.assertFalse(any(any(issue["type"] == "wording_risk" and "起止 SOC" in issue["reason"]
                                 for issue in c["issues"]) for c in charging))
        self.assertEqual(r["assessment"]["outcome_counts"]["fact_conflict"], 0)

    def test_official_tesla_charging_statement_does_not_imply_illegality(self):
        r = self.review("tesla_supercharging")
        self.assertTrue(r["human_review_required"])
        self.assertFalse(r["product_facts_verified"])
        self.assertNotEqual(r["publication_recommendation"], "approved")
        self.assertEqual(r["assessment"]["outcome_counts"]["fact_conflict"], 0)
        self.assertFalse(any(c["risk"] == "high" for c in r["claims"]))


if __name__ == "__main__":
    unittest.main()
