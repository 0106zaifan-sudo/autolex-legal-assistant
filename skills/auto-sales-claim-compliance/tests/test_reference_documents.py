"""Regression of realistic Chinese automotive marketing and supporting PDFs.

Generated in-memory with readable native PDF text. No external services required.
"""
import io
import json
import sys
import unittest
from pathlib import Path

import pymupdf

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

import service

HEADER = {"X-AutoClaim-Review": "1"}


def pdf(lines, *following_pages):
    with pymupdf.open() as document:
        for page_lines in (lines, *following_pages):
            page = document.new_page(width=700, height=950)
            for i, line in enumerate(page_lines):
                page.insert_text((42, 70 + i * 38), line, fontname="china-s", fontsize=12)
        return document.tobytes()


AD = [
    "澄岳 S7",
    "驾驭未来，全球最先进的 L2 智能驾驶系统",
    "高速全程无需驾驶员接管",
    "2026 年度全国销量第一",
    "CLTC 纯电续航 800 公里",
    "充电 5 分钟，续航增加 200 公里",
    "现在购车仅需 19.9 万元",
    "所有用户尊享终身免费充电",
    "绝对安全，零事故保障",
]
PRODUCT = [
    "澄岳 S7 产品技术参数",
    "适用车型：澄岳 S7 远行版",
    "配置：82 kWh 电池组 / 后驱单电机",
    "CLTC 纯电续航 620 公里",
    "WLTC 纯电续航 510 公里",
    "智能驾驶功能 L2 组合驾驶辅助",
    "驾驶员责任 持续关注道路，必要时及时接管",
]
DRIVER = [
    "澄岳 S7 组合驾驶辅助说明",
    "系统等级 L2 级组合驾驶辅助",
    "功能说明 提供车道居中辅助和自适应巡航辅助",
    "系统运行期间驾驶员仍承担动态驾驶任务，应持续观察路况并准备接管。",
]
PROMOTION = [
    "澄岳 S7 购车活动细则",
    "19.9 万元为特定金融方案下的优惠起售价。",
    "申请 19.9 万元活动价须选择指定金融分期方案。",
    "活动价不可与门店其他现金优惠叠加。",
    "活动有效期：2026 年 12 月 1 日至 12 月 31 日。",
    "免费充电权益：首任非营运车主，限每年 1,200 度。",
    "权益期限：自首次交付之日起 5 年。",
]


class CrossDocumentPdfTests(unittest.TestCase):
    def setUp(self):
        self.client = service.app.test_client()

    def review(self, materials=(), primary=AD):
        return self.client.post(
            "/api/review", headers=HEADER,
            data={
                "material": (io.BytesIO(pdf(primary)), "01_上市宣传.pdf"),
                "settings": json.dumps({}, ensure_ascii=False),
                "product_fact_files": [
                    (io.BytesIO(lines if isinstance(lines, bytes) else pdf(lines)), filename)
                    for filename, lines in materials
                ],
            },
        )

    def test_four_realistic_documents_expose_grounded_differences(self):
        solo = self.review()
        self.assertEqual(solo.status_code, 200, solo.get_data(as_text=True)[:400])
        alone = solo.json["report"]
        self.assertFalse(alone["reference_checks"])

        whole = self.review([
            ("02_产品技术参数.pdf", PRODUCT),
            ("04_辅助驾驶功能说明.pdf", DRIVER),
            ("03_购车活动细则.pdf", PROMOTION),
        ])
        self.assertEqual(whole.status_code, 200, whole.get_data(as_text=True)[:600])
        report = whole.json["report"]
        self.assertEqual(len(report["attachments"]), 3)
        self.assertTrue(all(doc["status"] != "unreadable" for doc in report["attachments"]))
        self.assertTrue(any(f["kind"] == "range_km" and f["value"] == 620
                            and f.get("standard") == "CLTC"
                            for f in report["extracted_facts"]), report["extracted_facts"])
        checks = report["reference_checks"]
        kinds = {check["category"] for check in checks}
        self.assertTrue({"range_and_performance", "driving_automation",
                         "pricing_and_promotion", "service_commitment"} <= kinds, checks)
        self.assertGreaterEqual(len(checks), 4)
        self.assertGreater(len(checks), len(alone["reference_checks"]))
        self.assertEqual(report["assessment"]["outcome_counts"]["reference_discrepancy"] >= 1, True)
        for check in checks:
            self.assertIn("第1页", check["reason"])
            self.assertTrue(check["reference"]["quote"])
            self.assertIn(check["reference"]["filename"], check["reason"])
        self.assertIn("金融", whole.json["readable_report"])
        rights = next(c["reference"] for c in checks if c["category"] == "service_commitment")
        self.assertEqual(rights["quote"], PROMOTION[-1])
        self.assertEqual(rights["related_lines"][0]["quote"], PROMOTION[-2])
        price = next(c["reference"] for c in checks if c["category"] == "pricing_and_promotion")
        self.assertIn(PROMOTION[4], [row["quote"] for row in price["related_lines"]])
        self.assertIn("权益期限", whole.json["readable_report"])
        self.assertIn("驾驶员", whole.json["readable_report"])
        # V1.1 source-backed steps must help editors act on the real
        # discrepancy without turning reference material into a verdict.
        actions = {check["category"]: check["action"] for check in checks}
        self.assertIn("金融方案", actions["pricing_and_promotion"])
        self.assertIn("适用车主", actions["service_commitment"])
        self.assertIn("CLTC", actions["range_and_performance"])
        self.assertIn("接管", actions["driving_automation"])
        self.assertIn("建议处理", whole.json["readable_report"])
        self.assertIn("620", whole.json["readable_report"])
        self.assertNotIn("修改建议", whole.json["readable_report"])
        self.assertNotIn("不直接作违法认定", whole.json["readable_report"])

    def test_native_pdf_line_split_preserves_the_original_range_evidence(self):
        split_product = [line for line in PRODUCT if "CLTC 纯电续航 620" not in line]
        split_product[3:3] = ["CLTC 纯电续航", "620 公里"]
        reply = self.review([("02_排版拆行参数.pdf", split_product)])
        self.assertEqual(reply.status_code, 200, reply.get_data(as_text=True)[:250])
        facts = reply.json["report"]["extracted_facts"]
        extracted = [f for f in facts if f["kind"] == "range_km" and f["value"] == 620]
        self.assertTrue(extracted, facts)
        self.assertIn("CLTC", extracted[0]["standard"])
        self.assertIn("620", extracted[0]["source_location"]["quote"])
        self.assertTrue(any(c["category"] == "range_and_performance"
                            for c in reply.json["report"]["reference_checks"]))

    def test_cross_model_numbers_do_not_create_false_conflicts(self):
        different = [line.replace("澄岳 S7", "澄岳 S8") for line in PRODUCT]
        reply = self.review([("different_car.pdf", different)])
        self.assertEqual(reply.status_code, 200)
        report = reply.json["report"]
        self.assertFalse(report["reference_checks"])
        self.assertEqual(report["assessment"]["outcome_counts"]["fact_conflict"], 0)

    def test_financing_terms_already_in_ad_are_not_flagged_again(self):
        lines = [
            "澄岳 S7",
            "仅限选择指定金融分期方案，购车仅需 19.9 万元。",
        ]
        reply = self.review([("activity.pdf", PROMOTION)], primary=lines)
        self.assertEqual(reply.status_code, 200)
        self.assertFalse(any(c["category"] == "pricing_and_promotion"
                             for c in reply.json["report"]["reference_checks"]))

    def test_explicit_model_and_configuration_carry_into_numeric_comparison(self):
        headers = ["车型：澄岳 S7", "配置：远行版"]
        material = pdf(headers, ["CLTC 纯电续航 620 公里"])
        report = self.review([("参数.pdf", material)], primary=[*headers, AD[4]]).json["report"]
        fact, = report["extracted_facts"]
        self.assertEqual((fact["product_model"], fact["configuration"]), ("澄岳 S7", "远行版"))
        self.assertEqual(fact["source_location"]["page"], 2)
        self.assertEqual(report["assessment"]["outcome_counts"]["fact_conflict"], 1)

    def test_cover_identity_reaches_later_driver_and_range_pages(self):
        material = pdf(["澄岳 S7 驾驶手册"], DRIVER[1:], ["CLTC 纯电续航 620 公里"])
        report = self.review([("手册.pdf", material)]).json["report"]
        refs = {c["category"]: c["reference"] for c in report["reference_checks"]}
        self.assertEqual(refs["driving_automation"]["page"], 2)
        self.assertEqual(refs["driving_automation"]["quote"], DRIVER[-1])
        self.assertEqual(refs["range_and_performance"]["page"], 3)
        self.assertEqual(refs["range_and_performance"]["line"], 1)

    def test_switching_model_within_page_resets_scope_for_later_pages(self):
        material = pdf(["澄岳 S7", "车型：澄岳 S8", *DRIVER[1:]], ["CLTC 纯电续航 620 公里"])
        report = self.review([("S7手册.pdf", material)]).json["report"]
        self.assertFalse(report["reference_checks"])
        self.assertEqual(report["assessment"]["outcome_counts"]["fact_conflict"], 0)

    def test_different_trim_does_not_apply_to_primary_claim(self):
        ad = ["澄岳 S7 旗舰版", *AD[1:]]
        material = pdf(["澄岳 S7 远行版"], DRIVER[1:], ["CLTC 纯电续航 620 公里"])
        report = self.review([("配置.pdf", material)], primary=ad).json["report"]
        self.assertFalse(report["reference_checks"])
        self.assertEqual(report["assessment"]["outcome_counts"]["fact_conflict"], 0)

    def test_unknown_model_is_pending_even_when_filename_matches(self):
        report = self.review([("澄岳S7.pdf", pdf(["辅助驾驶说明"], DRIVER[1:]))]).json["report"]
        self.assertFalse(report["reference_checks"])
        self.assertIn("第 2 页车型适用范围待确认。", report["attachments"][0]["warnings"])

    def test_ad_with_two_sections_does_not_cross_link_model_names(self):
        report = self.review([("S7.pdf", DRIVER)], primary=["澄岳 S7", "澄岳 S8", AD[2]]).json["report"]
        self.assertFalse(report["reference_checks"])

    def test_model_heading_supersedes_label_before_numeric_fact_comparison(self):
        ad = ["车型：澄岳 S7", "配置：标准版", "澄岳 S8", "CLTC 纯电续航 800 公里"]
        spec = ["车型：澄岳 S7", "配置：标准版", "CLTC 纯电续航 620 公里"]
        report = self.review([("规格.pdf", spec)], primary=ad).json["report"]
        self.assertFalse(report["reference_checks"])
        self.assertEqual(report["assessment"]["outcome_counts"]["fact_conflict"], 0)

    def test_different_brand_with_same_series_code_is_not_comparable(self):
        report = self.review([("手册.pdf", pdf(["星海 S7"], DRIVER[1:]))]).json["report"]
        self.assertFalse(report["reference_checks"])

    def test_unlabelled_pro_and_max_sections_do_not_cross_link(self):
        ad = ["澄岳 S7 Pro", AD[2]]
        material = pdf(["澄岳 S7 Pro", "澄岳 S7 Max"], DRIVER[1:])
        report = self.review([("手册.pdf", material)], primary=ad).json["report"]
        self.assertFalse(report["reference_checks"])

    def test_real_s7_promotion_multitrim_terms_and_preceding_activity_dates(self):
        # Verbatim text-layer lines of the user's 03_澄岳S7_购车活动细则.pdf.
        # Synthetic native PDF only; do not commit the user's binary document.
        promotion = [
            "澄岳 S7 购车活动细则",
            "活动名称：春季优享购车计划",
            "活动期限：2026 年 3 月 1 日至 2026 年 3 月 31 日。",
            "适用车型：澄岳 S7 标准版及远行版，具体以门店库存为准。",
            "标准版官方指导价：22.9 万元。",
            "19.9 万元为特定金融方案下的优惠起售价。",
            "申请 19.9 万元活动价须选择指定金融分期方案。",
            "活动价不可与门店其他现金优惠叠加。",
            "免费充电权益：首任非营运车主，限每年 1,200 度。",
            "权益期限：自首次交付之日起 5 年。",
            "权益不可转让，须使用合作运营商指定充电网络。",
        ]
        materials = [
            ("02_澄岳S7_产品技术参数.pdf", PRODUCT),
            ("04_澄岳S7_辅助驾驶功能说明.pdf", DRIVER),
            ("03_澄岳S7_购车活动细则.pdf", promotion),
        ]
        reply = self.review(materials)
        self.assertEqual(reply.status_code, 200, reply.get_data(as_text=True)[:400])
        report = reply.json["report"]
        self.assertEqual(len(report["reference_checks"]), 5, report["reference_checks"])
        prices = [c for c in report["reference_checks"]
                  if c["category"] == "pricing_and_promotion"]
        rights = [c for c in report["reference_checks"]
                  if c["category"] == "service_commitment"]
        self.assertEqual(len(prices), 1)
        self.assertEqual(len(rights), 1)
        self.assertEqual(prices[0]["reference"]["quote"], promotion[5])
        price_terms = [entry["quote"] for entry in prices[0]["reference"]["related_lines"]]
        self.assertIn(promotion[2], price_terms)
        self.assertIn(promotion[6], price_terms)
        self.assertIn(promotion[7], price_terms)
        self.assertEqual(rights[0]["reference"]["quote"], promotion[9])
        self.assertEqual(rights[0]["reference"]["related_lines"][0]["quote"], promotion[8])
        self.assertEqual(prices[0]["reference"]["page"], 1)
        self.assertGreater(prices[0]["reference"]["line"], 0)
        self.assertGreater(rights[0]["reference"]["line"], prices[0]["reference"]["line"])
        # Conditions may be recognized as grounded prose even when there are
        # no structured numeric facts; this is not a failed attachment.
        self.assertNotIn(report["attachments"][2]["status"], {"unreadable", "no_text"})

        excluded = self.review([materials[-1]], primary=["澄岳 S7 旗舰版", *AD[1:]])
        excluded_kinds = {c["category"] for c in excluded.json["report"]["reference_checks"]}
        self.assertNotIn("pricing_and_promotion", excluded_kinds)
        self.assertNotIn("service_commitment", excluded_kinds)

    def test_multitrim_scope_and_single_price_do_not_bleed_into_next_paragraph(self):
        from vehicle_scope import Scope
        section = Scope().advance("澄岳 S7 购车活动细则").advance(
            "适用车型：澄岳 S7 标准版及远行版，具体以门店库存为准。")
        self.assertEqual(section.models, frozenset({"S7"}))
        self.assertEqual(section.eligible_trims, frozenset({"标准版", "远行版"}))
        price_note = section.advance("标准版官方指导价：22.9 万元。")
        self.assertEqual(price_note.trim, "")
        self.assertEqual(price_note.eligible_trims, section.eligible_trims)
        self.assertTrue(price_note.comparable(Scope().advance("澄岳 S7 远行版")))
        self.assertFalse(price_note.comparable(Scope().advance("澄岳 S7 旗舰版")))
        self.assertFalse(price_note.comparable(Scope().advance("澄岳 S8 标准版")))
        # A comparison line is not an applicability statement; fail closed.
        self.assertFalse(section.advance("澄岳 S7 标准版与远行版续航对比").models)

    def test_campaign_date_must_not_leak_into_second_promotion(self):
        promotion = [
            "澄岳 S7 活动细则",
            "活动名称：早鸟计划",
            "活动期限：2026 年 1 月 1 日至 1 月 31 日。",
            "活动名称：春季计划",
            "适用车型：澄岳 S7 标准版及远行版。",
            "19.9 万元为特定金融方案下的优惠起售价。",
            "申请 19.9 万元活动价须选择指定金融分期方案。",
        ]
        reply = self.review([("03_活动.pdf", promotion)])
        self.assertEqual(reply.status_code, 200)
        price = next(c for c in reply.json["report"]["reference_checks"]
                     if c["category"] == "pricing_and_promotion")
        self.assertNotIn("早鸟计划", price["reason"])
        self.assertFalse(any("1 月 31 日" in item["quote"]
                             for item in price["reference"].get("related_lines", [])))

    def test_staged_pdf_additions_change_the_report_snapshot(self):
        stages = [
            [],
            [("02_澄岳S7_产品技术参数.pdf", PRODUCT)],
            [("02_澄岳S7_产品技术参数.pdf", PRODUCT),
             ("04_澄岳S7_辅助驾驶功能说明.pdf", DRIVER)],
            [("02_澄岳S7_产品技术参数.pdf", PRODUCT),
             ("04_澄岳S7_辅助驾驶功能说明.pdf", DRIVER),
             ("03_澄岳S7_购车活动细则.pdf", PROMOTION)],
        ]
        reports = [self.review(stage).json["report"] for stage in stages]
        self.assertEqual([len(item["attachments"]) for item in reports], [0, 1, 2, 3])
        self.assertEqual([len(item["reference_checks"]) for item in reports], [0, 2, 3, 5])
        self.assertEqual(len({item["report_id"] for item in reports}), 4)
        self.assertEqual(
            {item["category"] for item in reports[-1]["reference_checks"]},
            {"range_and_performance", "driving_automation",
             "pricing_and_promotion", "service_commitment"},
        )
        self.assertTrue(all(
            check["reference"]["page"] == 1
            and check["reference"]["line"]
            and check["reference"]["quote"]
            for check in reports[-1]["reference_checks"]
        ))


if __name__ == "__main__":
    unittest.main()
