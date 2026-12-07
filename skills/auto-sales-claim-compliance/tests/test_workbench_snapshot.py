"""Regression for retaining reports after a draft changes (Work QA P1)."""
import unittest

from workbench import review_input_signature


class SnapshotBindingTests(unittest.TestCase):
    def setUp(self):
        self.base = {'text': 'CLTC续航800公里', 'material_id': 'DEMO-001',
                     'product_model': '示例电动车', 'channel': '海报 / 物料',
                     'facts_text': '[{"id":"FACT-01","kind":"range_km","value":750}]'}

    def test_input_change_invalidates_cached_review_signature(self):
        original = review_input_signature(self.base, use_ai=False, model='qwen-plus')
        for field, value in [
            ('text', '欢迎光临展厅'), ('material_id', 'AC-NEW'),
            ('product_model', '其他车型'), ('channel', '销售话术'),
            ('facts_text', '[]'),
        ]:
            changed = dict(self.base, **{field: value})
            with self.subTest(field=field):
                self.assertNotEqual(original, review_input_signature(changed, use_ai=False, model='qwen-plus'))

    def test_review_mode_and_model_change_invalidate_signature(self):
        original = review_input_signature(self.base, use_ai=False, model='qwen-plus')
        self.assertNotEqual(original, review_input_signature(self.base, use_ai=True, model='qwen-plus'))
        self.assertNotEqual(original, review_input_signature(self.base, use_ai=False, model='qwen-turbo'))

    def test_same_input_is_deterministic(self):
        a = review_input_signature(self.base, use_ai=False, model='qwen-plus')
        b = review_input_signature(dict(reversed(list(self.base.items()))), use_ai=False, model='qwen-plus')
        self.assertEqual(a, b)
