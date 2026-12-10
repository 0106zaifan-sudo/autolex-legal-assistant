"""The report uses emphasis only as escaped typography, never as analysis."""
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from risk_emphasis import emphasize_risk


class RiskEmphasisTests(unittest.TestCase):
    def test_amounts_and_critical_terms_bold_without_changing_text(self):
        original = "仅需 19.9 万元，指定金融分期方案；权益期限为 5 年。"
        rendered = str(emphasize_risk(original))
        self.assertIn('<strong class="risk-keyword">19.9 万元</strong>', rendered)
        self.assertIn('<strong class="risk-keyword">指定金融分期方案</strong>', rendered)
        self.assertIn('<strong class="risk-keyword">5 年</strong>', rendered)
        self.assertEqual(rendered.replace('<strong class="risk-keyword">', '').replace('</strong>', ''), original)

    def test_untrusted_html_always_escaped(self):
        original = '<img src=x onerror=alert(1)>绝对安全 & 零事故'
        rendered = str(emphasize_risk(original))
        self.assertNotIn('<img', rendered)
        self.assertIn('&lt;img', rendered)
        self.assertIn('&amp;', rendered)
        self.assertIn('<strong class="risk-keyword">绝对安全</strong>', rendered)
        self.assertIn('<strong class="risk-keyword">零事故</strong>', rendered)

    def test_no_keywords_no_markup(self):
        self.assertEqual(str(emphasize_risk('尚需人工复核。')), '尚需人工复核。')


if __name__ == "__main__":
    unittest.main()
