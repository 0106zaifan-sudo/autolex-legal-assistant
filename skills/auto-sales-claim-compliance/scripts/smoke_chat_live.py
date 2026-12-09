"""One-request, consented live Qwen verification for a PRIVATE Codespace.

Run from skills/auto-sales-claim-compliance/:
    python scripts/smoke_chat_live.py

Uses the existing environment secret; never prints key, prompts sent to the model,
raw provider responses, or report context. Performs exactly one provider request.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from chat_model import configuration
from service import app


def main():
    cfg = configuration()
    if cfg is None:
        print('ERROR: private Codespace is missing a usable DashScope chat configuration.')
        return 2
    print(f'Configured chat model: {cfg.model}')
    # Exactly the previously failing browser prompt, using its multipart API shape.
    question = '汽车广告宣称“2026年度全国销量第一”，需要提供哪些统计资料和证明？应当注意哪些法律风险？'
    turn = {
        'message': question,
        'history': [], 'service_hint': 'consultation',
        'case_id': None, 'report_token': None,
        'consent': {'chat': True, 'case_context': False},
    }
    settings = {
        'product_model': '', 'product_configuration': '',
        'semantic': False, 'ocr': False, 'consent': False,
    }
    with app.test_client() as client:
        response = client.post(
            '/api/chat',
            headers={'X-AutoClaim-Chat': '1'},
            data={'chat': json.dumps(turn, ensure_ascii=False),
                  'settings': json.dumps(settings, ensure_ascii=False)},
            content_type='multipart/form-data',
        )
    result = response.get_json(silent=True) or {}
    report = {
        'http_status': response.status_code,
        'type': result.get('type'),
        'model_status': result.get('model_status'),
        'diagnostic': result.get('diagnostic'),
        'source': result.get('source'),
        'has_analysis': bool((result.get('answer') or {}).get('analysis')),
        'law_source_count': len((result.get('answer') or {}).get('sources') or []),
    }
    print(json.dumps(report, ensure_ascii=False, indent=2))
    if result.get('type') == 'answer' and result.get('model_status') == 'used':
        print('PASS: one real consented consultation returned a validated answer.')
        return 0
    print('FAIL: no validated live consultation was returned; keep offline review available.')
    return 1


if __name__ == '__main__':
    raise SystemExit(main())
