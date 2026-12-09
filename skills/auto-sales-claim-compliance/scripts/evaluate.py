#!/usr/bin/env python3
"""Deterministic benchmark over a clearly marked synthetic/provisional seed set."""
from __future__ import annotations
import argparse
import json
import sys
from pathlib import Path

from review import review

DEFAULT_DATASET = Path(__file__).resolve().parents[1] / 'evals' / 'seed_cases.json'


def evaluate(dataset: dict) -> dict:
    if not isinstance(dataset, dict) or not isinstance(dataset.get('cases'), list):
        raise ValueError('dataset must contain a cases array')
    cases = dataset['cases']
    if not cases:
        raise ValueError('dataset cannot be empty')
    ids: set[str] = set()
    tp = fp = fn = exact = 0
    category_counts: dict[str, dict[str, int]] = {}
    mismatches = []
    negatives = 0
    for case in cases:
        cid = case.get('id')
        gold = case.get('expected_categories')
        if not isinstance(cid, str) or not isinstance(case.get('text'), str) or not isinstance(gold, list) or any(not isinstance(x, str) for x in gold):
            raise ValueError('each case requires string id, text and string array expected_categories')
        if cid in ids:
            raise ValueError(f'duplicate case ID: {cid}')
        ids.add(cid)
        expected = set(gold)
        if len(gold) != len(expected):
            raise ValueError(f'duplicate label in: {cid}')
        predicted = {x['category'] for x in review({'text': case['text']})['findings']}
        if not expected:
            negatives += 1
        overlap, extra, missed = predicted & expected, predicted - expected, expected - predicted
        tp += len(overlap); fp += len(extra); fn += len(missed)
        exact += predicted == expected
        for cat in expected | predicted:
            bucket = category_counts.setdefault(cat, {'tp': 0, 'fp': 0, 'fn': 0})
            if cat in overlap: bucket['tp'] += 1
            if cat in extra: bucket['fp'] += 1
            if cat in missed: bucket['fn'] += 1
        if extra or missed:
            mismatches.append({'id': cid, 'expected': sorted(expected), 'predicted': sorted(predicted),
                               'false_positive_categories': sorted(extra), 'missed_categories': sorted(missed)})
    p = tp / (tp + fp) if tp + fp else 0.0
    r = tp / (tp + fn) if tp + fn else 0.0
    return {
        'dataset_id': dataset.get('dataset_id', 'unnamed'),
        'label_status': dataset.get('label_status', 'unspecified'),
        'disclaimer': '这是合成、暂定标签集合的文本模式回归测试，不代表真实广告法律审查准确率。',
        'total_cases': len(cases), 'negative_cases': negatives,
        'exact_case_matches': exact, 'case_exact_match_rate': round(exact / len(cases), 4),
        'category_tp': tp, 'category_fp': fp, 'category_fn': fn,
        'micro_precision': round(p, 4), 'micro_recall': round(r, 4),
        'micro_f1': round(2*p*r/(p+r), 4) if p+r else 0.0,
        'per_category_counts': category_counts, 'mismatches': mismatches,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description='Run synthetic regression cases for rule screening')
    parser.add_argument('--dataset', type=Path, default=DEFAULT_DATASET)
    parser.add_argument('--output', type=Path)
    parser.add_argument('--strict', action='store_true', help='Return 1 on any category mismatch')
    args = parser.parse_args()
    try:
        report = evaluate(json.loads(args.dataset.read_text(encoding='utf-8')))
        output = json.dumps(report, ensure_ascii=False, indent=2) + '\n'
        if args.output:
            args.output.write_text(output, encoding='utf-8')
        else:
            sys.stdout.write(output)
        return 1 if args.strict and report['mismatches'] else 0
    except (ValueError, OSError, json.JSONDecodeError) as exc:
        print(f'EVAL_ERROR: {exc}', file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
