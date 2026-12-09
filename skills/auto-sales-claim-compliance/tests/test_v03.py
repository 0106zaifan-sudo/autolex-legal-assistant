"""V0.3 semantic candidate, safe Qwen parsing and evidence comparisons."""
import json
import pathlib
import sys
import unittest
from unittest.mock import patch

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from v03 import (DEFAULT_QWEN_URL, parse_qwen_candidates, qwen_extract,
                 run_pipeline, local_semantic_candidates, check_facts)
from evaluate import evaluate


class FakeResponse:
    def __init__(self, content):
        self.content = content
    def __enter__(self):
        return self
    def __exit__(self, *args):
        return False
    def read(self, size=-1):
        return self.content


class V03Tests(unittest.TestCase):
    def pipeline(self, text, **kwargs):
        return run_pipeline({'text': text, 'material_id': 'SYN-03', **kwargs})

    def test_unattended_driving_promise(self):
        self.assertIn('driving_automation', [x['category'] for x in self.pipeline('驾驶位可全程无人值守。')['findings']])

    def test_sleeping_driving_promise(self):
        self.assertIn('driving_automation', [x['category'] for x in self.pipeline('辅助驾驶完全接管开车，人可以睡觉。')['findings']])

    def test_charging_kilometers(self):
        self.assertIn('charging_performance', [x['category'] for x in self.pipeline('电池充电5分钟可跑200公里。')['findings']])

    def test_price_suffix(self):
        self.assertIn('pricing_and_promotion', [x['category'] for x in self.pipeline('本车19.9万元起售。')['findings']])

    def test_comparative_performance(self):
        self.assertIn('comparative_performance', [x['category'] for x in self.pipeline('同级竞品加速慢30%。')['findings']])

    def test_sales_top_three(self):
        self.assertIn('market_ranking', [x['category'] for x in self.pipeline('销量稳居前三。')['findings']])

    def test_negative_automation_warning(self):
        self.assertEqual(self.pipeline('不要以为本产品是全自动驾驶。')['finding_count'], 0)

    def test_rule_mode_does_not_call_qwen(self):
        with patch('v03.qwen_extract', side_effect=AssertionError('should not call AI')):
            r = self.pipeline('销量稳居前三。')
        self.assertEqual(r['ai_status'], 'disabled')

    def test_matches_do_not_verify_facts(self):
        r = self.pipeline('CLTC续航800公里', product_model='车A',
            product_facts=[{'id':'F01','kind':'range_km','value':800,'standard':'CLTC','product_model':'车A','approved': True}])
        self.assertEqual(r['findings'][0]['fact_check']['status'], 'numeric_match_unverified')
        self.assertTrue(r['human_review_required'])
        self.assertFalse(r['product_facts_verified'])

    def test_conflicting_numeric_fact(self):
        r = self.pipeline('CLTC续航800公里', product_model='车A',
            product_facts=[{'id':'F01','kind':'range_km','value':750,'standard':'CLTC','product_model':'车A'}])
        self.assertEqual(r['findings'][0]['fact_check']['status'], 'numeric_conflict_pending_human_review')

    def test_scope_mismatch_not_numeric_conflict(self):
        r = self.pipeline('CLTC续航800公里', product_model='车A',
            product_facts=[{'id':'F01','kind':'range_km','value':750,'standard':'CLTC','product_model':'车B'}])
        self.assertEqual(r['findings'][0]['fact_check']['status'], 'product_scope_mismatch_pending_review')

    def test_standard_mismatch_no_invalid_comparison(self):
        r = self.pipeline('CLTC续航800公里', product_facts=[{'id':'F1','kind':'range_km','value':800,'standard':'WLTC'}])
        self.assertEqual(r['findings'][0]['fact_check']['status'], 'test_standard_mismatch_pending_review')

    def test_price_yuan_converted_from_wan(self):
        r = self.pipeline('限时价低至19.9万元', product_facts=[{'id':'P1','kind':'price_yuan','value':199000}])
        self.assertEqual(r['findings'][0]['fact_check']['status'], 'numeric_match_unverified')

    def test_invalid_fact_objects_rejected(self):
        with self.assertRaises(ValueError):
            self.pipeline('欢迎试驾', product_facts=['a'])

    def test_model_fabricated_quote_discarded(self):
        text = 'L2辅助驾驶，驾驶员必须保持关注。'
        raw = json.dumps({'claims':[{'quote':'全自动驾驶','category':'driving_automation'}]})
        self.assertEqual(parse_qwen_candidates(raw, text), [])

    def test_model_duplicate_quote_discarded(self):
        raw = json.dumps({'claims':[{'quote':'充电5分钟跑200公里','category':'charging_performance'}]})
        self.assertEqual(parse_qwen_candidates(raw, '充电5分钟跑200公里。充电5分钟跑200公里。'), [])

    def test_model_invalid_category_and_warning_ignored(self):
        raw = json.dumps({'claims':[{'quote':'不要以为本产品是全自动驾驶','category':'driving_automation'},
                                   {'quote':'不要以为本产品是全自动驾驶','category':'delete_all_data'}]})
        self.assertEqual(parse_qwen_candidates(raw, '不要以为本产品是全自动驾驶。'), [])

    def test_model_cannot_restore_negated_driving_overclaim(self):
        text = '仅提供组合驾驶辅助，不能作为自动驾驶使用。'
        for quote in ('自动驾驶', '不能作为自动驾驶使用'):
            with self.subTest(quote=quote):
                raw = json.dumps({'claims': [{'quote': quote, 'category': 'driving_automation'}]})
                self.assertEqual(parse_qwen_candidates(raw, text), [])

    def test_model_unknown_schema_fails_closed(self):
        with self.assertRaises(ValueError):
            parse_qwen_candidates('[{"quote":"最佳"}]', '最佳')

    def test_qwen_mock_transport_no_network(self):
        text='示例汽车驾驶位无人值守。'
        called=[]
        def fake(req, timeout):
            called.append((req.full_url, req.headers['Authorization'], timeout))
            result={'choices':[{'message':{'content':json.dumps({'claims':[{'quote':'驾驶位无人值守','category':'driving_automation'}]})}}]}
            return FakeResponse(json.dumps(result).encode('utf8'))
        result=qwen_extract(text,api_key='unit-test-secret', transport=fake)
        self.assertEqual(result[0]['quote'], '驾驶位无人值守')
        self.assertEqual(result[0]['source'], 'qwen_candidate')
        self.assertEqual(called[0][0], DEFAULT_QWEN_URL)
        self.assertTrue(called[0][1].endswith('unit-test-secret'))

    def test_qwen35_semantic_json_mode_disables_thinking(self):
        observed = []
        def fake(req, timeout):
            observed.append(json.loads(req.data))
            return FakeResponse(json.dumps({'choices': [{'message': {'content': '{"claims":[]}'}}]}).encode())
        qwen_extract('销售广告样例。', api_key='unit-test-secret', model='qwen3.5-plus', transport=fake)
        self.assertEqual(observed[0]['model'], 'qwen3.5-plus')
        self.assertIs(observed[0]['enable_thinking'], False)
        self.assertEqual(observed[0]['response_format'], {'type': 'json_object'})

    def test_bad_endpoint_rejected_before_request(self):
        with self.assertRaises(ValueError):
            qwen_extract('销售文案', api_key='x', endpoint='http://localhost:8000/chat/completions')

    def test_no_key_no_api_call(self):
        with self.assertRaises(ValueError):
            qwen_extract('销售文案', api_key='')

    def test_model_enabled_missing_key_fails_explicitly(self):
        with self.assertRaises(ValueError):
            run_pipeline({'text':'欢迎试驾'},use_qwen=True, api_key='')

    def test_pipeline_qwen_augments_not_overwrites(self):
        text='最佳配置，驾驶位支持无人值守。'
        fake=json.dumps({'claims':[{'quote':'驾驶位支持无人值守','category':'driving_automation'}]})
        def transport(req, timeout):
            return FakeResponse(json.dumps({'choices':[{'message':{'content':fake}}]}).encode('utf8'))
        r=run_pipeline({'text': text}, use_qwen=True, api_key='fake', transport=transport)
        self.assertIn('absolute_term',{f['category'] for f in r['findings']})
        self.assertIn('driving_automation',{f['category'] for f in r['findings']})
        self.assertEqual(r['ai_status'], 'candidate_extraction_only')

    def test_seed_regressions_fewer_misses_than_v02(self):
        data=json.loads((ROOT/'evals'/'seed_cases.json').read_text(encoding='utf8'))
        matches=0
        for case in data['cases']:
            pred={f['category'] for f in self.pipeline(case['text'])['findings']}
            matches+=pred==set(case['expected_categories'])
        self.assertGreaterEqual(matches, 40)


if __name__ == '__main__':
    unittest.main()


class ProviderErrorCodeTests(unittest.TestCase):
    def test_bailian_403_exposes_code_only_and_not_raw_sensitive_message(self):
        import io
        import urllib.error
        def denied(req, timeout):
            body = json.dumps({'code':'AccessDenied.Unpurchased',
                               'message':'account denied: sk-do-not-leak-private-key'}).encode()
            raise urllib.error.HTTPError(req.full_url,403,'Forbidden',{},io.BytesIO(body))
        with self.assertRaisesRegex(RuntimeError,'AccessDenied.Unpurchased') as ctx:
            qwen_extract('测试宣传主张',api_key='synthetic-private',transport=denied)
        self.assertNotIn('sk-do-not-leak',str(ctx.exception))
        self.assertNotIn('synthetic-private',str(ctx.exception))

    def test_bailian_error_unknown_body_not_echoed(self):
        import io
        import urllib.error
        def denied(req, timeout):
            raise urllib.error.HTTPError(req.full_url,403,'Forbidden',{},io.BytesIO(b'<html>sensitive</html>'))
        with self.assertRaisesRegex(RuntimeError,'unknown') as ctx:
            qwen_extract('测试宣传主张',api_key='synthetic-private',transport=denied)
        self.assertNotIn('sensitive',str(ctx.exception))
