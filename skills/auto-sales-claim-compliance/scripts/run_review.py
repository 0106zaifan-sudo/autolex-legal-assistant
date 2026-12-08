#!/usr/bin/env python3
"""Run the shared offline assessment on a JSON draft and optional local attachments."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from attachments import MAX_ATTACHMENT_BYTES, MAX_ATTACHMENTS
from v03 import run_pipeline


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('-i', '--input', type=Path, help='JSON input, or read from stdin')
    parser.add_argument('-o', '--output', type=Path, help='JSON report, or write to stdout')
    parser.add_argument('--product-fact-file', type=Path, action='append', default=[])
    parser.add_argument('--evidence-file', type=Path, action='append', default=[])
    args = parser.parse_args()
    try:
        raw = args.input.read_text(encoding='utf-8-sig') if args.input else sys.stdin.read()
        payload = json.loads(raw)
        paths = [('product_facts', path) for path in args.product_fact_file]
        paths += [('evidence', path) for path in args.evidence_file]
        if len(paths) > MAX_ATTACHMENTS:
            raise ValueError(f'事实和证明附件合计最多 {MAX_ATTACHMENTS} 份。')
        attachments = []
        for role, path in paths:
            with path.open('rb') as stream:
                attachments.append((role, path.name, stream.read(MAX_ATTACHMENT_BYTES + 1)))
        report = run_pipeline(payload, attachment_files=attachments)
        result = json.dumps(report, ensure_ascii=False, allow_nan=False, indent=2) + '\n'
        if args.output:
            args.output.write_text(result, encoding='utf-8')
        else:
            sys.stdout.write(result)
        return 0
    except (ValueError, OSError, RecursionError) as exc:
        print(f'INPUT_ERROR: {exc}', file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
