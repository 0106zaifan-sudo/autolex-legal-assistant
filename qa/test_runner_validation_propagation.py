import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from importlib.util import module_from_spec, spec_from_file_location

ROOT = Path(__file__).resolve().parents[1]
spec = spec_from_file_location("run_qwen_v022", ROOT / "qa/run_qwen_v022.py")
run_qwen = module_from_spec(spec)
assert spec.loader
spec.loader.exec_module(run_qwen)


class RunnerValidationPropagationTests(unittest.TestCase):
    def test_validation_failure_is_not_counted_as_pass(self):
        status, exit_code = run_qwen.validation_outcome(1)
        self.assertEqual(status, "validation_failed")
        self.assertEqual(exit_code, 1)

    def test_success_validation_is_counted_as_pass(self):
        self.assertEqual(run_qwen.validation_outcome(0), ("ok", 0))

    def test_deliberately_invalid_report_returns_nonzero(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = root / "input.txt"
            report = root / "invalid.json"
            source.write_text("本车绝对安全。", encoding="utf-8")
            report.write_text(json.dumps({
                "conclusion": "需修改",
                "summary": "需修改后通过",
                "issues": [{
                    "title": "问题",
                    "category": "not-an-enum",
                    "severity": "高",
                    "quote": "不存在的原文",
                    "reason": "问题",
                    "basis": "规则",
                    "action": "修改",
                }],
            }, ensure_ascii=False), encoding="utf-8")
            completed = subprocess.run([
                sys.executable,
                str(ROOT / ".agents/skills/autoclaim-auto-review-v022/scripts/validate_output.py"),
                str(source),
                str(report),
            ], capture_output=True, text=True, check=False)
            self.assertNotEqual(completed.returncode, 0)
            self.assertFalse(json.loads(completed.stdout)["passed"])


if __name__ == "__main__":
    unittest.main()
