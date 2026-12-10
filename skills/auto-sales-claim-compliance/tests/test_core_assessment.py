"""Structured assessment, attachment provenance and HTTP report regressions."""
from __future__ import annotations

import io
import json
import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

import pymupdf
from werkzeug.test import EnvironBuilder

import service
from scripts.visual import VisualPage, analyze_visual
from v03 import parse_qwen_candidates, run_pipeline

ROOT = Path(__file__).resolve().parents[1]
HEADER = {'X-AutoClaim-Review': '1'}


def fact(kind, value, **metadata):
    return {'id': 'F-EXT', 'kind': kind, 'value': value, 'product_model': '星海', **metadata}


class CoreAssessmentTests(unittest.TestCase):
    def review(self, text, **settings):
        return run_pipeline({'text': text, **settings})

    def test_independent_amounts_and_cross_sentence_qualifications(self):
        text = '🚙CLTC续航：\n715公里，活动价27.8万元。该价格仅限分期购车。首付4.2万元。'
        report = self.review(text)
        claims = report['claims']
        self.assertEqual([c['metric']['value'] for c in claims], [715, 278000, 42000])
        for claim in claims:
            self.assertEqual(text[claim['span']['start']:claim['span']['end']], claim['quote'])
            for q in claim['qualifiers']:
                self.assertEqual(text[q['span']['start']:q['span']['end']], q['quote'])
        self.assertIn('分期购车', {q['quote'] for q in claims[1]['qualifiers']})
        self.assertEqual(claims[2]['metric']['price_kind'], 'down_payment')
        self.assertFalse(claims[2]['qualifiers'])

    def test_numeric_conflict_requires_same_scope(self):
        a = self.review('车型：星海\n配置：远行版\n续航640公里。（按WLTC工况测试。）',
                        product_facts=[fact('range_km', 600, standard='WLTC', configuration='远行版')])
        self.assertEqual(a['claims'][0]['outcome'], 'fact_conflict')
        self.assertEqual(a['claims'][0]['fact_check']['comparisons'][0]['value'], 600)
        self.assertIn('AD-8', a['claims'][0]['issues'][0]['legal_basis_ids'])
        b = self.review('车型：星海\n配置：远行版\n续航640公里。（按WLTC工况测试。）',
                        product_facts=[fact('range_km', 600, standard='WLTC', configuration='标准版')])
        self.assertEqual(b['claims'][0]['fact_check']['status'], 'condition_scope_mismatch_pending_review')

    def test_range_threshold_and_intervals_are_not_exact_claims(self):
        payload = {'product_model': '星海', 'product_facts': [fact('range_km', 680, standard='CLTC')]}
        lower = self.review('CLTC续航超过650公里。', **payload)['claims'][0]
        self.assertEqual(lower['fact_check']['status'], 'numeric_bound_consistent_unverified')
        interval = self.review('CLTC续航620至700公里。', **payload)['claims'][0]
        self.assertEqual(interval['metric']['value'], 620)
        self.assertEqual(interval['metric']['upper_value'], 700)
        self.assertEqual(interval['fact_check']['status'], 'condition_scope_mismatch_pending_review')

    def test_multiple_model_sections_use_their_own_scopes(self):
        result = self.review('车型：星海\nCLTC续航650公里\n车型：潮汐\nCLTC续航600公里',
                             product_facts=[fact('range_km', 650, standard='CLTC')])
        a, b = result['claims']
        self.assertEqual(a['fact_check']['status'], 'numeric_match_unverified')
        self.assertEqual(b['scope']['product_model'], '潮汐')
        self.assertEqual(b['fact_check']['status'], 'product_scope_mismatch_pending_review')

    def test_price_basis_and_conditions_do_not_create_false_conflicts(self):
        report = self.review('到手价22.9万元。仅限贷款购车。', product_model='星海', product_facts=[
            fact('price_yuan', 252000, id='MSRP', price_kind='list_price'),
            fact('price_yuan', 240000, id='CASH', price_kind='net_price', conditions='全款购车'),
            fact('price_yuan', 239000, id='LOAN', price_kind='net_price', conditions='仅限贷款购车'),
        ])
        finding = report['claims'][0]
        self.assertEqual(finding['fact_check']['fact_ids'], ['LOAN'])
        self.assertEqual([c['status'] for c in finding['fact_check']['comparisons']], [
            'condition_scope_mismatch_pending_review', 'condition_scope_mismatch_pending_review',
            'numeric_conflict_pending_human_review'])
        self.assertEqual(finding['outcome'], 'fact_conflict')

    def test_charging_compares_matching_soc_and_converts_hours(self):
        report = self.review('快充SOC从10%至75%。在该充电区间，用时0.4小时。', product_model='星海',
                             product_facts=[fact('charge_minutes', 30, id='SAME', soc_start=10, soc_end=75),
                                            fact('charge_minutes', 25, id='OTHER', soc_start=15, soc_end=80)])
        claim, = report['claims']
        self.assertEqual(claim['metric']['value'], 24)
        self.assertEqual(claim['fact_check']['fact_ids'], ['SAME'])
        self.assertEqual(claim['fact_check']['comparisons'][1]['status'], 'condition_scope_mismatch_pending_review')

    def test_charge_gain_remains_one_structured_claim(self):
        report = self.review('充电10分钟，增加续航400公里。', product_model='星海',
                             product_facts=[fact('range_km', 700)])
        charge, = report['claims']
        self.assertEqual(charge['metric']['charge_range_km'], 400)
        self.assertEqual(report['findings'][0]['claim_id'], report['findings'][1]['claim_id'])
        # A charge gain in km is not an SOC interval. The duplicate claim
        # still collapses to one structured claim; missing test conditions
        # are now surfaced as wording risk alongside the proof gap.
        self.assertEqual(charge['outcome'], 'wording_risk')
        self.assertEqual([issue['type'] for issue in charge['issues']],
                         ['wording_risk', 'evidence_insufficient'])

    def test_driving_disclaimer_does_not_cross_pdf_page(self):
        pages = [VisualPage(i, b'', 1, 1, [{'text': text, 'rect': None, 'source': 'pdf_native'}], 'pdf_text')
                 for i, text in enumerate(['旗舰版全自动驾驶。', '本功能仅为 L2 级辅助驾驶。'], 1)]
        with patch('scripts.visual.annotate_page', return_value=b''):
            r = analyze_visual({'text': ''}, pages)['report']
        self.assertEqual(r['findings'][0]['risk'], 'needs_review')
        self.assertFalse(r['findings'][0]['qualifiers'])

    def test_wording_and_no_issue_are_distinct_from_evidence(self):
        a = self.review('这款车号称绝对安全。')
        self.assertEqual(a['assessment']['outcome'], 'wording_risk')
        self.assertEqual([issue['type'] for issue in a['claims'][0]['issues']], ['wording_risk', 'evidence_insufficient'])
        b = self.review('该车支持L2组合驾驶辅助，驾驶员须观察道路并随时接管。')
        self.assertEqual(b['assessment']['outcome'], 'no_issue_found')
        self.assertEqual(b['claims'][0]['outcome'], 'no_issue_found')
        self.assertTrue(b['human_review_required'])
        self.assertEqual(b['finding_count'], 0)

    def test_checked_citation_is_not_implied_by_a_bare_number(self):
        bare = self.review('CLTC续航560公里')['claims'][0]
        cited = self.review('根据试验报告，CLTC续航560公里')['claims'][0]
        self.assertNotIn('AD-11', {ref['id'] for ref in bare['legal_bases']})
        self.assertIn('AD-11', {ref['id'] for ref in cited['legal_bases']})

    def test_qwen_duplicate_text_requires_exact_position_and_cannot_restore_warning(self):
        text = '不可无人驾驶。该版本提供无人驾驶。'
        accepted = text.rindex('无人驾驶')
        response = {'claims': [
            {'quote': '无人驾驶', 'category': 'driving_automation', 'start': 2, 'end': 6},
            {'quote': '无人驾驶', 'category': 'driving_automation', 'start': accepted, 'end': accepted + 4},
            {'quote': '无人驾驶', 'category': 'driving_automation', 'start': accepted, 'end': accepted + 5},
        ]}
        candidates = parse_qwen_candidates(json.dumps(response), text)
        self.assertEqual([c['span']['start'] for c in candidates], [accepted])
        self.assertEqual(candidates[0]['risk'], 'needs_review')

    def test_cli_accepts_offline_evidence(self):
        result = subprocess.run(
            [sys.executable, str(ROOT / 'scripts/run_review.py')],
            input=json.dumps({'text': '欢迎到店体验。'}, ensure_ascii=False),
            encoding='utf-8', capture_output=True, check=True,
        )
        self.assertEqual(json.loads(result.stdout)['assessment']['outcome'], 'no_issue_found')


class SupportingMaterialsTests(unittest.TestCase):
    def setUp(self):
        self.client = service.app.test_client()

    def post(self, text='WLTC续航640公里', settings=None, **uploads):
        return self.client.post('/api/review', headers=HEADER, data={
            'text': text, 'settings': json.dumps(settings or {'product_model': '星海'}), **uploads
        })

    def test_optional_attachment_and_advertisement_requirement(self):
        report = self.post().json['report']
        self.assertEqual(report['assessment']['outcome'], 'evidence_insufficient')
        self.assertEqual(report['attachments'], [])
        self.assertEqual(self.post(text='', evidence_files=(io.BytesIO(b'test'), 'test.txt')).status_code, 400)

    def test_multipart_both_roles_and_report_agreement(self):
        prose = '车型：星海\n测试工况：WLTC\n续航里程：620公里\n'.encode()
        csv = 'kind,value,standard,product_model\nrange_km,640,WLTC,星海\n'.encode()
        response = self.post(product_fact_files=(io.BytesIO(csv), 'spec.csv'),
                             evidence_files=(io.BytesIO(prose), '<lot>.md'))
        self.assertEqual(response.status_code, 200)
        data = response.json
        report = data['report']
        self.assertEqual([d['role'] for d in report['attachments']], ['product_facts', 'evidence'])
        self.assertEqual(report['product_facts'], [])
        self.assertEqual(report['evidence'], [])
        self.assertEqual(report['findings'][0]['outcome'], 'fact_conflict')
        comparison = report['claims'][0]['evidence_relations'][1]
        self.assertEqual(comparison['source_location']['line'], 3)
        self.assertEqual(comparison['source_location']['quote'], '续航里程：620公里')
        brief = data['reports']['business_brief']
        detailed = data['reports']['legal_detailed']
        self.assertEqual(detailed, data['readable_report'])
        for html in (brief, detailed):
            self.assertIn(report['report_id'], html)  # hidden metadata for cross-file traceability
        self.assertEqual(brief, detailed)  # backwards-compatible single-report aliases
        self.assertIn('宣传合规审核报告', detailed)
        self.assertIn('对应原文', detailed)
        self.assertIn('法律风险', detailed)
        self.assertIn('查看事实对照', detailed)
        self.assertIn('中华人民共和国广告法', detailed)
        self.assertNotIn('业务审核意见', detailed)
        self.assertNotIn('修改建议', detailed)
        self.assertNotIn('证据不足', detailed)
        self.assertIn('C-001', detailed)  # machine attribute, not visible text
        self.assertNotIn('<lot>', detailed)

    def test_mixed_and_scanned_pdf_remain_visible(self):
        with pymupdf.open() as document:
            page = document.new_page()
            page.insert_text((72, 72), '车型：星海\nWLTC续航620公里', fontname='china-s')
            document.new_page()
            mixed = document.tobytes()
        with pymupdf.open() as document:
            document.new_page()
            scanned = document.tobytes()
        response = self.post(evidence_files=[(io.BytesIO(mixed), 'mixed.pdf'), (io.BytesIO(scanned), 'scan.pdf')])
        self.assertEqual(response.status_code, 200)
        report = response.json['report']
        self.assertEqual([a['status'] for a in report['attachments']], ['partial', 'no_text'])
        self.assertEqual(report['attachments'][0]['unread_pages'], [2])
        self.assertEqual(report['extracted_facts'][0]['source_location']['page'], 1)
        self.assertNotIn('审核范围说明', response.json['reports']['business_brief'])
        self.assertTrue(response.json['report']['attachments'])

    def test_bad_documents_and_wrong_scope_do_not_block_review_or_prove_claim(self):
        files = [(io.BytesIO(b'{not valid JSON}'), 'invalid.json'),
                 (io.BytesIO('车型：雪松\nWLTC续航620公里'.encode()), 'other.txt'),
                 (io.BytesIO(b'placeholder'), 'photo.jpg')]
        response = self.post(evidence_files=files)
        self.assertEqual(response.status_code, 200)
        report = response.json['report']
        self.assertEqual([a['status'] for a in report['attachments']], ['unreadable', 'extracted', 'unreadable'])
        self.assertEqual(report['claims'][0]['outcome'], 'evidence_insufficient')
        self.assertEqual(report['claims'][0]['fact_check']['status'], 'product_scope_mismatch_pending_review')

    def test_attachment_fingerprint_binds_raw_bytes_and_settings(self):
        def post(value=None, settings=None, name='spec.txt', field='product_fact_files'):
            files = {} if value is None else {field: (io.BytesIO(f'车型：星海\nWLTC续航{value}公里'.encode()), name)}
            return self.post(settings=settings, **files).json['report']

        a, repeat = post(620), post(620)
        self.assertEqual(a['input_fingerprint'], repeat['input_fingerprint'])
        self.assertNotEqual(a['report_id'], repeat['report_id'])
        for changed in (post(640), post(), post(620, name='renamed.txt'),
                        post(620, field='evidence_files'), post(620, settings={'product_model': '新车型'})):
            self.assertNotEqual(a['input_fingerprint'], changed['input_fingerprint'])
            self.assertNotEqual(a['report_id'], changed['report_id'])
        self.assertEqual(self.post().headers['Cache-Control'], 'no-store')

    def test_id_collisions_and_valid_but_unusable_records(self):
        table = [{"kind": "range_km", "value": 621, "standard": "WLTC", "product_model": "星海"},
                 {"kind": "range_km", "value": True}, {"kind": "charge_minutes", "value": -2}]
        response = self.post(settings={'product_model': '星海',
                                      'evidence': [{'id': 'AUTO-DOC-001'}],
                                      'product_facts': [{'id': 'AUTO-FACT-001'}]},
                             product_fact_files=(io.BytesIO(json.dumps(table).encode()), 'facts.json'))
        report = response.json['report']
        self.assertEqual(report['attachments'][0]['id'], 'AUTO-DOC-002')
        self.assertEqual(report['extracted_facts'][0]['id'], 'AUTO-FACT-002')
        self.assertIn('2 条记录', report['warnings'][0])

    def test_attachment_material_does_not_enter_model_input(self):
        with patch.dict('os.environ', {'DASHSCOPE_API_KEY': 'synthetic'}), patch('v03.qwen_extract', return_value=[]) as qwen:
            r = self.post(settings={'product_model': '星海', 'semantic': True, 'consent': True},
                          evidence_files=(io.BytesIO('车型：星海\nWLTC续航620公里\n仅存于附件的短语'.encode()), 'private.txt'))
        self.assertEqual(r.status_code, 200)
        self.assertEqual(qwen.call_args.args, ('WLTC续航640公里',))
        self.assertNotIn('仅存于附件的短语', r.get_data(as_text=True))

    def test_optional_model_limit_preserves_valid_local_review(self):
        settings = {'semantic': True, 'consent': True}
        with patch.dict('os.environ', {'DASHSCOPE_API_KEY': 'synthetic'}), patch('v03.qwen_extract') as model:
            response = self.post('欢迎到店。' * 2401 + 'WLTC续航640公里。', settings)
        self.assertEqual(response.status_code, 200)
        model.assert_not_called()
        self.assertEqual(response.json['report']['ai_status'], 'semantic_input_limit_rules_fallback')
        self.assertNotIn('12000', response.json['reports']['business_brief'])
        self.assertTrue(response.json['report']['warnings'])

    def test_visual_advertisement_and_evidence_upload_combine(self):
        response = self.post(settings={'product_model': '示例电动车 Pro'},
                             material=(io.BytesIO(service.demo_pdf()), 'ad.pdf'),
                             evidence_files=(io.BytesIO('车型：示例电动车 Pro\nCLTC续航790公里'.encode()), 'facts.txt'))
        self.assertEqual(response.status_code, 200)
        report = response.json['report']
        self.assertEqual(report['findings'][1]['outcome'], 'fact_conflict')
        self.assertEqual(len(report['visual_review']['claim_locations']), 4)

    def test_attachment_limits(self):
        too_many = [(io.BytesIO(b'a'), f'file-{i}.txt') for i in range(7)]
        self.assertEqual(self.post(evidence_files=too_many).status_code, 400)
        self.assertEqual(self.post(evidence_files=(io.BytesIO(b''), 'empty.txt')).status_code, 400)
        builder = EnvironBuilder(path='/api/review', method='POST', headers=HEADER, data={
            'text': 'WLTC续航640公里',
            'evidence_files': (io.BytesIO(b'x' * (4 * 1024 * 1024 + 1)), 'big.txt'),
        })
        try:
            environment = builder.get_environ()
            with environment['wsgi.input']:
                response = self.client.open(environment)
        finally:
            builder.close()
        self.assertEqual(response.status_code, 400)
