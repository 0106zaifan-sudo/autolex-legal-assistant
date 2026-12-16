#!/usr/bin/env python3
"""Deterministic numeric signals used by Stability R1 post-processing."""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path


def audit_text(source: str) -> list[dict]:
    energy = re.search(r"(?:百公里电耗|电耗)\s*([0-9]+(?:\.[0-9]+)?)\s*(?:度|kWh)", source, flags=re.IGNORECASE)
    distance = re.search(r"(?:1\s*度电|每度电)\s*(?:约|大约|可)?\s*(?:跑|行驶|续航)\s*([0-9]+(?:\.[0-9]+)?)\s*(?:公里|km)", source, flags=re.IGNORECASE)
    if not energy or not distance:
        return []
    consumption = float(energy.group(1))
    distance_per_unit = float(distance.group(1))
    implied = consumption * distance_per_unit
    status = "conflict" if abs(implied - 100.0) > 10.0 else "needs_context"
    return [{
        "expression": f"{consumption:g} × {distance_per_unit:g} = {implied:g} 公里/百公里",
        "status": status,
        "source_quotes": [energy.group(0), distance.group(0)],
    }]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("source", type=Path)
    args = parser.parse_args()
    print(json.dumps(audit_text(args.source.read_text(encoding="utf-8")), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
