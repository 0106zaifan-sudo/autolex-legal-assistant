"""V0.3 offline seed check. Not an independent legal accuracy evaluation."""
from __future__ import annotations
import argparse
import json
from pathlib import Path
from v03 import run_pipeline

DEFAULT = Path(__file__).resolve().parents[1] / 'evals' / 'seed_cases.json'


def evaluate_v03(dataset: dict) -> dict:
    cases = dataset.get('cases', [])
    if not isinstance(cases, list) or not cases:
        raise ValueError('need a nonempty cases array')
    tp = fp = fn = exact = 0
    mismatches = []
    for c in cases:
        expected = set(c['expected_categories'])
        actual = {f['category'] for f in run_pipeline({'text': c['text']})['findings']}
        tp += len(expected & actual)
        fp += len(actual - expected)
        fn += len(expected - actual)
        exact += expected == actual
        if expected != actual:
            mismatches.append({'id': c['id'], 'expected': sorted(expected), 'actual': sorted(actual)})
    return {
        'version': '0.3.0', 'dataset_id': dataset.get('dataset_id', 'unnamed'),
        'label_status': dataset.get('label_status'),
        'statement': '仅是参与开发的合成案例分类回归测试，不是新样本泛化性能或法律审查准确率。',
        'cases': len(cases), 'exact_category_matches': exact,
        'category_tp': tp, 'category_fp': fp, 'category_fn': fn, 'mismatches': mismatches,
        'human_review_required': True,
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument('--dataset', type=Path, default=DEFAULT)
    ap.add_argument('--output', type=Path)
    args = ap.parse_args()
    result = evaluate_v03(json.loads(args.dataset.read_text(encoding='utf8')))
    content = json.dumps(result, ensure_ascii=False, indent=2) + '\n'
    if args.output:
        args.output.write_text(content, encoding='utf8')
    else:
        print(content)


if __name__ == '__main__':
    main()
