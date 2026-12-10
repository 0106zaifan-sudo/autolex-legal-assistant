"""Keep genuinely OCR-extracted poster fine print in the human-readable output.

No classification of legal sufficiency is made from the source note alone.
"""
import io
import json
import pathlib
import sys
import unittest
from unittest.mock import patch

from PIL import Image

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]

import service
import visual


class SourceNoteTests(unittest.TestCase):
    def test_source_note_coordinates_preserved(self):
        regions = [
            {'page': 1, 'text': '*数据来自小米汽车实验室，背景图为广告示意',
             'rect': [710, 830, 1060, 855], 'source': 'qwen_ocr',
             'start': 25, 'end': 50},
            {'page': 1, 'text': 'XIAOMI YU7 Pro', 'rect': [100, 200, 300, 220],
             'source': 'qwen_ocr', 'start': 0, 'end': 14},
        ]
        notes = visual.extracted_source_notes(regions)
        self.assertEqual(len(notes), 1)
        self.assertEqual(notes[0]['rect'], regions[0]['rect'])
        self.assertEqual(notes[0]['text'], regions[0]['text'])
        self.assertEqual(notes[0]['span'], {'start': 25, 'end': 50})
        self.assertEqual(notes[0]['status'], 'extracted_source_note_pending_human_review')

    def test_no_disclosure_inferred_from_number_or_caption(self):
        lines = [
            {'page': 1, 'text': '835km', 'rect': [100, 100, 320, 180],
             'source': 'qwen_ocr', 'start': 0, 'end': 5},
            {'page': 1, 'text': '96.3kWh CLTC续航', 'rect': [100, 190, 300, 220],
             'source': 'qwen_ocr', 'start': 6, 'end': 20},
        ]
        self.assertEqual(visual.extracted_source_notes(lines), [])

    def test_flask_review_html_shows_note_without_fake_visual_analysis(self):
        source = io.BytesIO()
        Image.new('RGB', (1080, 860), '#eef3ee').save(source, format='PNG')

        def real_result_adapter(page, _key, **_opts):
            return visual.VisualPage(page.number, page.png, page.width,
                                     page.height, [
                {'text': 'XIAOMI YU7', 'rect': [110, 220, 270, 244],
                 'source': 'qwen_ocr'},
                {'text': '835km', 'rect': [110, 260, 330, 335],
                 'source': 'qwen_ocr'},
                {'text': '96.3kWh CLTC续航', 'rect': [110, 348, 310, 373],
                 'source': 'qwen_ocr'},
                {'text': '*数据来自小米汽车实验室，背景图为广告示意',
                 'rect': [720, 828, 1055, 849], 'source': 'qwen_ocr'},
            ], 'qwen_ocr')

        with patch.dict('os.environ', {'DASHSCOPE_API_KEY': 'non-secret-local-test'}), patch(
            'visual.ocr_page', side_effect=real_result_adapter
        ):
            response = service.app.test_client().post(
                '/api/review',
                data={
                    'settings': json.dumps({'ocr': True, 'consent': True}),
                    'material': (io.BytesIO(source.getvalue()), 'sample.png')
                },
                headers={'X-AutoClaim-Review': '1'}
            )
        self.assertEqual(response.status_code, 200, response.get_data(as_text=True)[:500])
        output = response.get_json()
        report = output['report']
        self.assertEqual(len(report['claims']), 1)
        self.assertEqual(report['ai_status'], 'disabled')
        self.assertEqual(report['visual_review']['page_sources'], ['qwen_ocr'])
        self.assertFalse(report['visual_review']['complete_graphic_semantic_review'])
        self.assertEqual(len(report['visual_review']['source_notes']), 1)
        html = output['readable_report']
        self.assertIn('查看原图小字说明', html)
        self.assertIn('数据来自小米汽车实验室', html)
        self.assertIn('是否清晰可见', html)
        self.assertNotIn('待补充证明', html)


if __name__ == '__main__':
    unittest.main()
