"""Local browser fixture. Only the external provider transport is replaced."""
import io
import json
import os
import sys
from pathlib import Path
from unittest.mock import Mock, patch

from waitress import serve

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import service
import chat_model


def complete(outgoing, *, timeout):
    context = json.loads(json.loads(outgoing.data)["messages"][1]["content"])
    case = context.get("case")
    if case:
        assert case["claims"] and case["report_id"]
        analysis = "模拟服务：结合当前报告的主张和证据状态复核。"
    elif context["history"]:
        analysis = "模拟服务：结合上一轮统计范围继续核对。"
    else:
        analysis = "模拟服务：核对销量排名的统计期间和范围。"
    output = {
        "intent": "report_followup" if case else "consultation", "analysis": analysis,
        "question": "", "observations": [], "basis_ids": ["AD-11"],
    }
    return io.BytesIO(json.dumps({"choices": [{
        "finish_reason": "stop", "message": {"content": json.dumps(output)},
    }]}).encode())


if __name__ == "__main__":
    opener = Mock()
    opener.open.side_effect = complete
    env = {"AUTOCLAIM_CHAT_MODEL": "mock-provider", "DASHSCOPE_API_KEY": "fixture-key", "AUTOCLAIM_CHAT_URL": ""}
    with patch.dict(os.environ, env), patch.object(chat_model.request, "build_opener", return_value=opener):
        serve(service.app, listen=f"127.0.0.1:{sys.argv[1]}")
