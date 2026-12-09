"""Privacy-safe live Qwen test for the private Codespace.

Run from skills/auto-sales-claim-compliance:
    python scripts/smoke_chat_live.py             # one request
    python scripts/smoke_chat_live.py --suite     # four varied requests

Uses only synthetic prompts. Does not print secrets, complete prompts, model
answers, reports or credentials. Each request may trigger one format retry.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from chat_model import configuration
from service import app


def call(client, prompt, history=None):
    request_turn = {
        'message': prompt, 'history': history or [],
        'service_hint': 'consultation', 'case_id': None, 'report_token': None,
        'consent': {'chat': True, 'case_context': False},
    }
    settings = {
        'product_model': '', 'product_configuration': '',
        'semantic': False, 'ocr': False, 'consent': False,
    }
    response = client.post(
        '/api/chat',
        headers={'X-AutoClaim-Chat': '1'},
        data={'chat': json.dumps(request_turn, ensure_ascii=False),
              'settings': json.dumps(settings, ensure_ascii=False)},
        content_type='multipart/form-data',
    )
    result = response.get_json(silent=True) or {}
    answer = result.get('answer') or {}
    check = {
        'http_status': response.status_code,
        'type': result.get('type'),
        'model_status': result.get('model_status'),
        'diagnostic': result.get('diagnostic'),
        'source': result.get('source'),
        'has_analysis': bool(answer.get('analysis')),
        'catalogue_sources': len(answer.get('sources') or []),
    }
    success = (response.status_code == 200 and result.get('type') == 'answer'
               and result.get('model_status') == 'used'
               and bool(answer.get('analysis')))
    return success, check, answer.get('analysis', '')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--suite', action='store_true',
                        help='Test independent and follow-up questions (4 questions total)')
    args = parser.parse_args()
    config = configuration()
    if config is None:
        print('ERROR: no usable DashScope chat configuration in this private environment.')
        return 2
    print('Configured model:', config.model)
    synthetic = [
        ('ranking', '汽车广告说全国销量第一，需要什么统计证明和法律依据？'),
        ('followup', '如果只比较新能源SUV车型，需要怎样修改原来的排名表述？'),
        ('driving', 'L2组合驾驶辅助宣传成全自动驾驶，可能有什么风险？'),
        ('benefits', '购车终身免费充电只适用指定站点，应怎样清晰写明条件？'),
    ]
    if not args.suite:
        synthetic = synthetic[:1]
    history = []
    success_count = 0
    with app.test_client() as client:
        for idx, (scenario, prompt) in enumerate(synthetic):
            is_followup = idx == 1 and args.suite
            ok, summary, analysis = call(client, prompt, history if is_followup else None)
            print(scenario, json.dumps(summary, ensure_ascii=False))
            success_count += int(ok)
            if idx == 0 and ok:
                history = [
                    {'role': 'user', 'content': prompt},
                    {'role': 'assistant', 'content': analysis[:1200]},
                ]
    print(f'Result: {success_count}/{len(synthetic)} successful real consultations')
    return 0 if success_count == len(synthetic) else 1


if __name__ == '__main__':
    raise SystemExit(main())
