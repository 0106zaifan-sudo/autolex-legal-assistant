"""Read frozen benchmark materials; generate offline retrieval evidence (no model calls)."""
from __future__ import annotations
import argparse
import hashlib
import importlib.util
import json
from collections import Counter
from datetime import date
from pathlib import Path
import run_v023_calls as old

ROOT=Path(__file__).resolve().parents[1]
K=ROOT/".agents/skills/autoclaim-auto-review-v024-knowledge"
BENCH=ROOT/"qa/real-market-benchmark-20261216"
spec=importlib.util.spec_from_file_location("knowledge",K/"scripts/build_prompt.py")
b=importlib.util.module_from_spec(spec);spec.loader.exec_module(b)

def audit():
    manifest=json.loads((BENCH/"v023-stability-r1/candidate-hashes.json").read_text())
    rows=[]
    for id,h in manifest["frozen_input_sha256"].items():
        f=BENCH/"inputs"/f"{id}.txt"
        if hashlib.sha256(f.read_bytes()).hexdigest()!=h:raise ValueError(f"Frozen input changed: {id}")
        s=f.read_text();p=b.build(s,date(2026,12,19))
        prev=old.skill_system(b.BASE,s,"v023-lite")
        rows.append({"id":id,"input_hash_matches":True,"input_sha256":h,"retrieval":p["retrieval"],
                     "candidate_system_chars":p["system_chars"],"r1_system_chars":len(prev),
                     "candidate_system_utf8_bytes":p["system_utf8_bytes"],
                     "r1_system_utf8_bytes":len(prev.encode()),"live_calls":0})
    n=len(rows);new=sum(r["candidate_system_chars"] for r in rows);prior=sum(r["r1_system_chars"] for r in rows)
    summary={"material_count":n,"input_hash_matches":n,
             "knowledge_card_load_counts":dict(Counter(c for r in rows for c in r["retrieval"]["knowledge_cards"])),
             "law_source_load_counts":dict(Counter(c for r in rows for c in r["retrieval"]["source_ids"])),
             "case_load_counts":dict(Counter(c for r in rows for c in r["retrieval"]["case_ids"])),
             "new_system_chars_sum":new,"r1_system_chars_sum":prior,"char_change_percent":round((new/prior-1)*100,2),
             "new_system_chars_avg":round(new/n,2),"r1_system_chars_avg":round(prior/n,2),
             "new_system_chars_max":max(r["candidate_system_chars"] for r in rows),
             "new_card_count_min":min(len(r["retrieval"]["knowledge_cards"]) for r in rows),
             "new_card_count_max":max(len(r["retrieval"]["knowledge_cards"]) for r in rows),
             "live_model_calls":0,"measured_token_or_latency":None}
    return {"as_of":"2026-12-19","summary":summary,"samples":rows}

if __name__=="__main__":
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--output",type=Path,required=True)
    args=ap.parse_args()
    with args.output.open("x",encoding="utf-8") as out:
        json.dump(audit(),out,ensure_ascii=False,indent=2);out.write("\n")
