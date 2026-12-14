import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from importlib.util import module_from_spec, spec_from_file_location

ROOT = Path(__file__).resolve().parents[1]
spec = spec_from_file_location(
    "validate_output_v0222",
    ROOT / ".agents/skills/autoclaim-auto-review-v022/scripts/validate_output.py",
)
validate_output = module_from_spec(spec)
assert spec.loader
spec.loader.exec_module(validate_output)


class V0222RegressionTests(unittest.TestCase):
    def test_non_adas_safety_counterexample_rejects_miit_basis(self):
        source = (ROOT / "qa/inputs/N4.txt").read_text(encoding="utf-8")
        report = {
            "conclusion": "需修改",
            "summary": "普通汽车安全保证",
            "issues": [{
                "title": "安全保证",
                "category": "unconditional_safety_guarantee",
                "severity": "高",
                "quote": "本车绝对安全，任何交通事故都不会造成人员伤亡。",
                "reason": "无条件安全结果保证",
                "basis": "工信部45号通知附件1第一部分第（三）项",
                "action": "修改",
            }],
        }
        errors = validate_output.validate(source, report)
        self.assertTrue(any("driver-assistance-specific basis" in error for error in errors))

    def test_engineering_invalid_report_propagates_nonzero(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "source.txt"
            report = root / "report.json"
            source.write_text("普通汽车安全宣传。", encoding="utf-8")
            report.write_text(json.dumps({
                "conclusion": "需修改",
                "summary": "需修改",
                "issues": [{
                    "title": "工程故意失败",
                    "category": "not-an-enum",
                    "severity": "高",
                    "quote": "不存在的原文",
                    "reason": "测试",
                    "basis": "测试",
                    "action": "测试",
                }],
            }, ensure_ascii=False), encoding="utf-8")
            completed = subprocess.run([
                sys.executable,
                str(ROOT / ".agents/skills/autoclaim-auto-review-v022/scripts/validate_output.py"),
                str(source), str(report),
            ], capture_output=True, text=True, check=False)
            self.assertNotEqual(completed.returncode, 0)
            self.assertFalse(json.loads(completed.stdout)["passed"])


if __name__ == "__main__":
    unittest.main()
