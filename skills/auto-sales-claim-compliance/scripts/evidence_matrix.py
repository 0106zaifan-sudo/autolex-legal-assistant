#!/usr/bin/env python3
"""Generate claim-to-evidence review matrix. Evidence is never auto-verified."""
from __future__ import annotations
import argparse
import json
import sys
from pathlib import Path

from review import review


def build_matrix(payload: dict) -> dict:
    report = review(payload)
    assets = payload.get('evidence', [])
    by_id = {e['id']: e for e in assets}
    rows = []
    for finding in report['findings']:
        linked = finding['submitted_evidence']
        statuses = []
        for match in linked:
            ev = by_id[match['id']]
            model = ev.get('product_model')
            expected = payload.get('product_model')
            scope_mismatch = (isinstance(model, str) and isinstance(expected, str)
                              and bool(model.strip() and expected.strip()) and model != expected)
            statuses.append({
                'id': ev['id'], 'type': ev.get('type', 'unspecified'),
                'status': 'scope_mismatch_pending_check' if scope_mismatch else 'submitted_unverified',
                'explanation': ('材料标示车型与待审车型不同，需人工核对关联。' if scope_mismatch else
                                '仅表示材料已提交；未自动验证真实性、有效期或支持程度。'),
            })
        rows.append({
            'finding_id': finding['id'], 'category': finding['category'],
            'quote': finding['quote'], 'span': finding['span'], 'risk': finding['risk'],
            'legal_basis_ids': [law['id'] for law in finding['legal_bases']],
            'evidence_status': ('not_submitted' if not statuses else
                                'scope_mismatch_pending_check' if any(x['status'] == 'scope_mismatch_pending_check' for x in statuses)
                                else 'submitted_unverified'),
            'submitted_evidence': statuses, 'requested_evidence': finding['requested_evidence'],
            'revision_suggestion': finding['revision_suggestion'],
            'human_decision': 'pending',
        })
    return {
        'material_id': report['material_id'], 'version': report['version'],
        'review_mode': report['review_mode'],
        'finding_count': len(rows), 'human_review_required': True,
        'scope_note': '本表仅登记规则命中和提交材料，未判定证明力、违法与否或可否发布；未命中仍需人工审核。',
        'rows': rows,
    }


def markdown(matrix: dict) -> str:
    def esc(value: object) -> str:
        return str(value).replace('|', '\\|').replace('\n', ' ').replace('\r', ' ')
    out = [f"# 宣传主张—证据核验矩阵：{esc(matrix['material_id'])}", '',
           '> 离线初筛；提交证据不等于内容已被证实。全部结论需人工复核。', '',
           '| 编号 | 原文主张 | 风险 | 证据状态 | 材料编号 | 待补材料 |',
           '| --- | --- | --- | --- | --- | --- |']
    for row in matrix['rows']:
        cells = [row['finding_id'], row['quote'], row['risk'], row['evidence_status'],
                 ', '.join(e['id'] for e in row['submitted_evidence']) or '—',
                 '、'.join(row['requested_evidence'])]
        out.append('| ' + ' | '.join(esc(x) for x in cells) + ' |')
    if not matrix['rows']:
        out.append('| — | 规则未命中，仍需完整人工审核 | — | — | — | — |')
    return '\n'.join(out) + '\n'


def main() -> int:
    p = argparse.ArgumentParser(description='Create auditable evidence matrix from rule review')
    p.add_argument('-i', '--input', required=True, type=Path)
    p.add_argument('-o', '--output', type=Path)
    p.add_argument('--format', choices=['json', 'markdown'], default='markdown')
    args = p.parse_args()
    try:
        matrix = build_matrix(json.loads(args.input.read_text(encoding='utf-8')))
        text = (json.dumps(matrix, ensure_ascii=False, indent=2) + '\n' if args.format == 'json' else markdown(matrix))
        if args.output: args.output.write_text(text, encoding='utf-8')
        else: sys.stdout.write(text)
        return 0
    except (ValueError, OSError, json.JSONDecodeError) as exc:
        print(f'INPUT_ERROR: {exc}', file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
