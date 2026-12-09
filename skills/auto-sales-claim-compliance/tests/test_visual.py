"""No billable calls. OCR and vision responses are synthetic mocks."""
import io
import json
import pathlib
import sys
import unittest
from unittest.mock import patch

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from visual import (read_visual, text_and_spans, match_findings, annotate_page, analyze_visual,
                    _parse_ocr, _validate_ocr_endpoint, ocr_page, VisualPage, analyze_visual_with_fallback)
from PIL import Image
import fitz


def sample_png():
    img = Image.new('RGB', (640, 320), 'white')
    buff = io.BytesIO()
    img.save(buff, format='PNG')
    return buff.getvalue()


class FakeResponse:
    def __init__(self, content): self.content = content
    def __enter__(self): return self
    def __exit__(self, *args): return False
    def read(self, n=-1): return self.content


class VisualTests(unittest.TestCase):
    def test_image_needs_explicit_ocr(self):
        pages = read_visual(sample_png(), 'ad.png')
        self.assertEqual(pages[0].origin, 'unrecognized_image')
        self.assertEqual(text_and_spans(pages)[0], '')
        with self.assertRaisesRegex(ValueError, 'OCR'):
            analyze_visual({'material_id':'TEST'}, pages)

    def test_fake_extension_not_pdf(self):
        with self.assertRaises(ValueError): read_visual(b'garbage', 'pretend.pdf')

    def test_empty_and_large_rejected(self):
        with self.assertRaises(ValueError): read_visual(b'', 'ad.jpg')
        with self.assertRaises(ValueError): read_visual(b'x'* (12*1024*1024+1), 'ad.jpg')

    def test_unaccepted_extension(self):
        with self.assertRaises(ValueError): read_visual(sample_png(), 'ad.docx')

    def test_invalid_image_detected(self):
        with self.assertRaises(ValueError): read_visual(b'not really image', 'ad.png')

    def test_pdf_text_has_measured_coordinates(self):
        doc = fitz.open()
        page = doc.new_page(width=600, height=400)
        page.insert_text((50, 80), 'CLTC 800km', fontsize=24)
        data=doc.tobytes()
        doc.close()
        pages = read_visual(data, 'a.pdf')
        self.assertEqual(pages[0].origin,'pdf_text')
        source, refs = text_and_spans(pages)
        self.assertIn('CLTC 800km',source)
        self.assertTrue(refs[0]['rect'][0] > 0)
        self.assertEqual(refs[0]['page'], 1)

    def test_pdf_page_limit(self):
        doc = fitz.open()
        for _ in range(7): doc.new_page()
        data=doc.tobytes(); doc.close()
        with self.assertRaisesRegex(ValueError, '限制'): read_visual(data,'a.pdf')

    def test_pdf_without_text_awaits_ocr(self):
        doc=fitz.open();doc.new_page();data=doc.tobytes();doc.close()
        self.assertEqual(read_visual(data,'a.pdf')[0].origin, 'unrecognized_image')

    def test_ocr_response_locates_lines(self):
        data={'output':{'choices':[{'message':{'content':[{'ocr_result':{'words_info':[
              {'text':'CLTC续航800公里','rotate_rect':[200,90,250,35,0]}
        ]}}]}}]}}
        lines=_parse_ocr(data,640,320)
        self.assertEqual(lines[0]['text'],'CLTC续航800公里')
        self.assertEqual(lines[0]['rect'],[75,72,325,108])
        self.assertEqual(lines[0]['source'],'qwen_ocr')

    def test_no_spurious_box_if_ocr_no_coordinates(self):
        data={'output':{'choices':[{'message':{'content':[{'ocr_result':{'words_info':[
            {'text':'CLTC续航800公里'}]}}]}}]}}
        self.assertEqual(_parse_ocr(data,640,320),[])

    def test_reject_unapproved_endpoint(self):
        for url in ['https://attacker.example/api/v1/services/aigc/multimodal-generation/generation',
                    'http://dashscope.aliyuncs.com/api/v1/services/aigc/multimodal-generation/generation',
                    'https://dashscope.aliyuncs.com@evil.example/api/v1/services/aigc/multimodal-generation/generation']:
            with self.assertRaises(ValueError): _validate_ocr_endpoint(url)

    def test_image_line_overlap_marked(self):
        page=VisualPage(1,sample_png(),640,320,[{'text':'CLTC续航800公里','rect':[25,70,280,100], 'source':'qwen_ocr'}],'qwen_ocr')
        text,refs = text_and_spans([page]);self.assertEqual(text,'CLTC续航800公里')
        f={'id':'F-001','quote':'续航800','risk':'medium', 'span':{'start':4,'end':9}}
        mapped,unmatched=match_findings([f],refs)
        self.assertEqual(len(mapped['F-001']),1);self.assertEqual(unmatched,[])
        output=annotate_page(page,[f],mapped)
        self.assertNotEqual(output,page.png)

    def test_disconnected_claim_unlocated(self):
        page=VisualPage(1,sample_png(),640,320,[{'text':'欢迎试驾','rect':[1,2,40,20], 'source':'qwen_ocr'}],'qwen_ocr')
        _, refs=text_and_spans([page])
        mapped,missing=match_findings([{'id':'F-001','span':{'start':10,'end':12}}],refs)
        self.assertEqual(mapped,{})
        self.assertEqual(missing,['F-001'])

    def test_local_pipeline_uses_original_quotes_and_no_remote(self):
        page=VisualPage(1,sample_png(),640,320,[{'text':'CLTC续航800公里', 'rect':[25,70,300,100],'source':'qwen_ocr'}],'qwen_ocr')
        with patch('v03.qwen_extract',side_effect=AssertionError('must not call remote')):
            result=analyze_visual({'material_id':'DEMO','product_facts':[]},[page])
        report=result['report']
        self.assertEqual(report['version'],'0.4.0')
        self.assertTrue(report['human_review_required'])
        self.assertGreaterEqual(report['finding_count'],1)
        self.assertEqual(report['visual_review']['located_findings'],report['finding_count'])
        self.assertFalse(report['visual_review']['complete_graphic_semantic_review'])

    def test_ocr_requires_key_before_network(self):
        page=read_visual(sample_png(),'a.png')[0]
        with self.assertRaises(ValueError): ocr_page(page, '')

    def test_ocr_mock_success(self):
        page=read_visual(sample_png(),'a.png')[0]
        sample={'output':{'choices':[{'message':{'content':[{'ocr_result':{'words_info':[
            {'text':'最佳车型','rotate_rect':[170,50,200,40,0]}
        ]}}]}}]}}
        def transport(req, timeout):
            raw=json.loads(req.data)
            self.assertEqual(raw['model'], 'qwen3.5-ocr')
            self.assertEqual(raw['parameters']['ocr_options']['task'],'advanced_recognition')
            self.assertIn('data:image/png;base64,', raw['input']['messages'][0]['content'][0]['image'])
            return FakeResponse(json.dumps(sample).encode())
        result=ocr_page(page,'synthetic-token',transport=transport)
        self.assertEqual(result.origin,'qwen_ocr')
        self.assertEqual(result.lines[0]['text'],'最佳车型')

    def test_bad_ocr_no_boxes_fails_closed(self):
        page=read_visual(sample_png(),'a.png')[0]
        bad={'output':{'choices':[{'message':{'content':[{'text':'最佳车型'}]}}]}}
        with self.assertRaisesRegex(RuntimeError,'坐标'):
            ocr_page(page,'fake', transport=lambda req,timeout: FakeResponse(json.dumps(bad).encode()))


if __name__=='__main__': unittest.main()

class VisionRelationTests(unittest.TestCase):
    def setUp(self):
        from visual import VisualPage
        self.page = VisualPage(1, sample_png(), 640, 320, [
            {'text':'真正的全自动驾驶', 'rect':[50,40,420,80], 'source':'qwen_ocr'},
            {'text':'仅为L2级辅助驾驶，驾驶员须随时接管', 'rect':[70,250,470,270], 'source':'qwen_ocr'},
        ], 'qwen_ocr')

    def test_quote_grounded_vision_pair(self):
        from visual import parse_visual_observations
        raw=json.dumps({'observations':[{'type':'disclaimer_visibility',
                            'headline':'真正的全自动驾驶',
                            'disclaimer':'仅为L2级辅助驾驶，驾驶员须随时接管'}]})
        r=parse_visual_observations(raw,self.page)
        self.assertEqual(len(r),1)
        self.assertEqual(r[0]['headline_rect'],[50,40,420,80])
        self.assertIn('human_review',r[0]['status'])

    def test_fabricated_disclaimer_discarded(self):
        from visual import parse_visual_observations
        raw=json.dumps({'observations':[{'type':'disclaimer_visibility',
                            'headline':'真正的全自动驾驶','disclaimer':'官方认证L5全自动驾驶'}]})
        self.assertEqual(parse_visual_observations(raw,self.page),[])

    def test_unauthorized_model_endpoint_rejected(self):
        from visual import qwen_visual_relations
        with self.assertRaises(ValueError):
            qwen_visual_relations(self.page,'fake',endpoint='https://attacker.example/v1/chat/completions')

    def test_mock_vision_api_with_actual_dataurl(self):
        from visual import qwen_visual_relations
        response={'choices':[{'message':{'content':json.dumps({'observations':[
                   {'type':'possible_qualification_conflict','headline':'真正的全自动驾驶',
                    'disclaimer':'仅为L2级辅助驾驶，驾驶员须随时接管'}
                ]},ensure_ascii=False)}}]}
        def transport(req,timeout):
            body=json.loads(req.data)
            self.assertEqual(body['model'],'qwen3-vl-plus')
            self.assertTrue(body['messages'][1]['content'][1]['image_url']['url'].startswith('data:image/png;base64,'))
            return FakeResponse(json.dumps(response,ensure_ascii=False).encode())
        self.assertEqual(len(qwen_visual_relations(self.page,'fake',transport=transport)),1)

class SemanticFallbackTests(unittest.TestCase):
    def setUp(self):
        self.page=VisualPage(1,sample_png(),640,320,[
            {'text':'L2辅助驾驶，全自动驾驶', 'rect':[25,70,300,100], 'source':'qwen_ocr'},
        ],'qwen_ocr')

    def test_semantic_403_preserves_ocr_and_rule_annotations(self):
        with patch('v03.qwen_extract', side_effect=RuntimeError('百炼接口返回 HTTP 403，模型权限不足')) as remote:
            result=analyze_visual_with_fallback({'material_id':'T','product_facts':[]},
                                                [self.page],use_qwen=True,api_key='fake')
        remote.assert_called_once()
        r=result['report']
        self.assertEqual(r['ai_status'],'semantic_provider_failed_rules_fallback')
        self.assertEqual(r['semantic_mode'],'rules_only_after_semantic_provider_failure')
        self.assertTrue(r['visual_review']['semantic_fallback'])
        self.assertGreater(r['finding_count'],0)
        self.assertGreater(r['visual_review']['located_findings'],0)
        self.assertTrue(r['human_review_required'])
        self.assertEqual(len(result['annotated_pages']),1)

    def test_semantic_failure_without_ai_request_still_errors(self):
        with patch('visual.analyze_visual',side_effect=RuntimeError('意外的本地处理错误')):
            with self.assertRaisesRegex(RuntimeError, '本地处理错误'):
                analyze_visual_with_fallback({'material_id':'T'},[self.page],use_qwen=True)

    def test_missing_api_key_remains_explicit_error(self):
        with self.assertRaisesRegex(ValueError,'DASHSCOPE_API_KEY'):
            analyze_visual_with_fallback({'material_id':'T'},[self.page],use_qwen=True,api_key='')


class CrossLineAdTests(unittest.TestCase):
    def test_l2_footnote_escalates_full_auto_headline(self):
        from v03 import run_pipeline
        copy = "真正的全自动驾驶\n示例电动车 PRO\nCLTC续航800公里\n* 仅为L2级辅助驾驶，驾驶员须随时接管。"
        report = run_pipeline({'text': copy})
        items = [f for f in report['findings'] if f['category'] == 'driving_automation']
        self.assertTrue(items)
        self.assertEqual(items[0]['risk'], 'high')
        self.assertIn('限定语', items[0]['reason'])
        self.assertTrue(report['human_review_required'])

    def test_unqualified_full_auto_stays_context_review(self):
        from v03 import run_pipeline
        report = run_pipeline({'text': '某测试车实现全自动驾驶。'})
        items = [f for f in report['findings'] if f['category'] == 'driving_automation']
        self.assertEqual(items[0]['risk'], 'needs_review')

    def test_negated_headline_does_not_escalate(self):
        from v03 import run_pipeline
        report = run_pipeline({'text': '本车并非全自动驾驶。\n仅为L2级辅助驾驶。'})
        self.assertFalse(any(f['category'] == 'driving_automation' for f in report['findings']))


class MixedPDFOCRTests(unittest.TestCase):
    def setUp(self):
        from visual import merge_native_and_ocr
        self.merge=merge_native_and_ocr
        self.png=sample_png()
        self.native=VisualPage(1,self.png,640,320,[
            {'text':'CLTC续航800公里','rect':[15,20,300,55],'source':'pdf_native'}
        ],'pdf_text')

    def test_embedded_image_ocr_adds_nonduplicate_line(self):
        recognized=VisualPage(1,self.png,640,320,[
            {'text':'真正的全自动驾驶','rect':[25,100,350,140],'source':'qwen_ocr'}
        ],'qwen_ocr')
        page=self.merge(self.native,recognized)
        self.assertEqual(page.origin,'pdf_text_plus_qwen_ocr')
        self.assertEqual(len(page.lines),2)
        output=analyze_visual({'material_id':'MIXED'},[page])
        cats={f['category'] for f in output['report']['findings']}
        self.assertIn('driving_automation',cats)
        self.assertIn('range_and_performance',cats)
        self.assertEqual(output['report']['visual_review']['located_findings'],2)

    def test_same_position_identical_line_not_duplicated(self):
        recognized=VisualPage(1,self.png,640,320,[
            {'text':'CLTC 续航 800 公里','rect':[17,21,310,56],'source':'qwen_ocr'}
        ],'qwen_ocr')
        page=self.merge(self.native,recognized)
        self.assertEqual(len(page.lines),1)
        self.assertEqual(page.lines[0]['source'],'pdf_native')

    def test_conflicting_reading_not_silently_discarded(self):
        recognized=VisualPage(1,self.png,640,320,[
            {'text':'CLTC续航900公里','rect':[15,20,300,55],'source':'qwen_ocr'}
        ],'qwen_ocr')
        page=self.merge(self.native,recognized)
        self.assertEqual(len(page.lines),2)
        self.assertEqual({x['source'] for x in page.lines},{'pdf_native','qwen_ocr'})

    def test_mismatched_page_rejected(self):
        recognized=VisualPage(2,self.png,640,320,[], 'qwen_ocr')
        with self.assertRaisesRegex(ValueError,'页码'):
            self.merge(self.native,recognized)

    def test_unrecognized_origin_cannot_be_merged(self):
        recognized=VisualPage(1,self.png,640,320,[], 'model_generated')
        with self.assertRaisesRegex(ValueError,'原始页面'):
            self.merge(self.native,recognized)
