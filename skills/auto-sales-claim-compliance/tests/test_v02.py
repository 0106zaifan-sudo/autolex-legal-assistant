import json
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from review import review  # noqa: E402
from evidence_matrix import build_matrix, markdown  # noqa: E402
from evaluate import evaluate  # noqa: E402


class V02Tests(unittest.TestCase):
    def test_negated_driving_warning(self):
        self.assertEqual(review({'text': '请勿将辅助驾驶视为自动驾驶。'})['overall_risk'], 'no_rule_hit')

    def test_educational_driving_context(self):
        self.assertEqual(review({'text': '本次培训介绍自动驾驶与辅助驾驶的区别。'})['overall_risk'], 'no_rule_hit')

    def test_denial_of_self_driving_capability(self):
        self.assertEqual(review({'text': '本车不具备自动驾驶功能。'})['overall_risk'], 'no_rule_hit')

    def test_denial_of_unattended_operation(self):
        self.assertEqual(review({'text': '本车不支持无人驾驶。'})['overall_risk'], 'no_rule_hit')

    def test_negated_safety_guarantee(self):
        self.assertEqual(review({'text': '我们不承诺100%安全，也无法保证零事故。'})['overall_risk'], 'no_rule_hit')

    def test_superlative_ranking_not_tier(self):
        cats = [f['category'] for f in review({'text': '行业第一梯队的产品力。'})['findings']]
        self.assertNotIn('market_ranking', cats)

    def test_chinese_numeral_range_claim(self):
        cats = [f['category'] for f in review({'text': '续航八百公里。'})['findings']]
        self.assertIn('range_and_performance', cats)

    def test_charge_time_claim(self):
        cats = [f['category'] for f in review({'text': '只需20分钟充电至80%。'})['findings']]
        self.assertIn('charging_performance', cats)

    def test_charge_and_range_claim(self):
        cats = [f['category'] for f in review({'text': '充电10分钟，增加续航400公里。'})['findings']]
        self.assertEqual(set(cats), {'charging_performance', 'range_and_performance'})

    def test_scope_mismatch_evidence(self):
        p = {'material_id':'TEST', 'product_model':'车型A', 'text':'CLTC续航800公里',
             'evidence':[{'id':'X1','claim_quote':'CLTC续航800公里','product_model':'车型B'}]}
        r = build_matrix(p)
        self.assertEqual(r['rows'][0]['evidence_status'], 'scope_mismatch_pending_check')
        self.assertTrue(r['human_review_required'])

    def test_evidence_provided_cannot_approve(self):
        p={'text':'CLTC续航800公里', 'evidence':[{'id':'R1', 'claim_quote':'CLTC续航800公里', 'verified':True}]}
        row=build_matrix(p)['rows'][0]
        self.assertEqual(row['evidence_status'], 'submitted_unverified')
        self.assertEqual(row['human_decision'], 'pending')

    def test_no_evidence_defaults_missing(self):
        self.assertEqual(build_matrix({'text':'行业第一'})['rows'][0]['evidence_status'], 'not_submitted')

    def test_no_rule_hit_never_auto_approves(self):
        r=build_matrix({'text':'欢迎试驾。'})
        self.assertTrue(r['human_review_required'])
        self.assertEqual(len(r['rows']),0)

    def test_markdown_cell_escapes(self):
        r=build_matrix({'material_id':'A|B', 'text':'最佳|车型'})
        self.assertIn('A\\|B', markdown(r))
        self.assertIn('最佳', markdown(r))

    def test_seed_cases_are_explicitly_provisional(self):
        data=json.loads((ROOT/'evals'/'seed_cases.json').read_text(encoding='utf-8'))
        res=evaluate(data)
        self.assertIn('provisional',res['label_status'])
        self.assertEqual(res['total_cases'],42)
        self.assertGreater(res['category_tp'],20)
        self.assertGreater(res['category_fn'],0)

    def test_evaluator_rejects_duplicate_case_ids(self):
        with self.assertRaisesRegex(ValueError,'duplicate case ID'):
            evaluate({'cases':[{'id':'A','text':'欢迎','expected_categories':[]},
                               {'id':'A','text':'欢迎','expected_categories':[]}]})

    def test_evaluator_rejects_empty_dataset(self):
        with self.assertRaisesRegex(ValueError,'cannot be empty'):
            evaluate({'cases':[]})

if __name__ == '__main__':
    unittest.main()
