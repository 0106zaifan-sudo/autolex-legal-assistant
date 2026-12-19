"""Free/offline routing, sources, correctness and locked-input regression."""
import hashlib
import importlib.util
import json
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
K=ROOT/".agents/skills/autoclaim-auto-review-v024-knowledge"
FROZEN=ROOT/"qa/real-market-benchmark-20261216"
spec=importlib.util.spec_from_file_location("knowledge",K/"scripts/build_prompt.py")
b=importlib.util.module_from_spec(spec)
spec.loader.exec_module(b)
TODAY=date(2026,12,19)

class KnowledgeTests(unittest.TestCase):
    def preview(self,s,d=TODAY):
        return b.build(s,d)
    def test_dependencies(self):
        b.verify_base()
    def test_registry_ids_and_schema(self):
        rows=b.registry()["sources"]; self.assertEqual(27,len(rows))
        ids=[x["id"] for x in rows]; self.assertEqual(len(ids),len(set(ids)))
        for r in rows:
            self.assertTrue(r["official_url"].startswith("https://"))
            self.assertEqual("2026-12-19",r["reviewed_on"])
            self.assertTrue(set(r["modules"]) <= set(b.RULES)|{"core"})
            date.fromisoformat(r["available_from"])
            if r["valid_until_exclusive"]:
                self.assertLess(r["available_from"],r["valid_until_exclusive"])
    def test_empty_input(self):
        with self.assertRaises(ValueError):self.preview(" ")
    def test_old_review_date_guard(self):
        with self.assertRaises(ValueError):self.preview("车",date(2025,8,1))
    def test_neutral_does_not_load_six_cards(self):
        p=self.preview("车身为白色。")
        self.assertEqual([],p["retrieval"]["knowledge_cards"])
        self.assertNotIn("ADAS45",p["retrieval"]["source_ids"])
        self.assertNotIn("PIPL",p["retrieval"]["source_ids"])
    def test_ota_ascii_word_boundary(self):
        self.assertNotIn("driving",b.selected_modules("Toyota Total")[0])
        self.assertIn("driving",b.selected_modules("OTA升级")[0])
    def test_l2_and_noa_adjacent_chinese(self):
        for s in ("L2级驾驶","NOA领航"):
            with self.subTest(s=s):self.assertIn("driving",b.selected_modules(s)[0])
    def test_negation_still_retrieves_but_not_legal_judgment(self):
        p=self.preview("当前车型不涉及辅助驾驶。")
        self.assertIn("driving",p["retrieval"]["modules"])
        self.assertIn("否定语义",p["request_preview"]["messages"][0]["content"])
        self.assertNotIn("substantive_risks",p)
    def test_general_safety_no_driver_source(self):
        self.assertNotIn("ADAS45",self.preview("车身安全性能")["retrieval"]["source_ids"])
    def test_mobile_phone_alias(self):
        for s in ("手机号","手机号码","联系电话","留资"):
            with self.subTest(s=s):
                p=self.preview(s)
                self.assertIn("PIPL",p["retrieval"]["source_ids"])
                self.assertIn("31-留资隐私与汽车数据.md",p["retrieval"]["knowledge_cards"])
    def test_privacy_and_vehicle_data_scope(self):
        p=self.preview("手机号预约")
        self.assertNotIn("AUTO_DATA",p["retrieval"]["source_ids"])
        self.assertIn("AUTO_DATA",self.preview("车内摄像与人脸识别")["retrieval"]["source_ids"])
        self.assertNotIn("car_data",b.selected_modules("车型定位为家用")[0])
    def test_internet_reference_loaded(self):
        p=self.preview("直播体验分享")
        self.assertIn("15-互联网广告.md",p["retrieval"]["inherited_references"])
        self.assertIn("20-广告行为与管理责任.md",p["retrieval"]["inherited_references"])
    def test_promotion_and_loan_loaded_separately(self):
        p=self.preview("抽奖")
        self.assertIn("14-促销有奖销售.md",p["retrieval"]["inherited_references"])
        self.assertNotIn("LOAN3",p["retrieval"]["source_ids"])
        self.assertIn("LOAN3",self.preview("年化贷款利率")["retrieval"]["source_ids"])
        self.assertIn("CASE-LOAN",self.preview("年化贷款利率")["retrieval"]["case_ids"])
    def test_warranty_source_and_case(self):
        p=self.preview("终身质保")
        self.assertIn("WARRANTY43",p["retrieval"]["source_ids"])
        self.assertIn("CASE-WARRANTY",p["retrieval"]["case_ids"])
        self.assertNotIn("CASE-WARRANTY",p["retrieval"]["source_ids"])
    def test_comparison_case_pending(self):
        p=self.preview("全球首发排名")
        self.assertIn("CITATION",p["retrieval"]["source_ids"])
        self.assertNotIn("CASE-COMPARE",p["retrieval"]["case_ids"])
        self.assertNotIn("CASE-EXTREME",p["retrieval"]["case_ids"])
        self.assertIn({"id":"CASE-COMPARE","reason":"full_page_pending_review"},p["retrieval"]["excluded"])
    def test_battery_transition(self):
        a=self.preview("电池安全",date(2026,6,30))["retrieval"]["source_ids"]
        z=self.preview("电池安全",date(2026,7,1))["retrieval"]["source_ids"]
        self.assertIn("GB38031-2020",a);self.assertNotIn("GB38031-2025",a)
        self.assertIn("GB38031-2025",z);self.assertNotIn("GB38031-2020",z)
    def test_future_trademark_version(self):
        a=self.preview("商标合作",date(2026,12,31))["retrieval"]["source_ids"]
        z=self.preview("商标合作",date(2027,1,1))["retrieval"]["source_ids"]
        self.assertIn("TM2019",a);self.assertNotIn("TM2026",a)
        self.assertIn("TM2026",z);self.assertNotIn("TM2019",z)
    def test_future_review_warning(self):
        p=self.preview("商标",date(2027,1,1))
        self.assertIn("正式使用需重新核验",p["request_preview"]["messages"][0]["content"])
    def test_guideline_publication_boundary(self):
        p=self.preview("首发",date(2026,6,11))
        self.assertNotIn("CITATION",p["retrieval"]["source_ids"])
        self.assertIn("CITATION",self.preview("首发",date(2026,6,12))["retrieval"]["source_ids"])
    def test_exact_section_selection(self):
        p=self.preview("电池安全")
        sections=p["retrieval"]["inherited_reference_sections"]["21-汽车营销专项.md"]
        self.assertNotIn("## 一、组合驾驶辅助功能",sections)
        self.assertIn("## 三、汽车性能、充电和权益承诺",sections)
        self.assertIn("## 一、组合驾驶辅助功能",self.preview("NOA辅助驾驶")["retrieval"]["inherited_reference_sections"]["21-汽车营销专项.md"])
    def test_standard_metadata_only(self):
        p=self.preview("续航和电池")
        text=p["request_preview"]["messages"][0]["content"]
        self.assertIn("GB/T 18386.1-2021",text)
        self.assertIn("official_metadata_only",text)
        self.assertIn("不能编造正文",text)
    def test_inherited_legal_corrections(self):
        p=self.preview("商标授权和电池安全")
        text=p["request_preview"]["messages"][0]["content"]
        self.assertNotIn("第二十六/二十八条",text)
        self.assertIn("第二十六条针对房地产",text)
        self.assertIn("未标记本身不构成违反一般义务",text)
        self.assertNotIn("只有在材料内部已经显示互相矛盾",text)
    def test_material_scope(self):
        self.assertIn("26-证据边界与材料完整性.md",self.preview("核心图片未OCR")["retrieval"]["inherited_references"])
    def test_same_schema_and_input_no_mutation(self):
        s="材料: 手机号 123；L2。\n不得更改。"
        p=self.preview(s)
        self.assertEqual("0.2.3-stability-r1",p["output_protocol"])
        self.assertEqual(hashlib.sha256(s.encode()).hexdigest(),p["input_sha256"])
        self.assertIn(s,p["request_preview"]["messages"][1]["content"])
        self.assertEqual(0,p["live_model_calls"])
    def test_all_30_frozen_inputs_hash_unchanged_and_build(self):
        m=json.loads((FROZEN/"v023-stability-r1/candidate-hashes.json").read_text())
        self.assertEqual(30,len(m["frozen_input_sha256"]))
        for id,h in m["frozen_input_sha256"].items():
            with self.subTest(id=id):
                p=FROZEN/"inputs"/f"{id}.txt"
                self.assertEqual(h,hashlib.sha256(p.read_bytes()).hexdigest())
                v=self.preview(p.read_text())
                self.assertEqual(h,v["input_sha256"])
                self.assertEqual(0,v["live_model_calls"])
                self.assertEqual(len(v["retrieval"]["source_ids"]),len(set(v["retrieval"]["source_ids"])))
    def test_dependency_modified_fail_closed(self):
        with patch.object(b,"BASE",K):
            with self.assertRaises(ValueError): b.verify_base()

if __name__=="__main__":unittest.main(verbosity=2)
