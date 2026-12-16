#!/usr/bin/env python3
"""Run independent Qwen calls for V0.2.3, preserving every attempt.

The default concurrency is three. A complete model response is never called
again merely because legal content or deterministic validation failed.
"""
from __future__ import annotations

import argparse
import concurrent.futures
import datetime as dt
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
BENCHMARK = ROOT / "qa/real-market-benchmark-20261216"
ENDPOINT = "https://dashscope.aliyuncs.com/compatible-mode/v1/chat/completions"
MODEL = "qwen4-max"
MAX_TOKENS = 8000


def utc_now() -> str:
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def extract_content(raw: dict) -> str:
    try:
        content = raw["choices"][0]["message"]["content"]
        return content if isinstance(content, str) else json.dumps(content, ensure_ascii=False)
    except (KeyError, IndexError, TypeError):
        return ""


def parse_json_object(text: str) -> dict | None:
    stripped = text.strip()
    if stripped.startswith("```"):
        stripped = re.sub(r"^```(?:json)?\s*", "", stripped, flags=re.I)
        stripped = re.sub(r"\s*```$", "", stripped)
    try:
        value = json.loads(stripped)
        return value if isinstance(value, dict) else None
    except json.JSONDecodeError:
        return None


def call_is_complete(run_dir: Path) -> bool:
    try:
        call = json.loads((run_dir / "call.json").read_text(encoding="utf-8"))
        raw = json.loads((run_dir / "raw.json").read_text(encoding="utf-8"))
        response = (run_dir / "response.txt").read_text(encoding="utf-8")
        return (
            call.get("http_status") == 200
            and call.get("curl_exit") == 0
            and call.get("api_error") is None
            and bool(response.strip())
            and raw.get("choices", [{}])[0].get("finish_reason") != "length"
            and parse_json_object(response) is not None
        )
    except (OSError, json.JSONDecodeError, IndexError, AttributeError):
        return False


def next_attempt(run_dir: Path) -> int:
    attempts = run_dir / "attempts"
    numbers = []
    if attempts.exists():
        for path in attempts.iterdir():
            if path.is_dir() and path.name.isdigit():
                numbers.append(int(path.name))
    return max(numbers, default=0) + 1


def archive_current(run_dir: Path, reason: str) -> Path | None:
    names = (
        "request.json", "raw.json", "response.txt", "call.json",
        "report.json", "normalized.json", "normalization-changes.json",
        "validation.json",
    )
    existing = [run_dir / name for name in names if (run_dir / name).exists()]
    if not existing:
        return None
    destination = run_dir / "attempts" / f"{next_attempt(run_dir):02d}"
    destination.mkdir(parents=True, exist_ok=True)
    for path in existing:
        shutil.move(str(path), str(destination / path.name))
    (destination / "archive-reason.txt").write_text(reason + "\n", encoding="utf-8")
    return destination


def conditional_reference_names(source: str) -> list[str]:
    names = [
        "00-广告定性.md", "01-广告形式合规.md", "02-政治与公共价值.md",
        "03-虚假与误导.md", "04-绝对化用语.md", "05-格式条款与消费者权益.md",
        "06-不正当竞争.md", "21-汽车营销专项.md", "22-汽车广告审查去重与输出.md",
        "23-跨模型输出适配.md",
    ]
    if re.search(r"价格|金融|0息|费率|贷款|购置税|补贴|权益|定金|保险|优惠|手机号码|隐私|Cookie|预约", source, re.I):
        names += ["14-促销有奖销售.md", "25-金融权益与隐私.md"]
    if re.search(r"代言|合作|授权|联名|Qwen|芯片|品牌|第一|首创|全球|Euro|引证", source, re.I):
        names += ["16-代言与推荐.md", "17-商标与专利.md", "24-第三方合作授权与代言.md"]
    if re.search(r"图片|视频|正文|OCR|动态|电耗|续航|充电|SOC|公里|kWh|度", source, re.I):
        names += ["26-证据边界与材料完整性.md"]
    return list(dict.fromkeys(names))

def skill_system(skill_root: Path, source: str, version: str) -> str:
    if version == "baseline":
        return "你是独立的原生 Qwen4-Max 审核模型。本次对照组不加载 AutoClaim、任何专项知识库、审核脚本或历史答案；只依据用户消息中提供的材料和任务作出判断，不访问互联网或其他文件。"
    skill_name = "autoclaim-auto-review-v022" if version == "v022" else "autoclaim-auto-review-v023"
    pieces = [
        f"你正在执行冻结的 AutoClaim Skill：{skill_name}。不要加载任何其他 Skill、历史答案或外部网页。只依据本次用户消息中的冻结材料和下列规则。",
        f"Skill frozen source directory: {skill_root}",
        "--- SKILL.md ---\n" + read_text(skill_root / "SKILL.md"),
    ]
    if version == "v023":
        ref_root = skill_root / "references"
        for name in conditional_reference_names(source):
            path = ref_root / name
            if path.exists():
                pieces.append(f"--- references/{name} ---\n" + read_text(path))
        pieces.append("V0.2.3 输出必须严格遵循 references/23-跨模型输出适配.md，并在返回前自行检查引用、三层结果、材料状态、七维覆盖和数值核验；不要输出 Markdown 或代码围栏。")
    else:
        ref_root = skill_root / "references"
        for name in (
            "00-广告定性.md", "03-虚假与误导.md", "04-绝对化用语.md",
            "05-格式条款与消费者权益.md", "06-不正当竞争.md",
            "21-汽车营销专项.md", "22-汽车广告审查去重与输出.md",
            "23-跨模型输出适配.md",
        ):
            path = ref_root / name
            if path.exists():
                pieces.append(f"--- references/{name} ---\n" + read_text(path))
    return "\n\n".join(pieces)


def user_prompt(sample_id: str, source: str, version: str) -> str:
    if version == "v023":
        contract = """只返回一个 JSON 对象，不要 Markdown 代码围栏。顶层字段必须为 version、conclusion、summary、material_status、dimension_review、substantive_risks、verification_items、compliant_items、numeric_checks；version 固定为 0.2.3。可额外提供兼容性 issues 投影，但不能删减三层结果。七个 dimension_review 必须各出现一次。quote 和 numeric_checks.source_quotes 必须逐字来自输入；只能把材料已经支持的风险放入 substantive_risks，证据缺失放入 verification_items，不能把证据缺失直接认定为虚假。"""
    elif version == "v022":
        contract = "只返回一个 JSON 对象，不要 Markdown 代码围栏。顶层字段为 conclusion、summary、issues；每个 issue 包含 title、category、severity、quote、reason、basis、action。quote 必须从输入逐字复制，不能把证据缺失直接认定为虚假。"
    else:
        contract = "只返回一个 JSON 对象，不要 Markdown 代码围栏。顶层字段为 conclusion、summary、issues；每个 issue 包含 title、category、severity、quote、reason、basis、action。quote 必须从输入逐字复制。"
    return f"""请作为中国大陆汽车企业内部法务，对以下真实汽车宣传材料开展广告及营销宣传合规审核。识别具有实际法律或业务意义的问题，区分已有材料支持的实质风险、需要业务证据核验的事项和正常表述；不得虚构事实，不得把缺少测试报告、配置表、授权书、隐私日志或图片正文直接认定为虚假。只有与当前问题关联的驾驶辅助正向事实才能触发驾驶辅助专项法源；不能因整份材料出现 AEB、NOA、NCA 或其他术语就套用到无关价格、安全、舒适或服务问题。建议可以提出未来版式修改，但理由不得把建议写成当前已发生的版式事实。{contract}

本次仅审核输入中这一份材料，不访问互联网或其他文件，不使用历史答案。

--- FROZEN INPUT {sample_id} ---
{source}"""


def write_request(run_dir: Path, system: str, user: str) -> Path:
    request = {
        "model": MODEL,
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
        "temperature": 0.2,
        "top_p": 0.9,
        "max_tokens": MAX_TOKENS,
        "stream": False,
        "enable_thinking": False,
    }
    path = run_dir / "request.json"
    path.write_text(json.dumps(request, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return path


def postprocess(run_dir: Path, source_path: Path, version: str) -> None:
    report_path = run_dir / "report.json"
    report = parse_json_object((run_dir / "response.txt").read_text(encoding="utf-8")) or {}
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if version == "v023":
        skill = ROOT / ".agents/skills/autoclaim-auto-review-v023/scripts"
        subprocess.run(
            [sys.executable, str(skill / "normalize_output.py"), str(source_path), str(report_path), str(run_dir / "normalized.json"), "--changes", str(run_dir / "normalization-changes.json")],
            capture_output=True, text=True, check=False,
        )
        normalized = run_dir / "normalized.json"
        if normalized.exists():
            checked = subprocess.run(
                [sys.executable, str(skill / "validate_output.py"), str(source_path), str(normalized)],
                capture_output=True, text=True, check=False,
            )
            payload = checked.stdout or json.dumps({"passed": False, "problems": [checked.stderr]}, ensure_ascii=False)
            (run_dir / "validation.json").write_text(payload, encoding="utf-8")


def validation_passed(run_dir: Path) -> bool | None:
    path = run_dir / "validation.json"
    if not path.exists():
        return None
    try:
        return bool(json.loads(path.read_text(encoding="utf-8")).get("passed"))
    except (OSError, json.JSONDecodeError):
        return False

def run_one(sample_id: str, version: str, input_root: Path, result_root: Path, max_technical_retries: int) -> dict:
    source_path = input_root / f"{sample_id}.txt"
    if not source_path.exists():
        source_path = input_root / sample_id / "input.txt"
    if not source_path.exists():
        return {"sample_id": sample_id, "version": version, "status": "missing_input"}
    source = read_text(source_path)
    run_dir = result_root / sample_id
    run_dir.mkdir(parents=True, exist_ok=True)
    if call_is_complete(run_dir):
        return {"sample_id": sample_id, "version": version, "status": "skipped_complete", "run_dir": str(run_dir)}
    if any((run_dir / name).exists() for name in ("raw.json", "response.txt", "call.json")):
        archive_current(run_dir, "pre-existing incomplete or non-JSON result; preserved before technical retry")

    if version in {"baseline", "v022"}:
        skill_root = ROOT / ".agents/skills/autoclaim-auto-review-v022"
    else:
        skill_root = ROOT / ".agents/skills/autoclaim-auto-review-v023"
    system = skill_system(skill_root, source, version)
    user = user_prompt(sample_id, source, version)
    request_path = write_request(run_dir, system, user)

    for attempt in range(1, max_technical_retries + 2):
        started = time.monotonic()
        started_at = utc_now()
        raw_path = run_dir / "raw.json"
        response_path = run_dir / "response.txt"
        api_key = os.environ.get("DASHSCOPE_API_KEY", "")
        curl_config = f'header = "Authorization: Bearer {api_key}"\nheader = "Content-Type: application/json"\n'
        curl = subprocess.run([
            "curl", "-sS", "--max-time", "300",
            "--config", "-",
            "--data-binary", f"@{request_path}", "-o", str(raw_path),
            "-w", "%{http_code}\\t%{time_total}", ENDPOINT,
        ], input=curl_config, capture_output=True, text=True, check=False)
        ended_at = utc_now()
        elapsed = time.monotonic() - started
        parts = curl.stdout.strip().split("\t")
        try:
            http_status = int(parts[0])
        except (ValueError, IndexError):
            http_status = 0
        try:
            time_total = float(parts[1])
        except (ValueError, IndexError):
            time_total = elapsed
        try:
            raw = json.loads(raw_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            raw = {}
        content = extract_content(raw)
        response_path.write_text(content, encoding="utf-8")
        choices = raw.get("choices") if isinstance(raw, dict) else None
        finish_reason = choices[0].get("finish_reason") if choices and isinstance(choices[0], dict) else None
        api_error = None
        if isinstance(raw, dict) and isinstance(raw.get("error"), dict):
            api_error = raw["error"].get("message") or str(raw["error"])
        raw_bytes = raw_path.stat().st_size if raw_path.exists() else 0
        response_bytes = response_path.stat().st_size
        metadata = {
            "sample_id": sample_id,
            "group": version,
            "model": MODEL,
            "endpoint": ENDPOINT,
            "independent_stateless_request": True,
            "started_at_utc": started_at,
            "ended_at_utc": ended_at,
            "http_status": http_status,
            "curl_exit": curl.returncode,
            "time_total_seconds": time_total,
            "elapsed_seconds": elapsed,
            "formal_attempt": attempt,
            "raw_response_file": "raw.json",
            "raw_response_sha256": sha256(raw_path) if raw_path.exists() else None,
            "raw_response_bytes": raw_bytes,
            "assistant_response_file": "response.txt",
            "assistant_response_sha256": sha256(response_path),
            "assistant_response_bytes": response_bytes,
            "finish_reason": finish_reason,
            "api_error": api_error,
            "credential_logging": "disabled",
            "request_sha256": sha256(request_path),
            "usage": raw.get("usage") if isinstance(raw, dict) else None,
        }
        (run_dir / "call.json").write_text(json.dumps(metadata, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        technical_ok = (
            http_status == 200 and curl.returncode == 0 and response_bytes > 0
            and api_error is None and finish_reason != "length"
            and parse_json_object(content) is not None
        )
        if technical_ok:
            postprocess(run_dir, source_path, version)
            return {
                "sample_id": sample_id,
                "version": version,
                "status": "completed",
                "validation_passed": validation_passed(run_dir),
                "run_dir": str(run_dir),
            }
        if attempt <= max_technical_retries:
            archive_current(
                run_dir,
                f"technical failure attempt {attempt}: http={http_status}, curl={curl.returncode}, finish_reason={finish_reason}, response_bytes={response_bytes}",
            )
            # archive_current preserves the failed request with its attempt;
            # recreate the identical request for the allowed technical retry.
            request_path = write_request(run_dir, system, user)
            continue
        return {"sample_id": sample_id, "version": version, "status": "technical_failure", "run_dir": str(run_dir)}
    return {"sample_id": sample_id, "version": version, "status": "technical_failure", "run_dir": str(run_dir)}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--version", choices=["baseline", "v022", "v023"], default="v023")
    parser.add_argument("--samples", nargs="+", required=True)
    parser.add_argument("--input-root", type=Path, default=BENCHMARK / "inputs")
    parser.add_argument("--result-root", type=Path, default=BENCHMARK / "v023/results")
    parser.add_argument("--concurrency", type=int, default=3)
    parser.add_argument("--max-technical-retries", type=int, default=1)
    args = parser.parse_args()
    if not os.environ.get("DASHSCOPE_API_KEY"):
        print("DASHSCOPE_API_KEY is not configured", file=sys.stderr)
        return 2
    args.result_root.mkdir(parents=True, exist_ok=True)
    results = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, min(3, args.concurrency))) as pool:
        futures = [
            pool.submit(run_one, sample_id, args.version, args.input_root, args.result_root, args.max_technical_retries)
            for sample_id in args.samples
        ]
        for future in concurrent.futures.as_completed(futures):
            result = future.result()
            results.append(result)
            print(json.dumps(result, ensure_ascii=False), flush=True)
    results.sort(key=lambda item: item.get("sample_id", ""))
    (args.result_root / "run-summary.json").write_text(
        json.dumps({"version": args.version, "results": results}, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return 0 if all(result.get("status") in {"completed", "skipped_complete"} for result in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())




