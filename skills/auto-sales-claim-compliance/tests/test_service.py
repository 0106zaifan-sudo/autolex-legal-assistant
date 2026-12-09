"""HTTP workbench regression tests. All provider calls are mocked."""
import base64
import io
import json
import os
import unittest
from unittest.mock import patch

import pymupdf
from PIL import Image

import service


class ServiceTests(unittest.TestCase):
    def setUp(self):
        self.client = service.app.test_client()

    def submit(self, settings=None, text='', upload=None):
        data = {'settings': json.dumps(settings or {}), 'text': text}
        if upload:
            data['material'] = upload
        return self.client.post('/api/review', data=data, headers={'X-AutoClaim-Review':'1'})

    def test_text_json_html_and_conflicting_evidence(self):
        facts = [
            {'id':'match','kind':'range_km','value':800,'standard':'CLTC','product_model':'S'},
            {'id':'conflict','kind':'range_km','value':750,'standard':'CLTC','product_model':'S'},
            {'id':'no-standard','kind':'range_km','value':800,'product_model':'S'},
        ]
        evidence = [
            {'id':'partial','claim_quote':'800公里'}, {'id':'exact','claim_quote':'CLTC续航800公里'},
            {'id':'wrong-car','claim_quote':'CLTC续航800公里','product_model':'T'},
        ]
        r = self.submit({'material_id':'<b>demo</b>', 'product_model':'S',
                         'product_facts':facts, 'evidence':evidence}, 'CLTC续航800公里')
        self.assertEqual(r.status_code, 200)
        data = r.json
        finding = data['report']['findings'][0]
        self.assertEqual(finding['fact_check']['status'], 'numeric_conflict_pending_human_review')
        self.assertEqual(finding['fact_check']['fact_ids'], ['conflict'])
        self.assertEqual(finding['fact_check']['comparisons'][2]['status'], 'test_standard_mismatch_pending_review')
        self.assertEqual([e['id'] for e in finding['submitted_evidence']], ['exact'])
        self.assertNotIn('<b>demo</b>', data['readable_report'])
        self.assertNotIn('&lt;b&gt;demo&lt;/b&gt;', data['readable_report'])
        self.assertEqual(data['report']['material_id'], '<b>demo</b>')

    def test_review_files_and_records_are_bound_to_the_same_response(self):
        evidence = [{'id': 'DOC-A', 'claim_quote': 'CLTC续航800公里'}]
        settings = {'material_id': 'AD-A', 'evidence': evidence}
        a = self.submit(settings, upload=(io.BytesIO('CLTC续航800公里'.encode()), 'a.txt')).json
        b = self.submit({'material_id': 'AD-B'}, upload=(io.BytesIO('欢迎试驾'.encode()), 'b.txt')).json
        self.assertNotEqual(a['report']['report_id'], b['report']['report_id'])
        for response, filename, material, records in [(a, 'a.txt', 'AD-A', evidence), (b, 'b.txt', 'AD-B', [])]:
            report, html = response['report'], response['readable_report']
            self.assertEqual(report['material_filename'], filename)
            self.assertEqual(report['material_id'], material)
            self.assertEqual(report['evidence'], records)
            for expected in (report['report_id'], filename, '法务审查报告', '法务复核意见'):
                self.assertIn(expected, html)
            self.assertNotIn('证据不足', html)
            self.assertNotIn('材料编号', html)
        self.assertNotIn('DOC-A（待核验）', a['readable_report'])
        self.assertNotIn('DOC-A', b['readable_report'])

    def test_duplicate_registration_ids_keep_server_validation(self):
        response = self.submit({'evidence': [{'id': 'DOC-1'}, {'id': 'DOC-1'}]}, '欢迎试驾')
        self.assertEqual(response.status_code, 400)

    def test_native_pdf_demo_end_to_end(self):
        demo = self.client.get('/api/demo.pdf')
        self.assertEqual(demo.status_code, 200)
        response = self.submit(upload=(io.BytesIO(demo.data), 'demo.pdf'))
        self.assertEqual(response.status_code, 200)
        data = response.json
        report = data['report']
        self.assertEqual(report['finding_count'], 4)
        self.assertEqual(report['findings'][0]['risk'], 'high')
        self.assertEqual(report['visual_review']['page_sources'], ['pdf_text'])
        self.assertEqual(report['visual_review']['located_findings'], 4)
        page = data['pages'][0]
        raw, marked = [base64.b64decode(page[field]) for field in ('original_png', 'marked_png')]
        self.assertNotEqual(raw, marked)
        with Image.open(io.BytesIO(marked)) as png:
            self.assertEqual(png.format, 'PNG')
            self.assertEqual(png.size, (page['width'], page['height']))

    def test_pdf_with_scanned_page_reports_partial_coverage(self):
        with pymupdf.open(stream=service.demo_pdf(), filetype='pdf') as doc:
            doc.new_page()
            pdf = doc.tobytes()
        response = self.submit(upload=(io.BytesIO(pdf), 'mixed.pdf'))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json['report']['visual_review']['unread_pages'], [2])

    def test_cloud_consent_and_same_site_header(self):
        self.assertEqual(self.client.post('/api/review').status_code, 403)
        with patch.dict(os.environ, {'DASHSCOPE_API_KEY':'fake'}), patch('v03.qwen_extract') as model:
            self.assertEqual(self.submit({'semantic':True}, 'CLTC续航800公里').status_code, 400)
        model.assert_not_called()

    def test_text_provider_failure_preserves_local_report(self):
        with patch.dict(os.environ, {'DASHSCOPE_API_KEY':'fake'}), patch(
            'v03.qwen_extract', side_effect=RuntimeError('百炼接口返回 HTTP 403')
        ):
            response = self.submit({'semantic':True,'consent':True}, 'CLTC续航800公里')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json['report']['ai_status'], 'semantic_provider_failed_rules_fallback')
        self.assertNotIn('403', response.json['readable_report'])
        self.assertTrue(response.json['report']['warnings'])

    def test_image_upload_with_mocked_ocr_and_semantic_403(self):
        buffer = io.BytesIO()
        Image.new('RGB', (640, 320), 'white').save(buffer, format='PNG')
        buffer.seek(0)

        def recognized(page, _key, **_options):
            return service.visual.VisualPage(page.number, page.png, page.width, page.height, [
                {'text':'CLTC续航800公里','rect':[30, 20, 290, 55],'source':'qwen_ocr'},
            ], 'qwen_ocr')

        denied = RuntimeError('百炼接口返回 HTTP 403（服务端错误码：AccessDenied.Unpurchased）')
        with patch.dict(os.environ, {'DASHSCOPE_API_KEY':'test-placeholder'}), patch(
            'visual.ocr_page', side_effect=recognized
        ) as ocr, patch('v03.qwen_extract', side_effect=denied) as semantic:
            response = self.submit({'ocr':True,'semantic':True,'consent':True},
                                   upload=(buffer, 'poster.png'))
        ocr.assert_called_once()
        semantic.assert_called_once()
        self.assertEqual(response.status_code, 200)
        report = response.json['report']
        self.assertEqual(report['ai_status'], 'semantic_provider_failed_rules_fallback')
        self.assertEqual(report['visual_review']['page_sources'], ['qwen_ocr'])
        self.assertEqual(report['visual_review']['finding_locations']['F-001'][0]['rect'], [30,20,290,55])
        self.assertNotIn('test-placeholder', response.get_data(as_text=True))

    def test_ocr_dedup_keeps_numeric_disagreement_and_repeated_text_elsewhere(self):
        def word(text, y):
            return {'text':text,'rotate_rect':[200,y,250,35,0]}
        words = [word('低至19.9万', 75), word('低至１９．９万', 76),
                 word('低至199万', 75), word('低至19.9万', 150)]
        data = {'output':{'choices':[{'message':{'content':[{'ocr_result':{'words_info':words}}]}}]}}
        lines = service.visual._parse_ocr(data, 640, 320)
        self.assertEqual([line['text'] for line in lines], ['低至19.9万','低至199万','低至19.9万'])

    def test_rotated_pdf_bbox_follows_image(self):
        with pymupdf.open() as doc:
            page = doc.new_page(width=300, height=600)
            page.insert_text((35, 55), 'CLTC 800km', fontsize=15)
            page.set_rotation(90)
            pdf = doc.tobytes()
        page = service.visual.read_visual(pdf, 'rotated.pdf')[0]
        x0, y0, x1, y1 = page.lines[0]['rect']
        self.assertGreater(x0, page.width * 0.8)
        with Image.open(io.BytesIO(page.png)) as png:
            self.assertLess(png.convert('L').crop((x0, y0, x1, y1)).getextrema()[0], 200)

    def test_ai_only_category_is_review_priority_and_ignores_supplied_law(self):
        raw = json.dumps({'claims':[{'quote':'欢迎各位试驾','category':'absolute_term',
                                     'risk':'high','legal_bases':['invented']}]})
        claim = service.v03.parse_qwen_candidates(raw, '欢迎各位试驾。')[0]
        self.assertEqual(claim['risk'], 'needs_review')
        self.assertNotIn('invented', str(claim['legal_bases']))
