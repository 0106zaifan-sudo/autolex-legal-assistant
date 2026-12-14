#!/usr/bin/env python3
"""Run the R03/R04 and legacy safety/benefit regressions in the experiment copy."""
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
MATERIAL_ROOT = ROOT / "qa/business-materials"
INPUT_ROOT = ROOT / "qa/inputs"
SESSION_ROOT = ROOT / "qa/sessions-v022-rc1-fix"
RESULT_ROOT = ROOT / "qa/results-v022-rc1-fix"

CASES = {
    "R03": MATERIAL_ROOT / "R03/clean-input.txt",
    "R04": MATERIAL_ROOT / "R04/clean-input.txt",
    "X09": INPUT_ROOT / "X09.txt",
    "N4": INPUT_ROOT / "N4.txt",
    "X05": INPUT_ROOT / "X05.txt",
    "N3": INPUT_ROOT / "N3.txt",
}


def run_one(case_id: str, source: Path, run_number: int) -> int:
    suffix = f"{case_id}-run{run_number}"
    SESSION_ROOT.mkdir(parents=True, exist_ok=True)
    RESULT_ROOT.mkdir(parents=True, exist_ok=True)
    stream_path = SESSION_ROOT / f"{suffix}.stream"
    err_path = SESSION_ROOT / f"{suffix}.err"
    prompt = (
        f"/autoclaim-auto-review-v022 独立审核 {source}。"
        "读取该输入文件、当前 Skill 的 SKILL.md、通用 references 及汽车专项 references/21、22、23，完整执行原版四阶段。"
        "只根据输入材料陈述事实，不把测试人员的评价当成广告事实。"
        "区分有条件的事故经济损失承担/服务保障与车辆永不碰撞、绝对安全、零事故的无条件结果保证；安全兜底不能仅因含有‘安全’二字列为 unconditional_safety_guarantee。"
        "城市领航辅助或领航辅助驾驶是功能名称，但没有 L2/L3 等级或超范围能力表述时，不要自动生成 ability_overclaim。"
        "如果同一材料已经给出安全兜底的适用条件、承担范围和兑现机制且没有相反事实，不要因主文案简短而生成风险；‘免费’与‘无赔付额度上限’不是同一维度，不要仅凭两词判定冲突。"
        "行业首个、首创、首次属于可能需要证明的先后顺序事实；缺少依据时表述为待核验，不直接认定违反广告法第九条第三项或已经虚假；不要把未核实的执法指南写成首个当然违法的独立依据。"
        "普通汽车安全/事故结果宣传没有驾驶辅助事实时，basis 不得出现工信部45号通知或附件1，只能引用广告法一般条款。"
        "同一赠送保养或服务权益的车型、期限、次数冲突只能输出一个 benefit_terms_conflict，不得拆成 promotion_eligibility_conflict。"
        "按当前 JSON Schema 使用 structured_output 提交 JSON，不输出 Markdown，不把 issues 序列化成字符串。"
    )
    env = dict(os.environ)
    env["QWEN_HOME"] = str(QWEN_HOME)
    command = [
        str(CLI), "-m", "qwen3.5-plus", "-o", "stream-json",
        "--json-schema", f"@{SCHEMA}", "--approval-mode", "yolo",
        "--allowed-tools", "read_file", "--max-tool-calls", "100", "-p", prompt,
    ]
    with stream_path.open("w", encoding="utf-8") as stream, err_path.open("w", encoding="utf-8") as err:
        completed = subprocess.run(command, cwd=ROOT, env=env, stdout=stream, stderr=err, check=False)

    report = None
    for line in stream_path.read_text(encoding="utf-8").splitlines():
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        if event.get("type") == "result" and event.get("subtype") == "success":
            report = json.loads(event["result"])
    if report is None:
        print(json.dumps({
            "case": case_id, "run": run_number, "status": "model_error",
            "model_exit": completed.returncode,
            "stderr_tail": err_path.read_text(encoding="utf-8")[-1200:],
        }, ensure_ascii=False), flush=True)
        return 1

    raw_path = RESULT_ROOT / f"{suffix}.raw.json"
    normalized_path = RESULT_ROOT / f"{suffix}.json"
    changes_path = RESULT_ROOT / f"{suffix}.changes.json"
    validation_path = RESULT_ROOT / f"{suffix}.validation.json"
    raw_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    subprocess.run([
        sys.executable, str(SKILL / "scripts/normalize_output.py"),
        str(source), str(raw_path), str(normalized_path), "--changes", str(changes_path),
    ], check=True)
    checked = subprocess.run([
        sys.executable, str(SKILL / "scripts/validate_output.py"),
        str(source), str(normalized_path),
    ], capture_output=True, text=True, check=False)
    validation_path.write_text(checked.stdout, encoding="utf-8")
    final = json.loads(normalized_path.read_text(encoding="utf-8"))
    validation = json.loads(checked.stdout)
    issues = final.get("issues", []) if isinstance(final.get("issues", []), list) else []
    status = "ok" if checked.returncode == 0 else "validation_failed"
    print(json.dumps({
        "case": case_id,
        "run": run_number,
        "status": status,
        "counted_as_pass": status == "ok",
        "model_exit": completed.returncode,
        "validation_exit": checked.returncode,
        "conclusion": final.get("conclusion"),
        "issues": [[i.get("category"), i.get("severity")] for i in issues if isinstance(i, dict)],
        "validation_problems": validation.get("problems", []),
    }, ensure_ascii=False), flush=True)
    return 0 if checked.returncode == 0 else checked.returncode


def main() -> int:
    cases = sys.argv[1:] or list(CASES)
    failures = 0
    for case_id in cases:
        if case_id not in CASES:
            raise SystemExit(f"unknown case: {case_id}")
        runs = 3 if case_id == "X05" else 1
        for run_number in range(1, runs + 1):
            failures += run_one(case_id, CASES[case_id], run_number)
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
