"""Regression tests for the separate V0.2.3 claim-level evaluator."""
from __future__ import annotations

import importlib.util
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("evaluate_v023", ROOT / "qa/evaluate_v023.py")
assert SPEC and SPEC.loader
evaluate_v023 = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(evaluate_v023)


class V023EvaluationTests(unittest.TestCase):
    def test_legacy_groups_do_not_score_absent_material_status_as_false(self):
        row = {
            "tp": 1,
            "fp": 1,
            "fn": 1,
            "material_status_correct": None,
            "tier_correct": 0,
            "tier_mismatch": 0,
            "quote_traceability": 1.0,
            "dimensions_complete": None,
            "summary_only_matches": 0,
        }
        aggregate = evaluate_v023.aggregate([row])
        self.assertIsNone(aggregate["material_status_accuracy"])
        self.assertIsNone(aggregate["dimension_coverage_rate"])

    def test_material_boundary_expectations_distinguish_input_scope_from_missing_business_evidence(self):
        self.assertEqual(evaluate_v023.EXPECTED_MATERIAL_STATUS["M08"], "材料部分缺失")
        self.assertEqual(evaluate_v023.EXPECTED_MATERIAL_STATUS["M22"], "关键图片或正文未识别")
        self.assertEqual(evaluate_v023.EXPECTED_MATERIAL_STATUS["M23"], "关键图片或正文未识别")
        self.assertEqual(evaluate_v023.EXPECTED_MATERIAL_STATUS["M24"], "材料完整")
        self.assertEqual(evaluate_v023.EXPECTED_MATERIAL_STATUS["M29"], "材料完整")


if __name__ == "__main__":
    unittest.main()
