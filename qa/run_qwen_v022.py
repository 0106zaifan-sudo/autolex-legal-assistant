#!/usr/bin/env python3
"""Run independent Qwen Code v0.2.2 sessions with one fixed schema and prompt."""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CLI = Path("/tmp/autoclaim-qwen-cli/node_modules/.bin/qwen")
QWEN_HOME = Path("/tmp/autoclaim-qwen-data")
SCHEMA = ROOT / "qa/report-v022.schema.json"
SKILL = ROOT / ".agents/skills/autoclaim-auto-review-v022"


def validation_outcome(validation_exit: int) -> tuple[str, int]:
    """Return the externally visible status and exit code for validation."""
    if validation_exit == 0:
        return "ok", 0
    return "validation_failed", validation_exit or 1


def run_one(case_id: str, run_number: int = 1) -> int:
    suffix = f"{case_id}-run{run_number}"
    raw_path = ROOT / "qa/sessions-v0.2.2" / f"{suffix}.stream"
    err_path = ROOT / "qa/sessions-v0.2.2" / f"{suffix}.err"
    raw_path.parent.mkdir(parents=True, exist_ok=True)
    prompt = (
        f"/autoclaim-auto-review-v022 独立审核 qa/inputs/{case_id}.txt。"
        "先实际读取当前 Skill 的 SKILL.md、其指向的通用参考文件和汽车专项 references/21、22、23，"
        "完整执行原版四阶段。只根据输入材料陈述事实，按当前 JSON Schema 通过 structured_output 提交最终 JSON，"
        "不要输出 Markdown，不要把 issues 序列化成字符串。提交前再次核对法源事实适用性：只有输入明确出现 L2、L3、组合驾驶辅助、辅助驾驶、自动驾驶或智能网联事实时，才可在 basis 中引用工信部45号通知附件1；普通汽车安全或事故结果宣传应使用广告法一般条款，不得反推驾驶辅助系统。"
    )
    environment = dict(os.environ)
    environment["QWEN_HOME"] = str(QWEN_HOME)
    command = [
        str(CLI), "-m", "qwen3.5-plus", "-o", "stream-json",
        "--json-schema", f"@{SCHEMA}", "--approval-mode", "yolo",
        "--allowed-tools", "read_file", "--max-tool-calls", "100", "-p", prompt,
    ]
    with raw_path.open("w", encoding="utf-8") as raw, err_path.open("w", encoding="utf-8") as err:
        completed = subprocess.run(command, cwd=ROOT, env=environment, stdout=raw, stderr=err, check=False)
    report = None
    for line in raw_path.read_text(encoding="utf-8").splitlines():
        event = json.loads(line)
        if event.get("type") == "result" and event.get("subtype") == "success":
            report = json.loads(event["result"])
    if report is None:
        error_text = err_path.read_text(encoding="utf-8")[-1000:]
        raw_text = raw_path.read_text(encoding="utf-8")[-2000:]
        print(json.dumps({"case": case_id, "run": run_number, "status": "error", "exit": completed.returncode, "stderr": error_text, "tail": raw_text}, ensure_ascii=False), flush=True)
        return 1
    report_path = ROOT / "qa/results-v0.2.2" / f"{suffix}.raw.json"
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    normalized_path = ROOT / "qa/results-v0.2.2" / f"{suffix}.json"
    changes_path = ROOT / "qa/results-v0.2.2" / f"{suffix}.changes.json"
    subprocess.run([
        sys.executable, str(SKILL / "scripts/normalize_output.py"),
        str(ROOT / "qa/inputs" / f"{case_id}.txt"), str(report_path), str(normalized_path), "--changes", str(changes_path),
    ], check=True)
    checked = subprocess.run([
        sys.executable, str(SKILL / "scripts/validate_output.py"),
        str(ROOT / "qa/inputs" / f"{case_id}.txt"), str(normalized_path),
    ], capture_output=True, text=True, check=False)
    (ROOT / "qa/results-v0.2.2" / f"{suffix}.validation.json").write_text(checked.stdout, encoding="utf-8")
    summary = json.loads(normalized_path.read_text(encoding="utf-8"))
    status, propagated_exit = validation_outcome(checked.returncode)
    issues = summary.get("issues", [])
    if not isinstance(issues, list):
        issues = []
    print(json.dumps({
        "case": case_id,
        "run": run_number,
        "status": status,
        "counted_as_pass": status == "ok",
        "exit": completed.returncode,
        "conclusion": summary.get("conclusion"),
        "issues": [[i.get("category"), i.get("severity")] for i in issues if isinstance(i, dict)],
        "validation_exit": checked.returncode,
    }, ensure_ascii=False), flush=True)
    return propagated_exit


def main() -> int:
    if len(sys.argv) < 2:
        raise SystemExit("usage: run_qwen_v022.py CASE [CASE ...]")
    failures = 0
    for case_id in sys.argv[1:]:
        runs = 3 if case_id == "X05" else 1
        for run_number in range(1, runs + 1):
            failures += run_one(case_id, run_number)
            if failures:
                return failures
    return failures


if __name__ == "__main__":
    raise SystemExit(main())
