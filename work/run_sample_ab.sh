#!/usr/bin/env bash
set -u

sample_id="$1"
bench_dir="/workspace/autoclaim-real-market-eval-20261216/qa/real-market-benchmark-20261216"
log="/tmp/autoclaim-${sample_id}-call.log"
: > "$log"

run_group() {
  local group="$1"
  local run_dir="$bench_dir/$group/$sample_id"
  local retry=1
  local formal_attempt=1
  if [ -d "$run_dir/attempts" ]; then
    for existing in "$run_dir"/attempts/[0-9][0-9]; do
      [ -d "$existing" ] || continue
      local existing_number="${existing##*/}"
      existing_number=$((10#$existing_number))
      if [ "$existing_number" -ge "$formal_attempt" ]; then
        formal_attempt=$((existing_number + 1))
      fi
    done
  fi
  while [ "$retry" -le 2 ]; do
    if [ -f "$run_dir/call.json" ] || [ -f "$run_dir/raw.json" ] || [ -f "$run_dir/response.txt" ]; then
      if [ -f "$run_dir/call.json" ] &&
        jq -e '(.http_status == 200 and .curl_exit == 0 and (.assistant_response_bytes // 0) > 0 and .api_error == null)' "$run_dir/call.json" >/dev/null 2>&1 &&
        jq -e '((.choices[0].finish_reason // "stop") != "length")' "$run_dir/raw.json" >/dev/null 2>&1 &&
        jq -e 'type == "object"' "$run_dir/response.txt" >/dev/null 2>&1; then
        return 0
      fi
      while [ -e "$run_dir/attempts/$(printf '%02d' "$formal_attempt")" ]; do
        formal_attempt=$((formal_attempt + 1))
      done
      local stale_dir="$run_dir/attempts/$(printf '%02d' "$formal_attempt")"
      mkdir -p "$stale_dir"
      for file in raw.json response.txt call.json; do
        if [ -f "$run_dir/$file" ]; then mv "$run_dir/$file" "$stale_dir/$file"; fi
      done
      echo "$sample_id $group pre-existing incomplete result archived under attempts/$(printf '%02d' "$formal_attempt")" >>"$log"
      formal_attempt=$((formal_attempt + 1))
    fi
    bash /workspace/autoclaim-real-market-eval-20261216/work/run_qwen_call.sh "$sample_id" "$group" >>"$log" 2>&1
    local rc=$?
    local good=0
    if [ -f "$run_dir/call.json" ]; then
      if jq -e '(.http_status == 200 and .curl_exit == 0 and (.assistant_response_bytes // 0) > 0 and .api_error == null)' "$run_dir/call.json" >/dev/null 2>&1 &&
        jq -e '((.choices[0].finish_reason // "stop") != "length")' "$run_dir/raw.json" >/dev/null 2>&1 &&
        jq -e 'type == "object"' "$run_dir/response.txt" >/dev/null 2>&1; then
        good=1
      fi
    fi
    if [ "$good" -eq 1 ]; then return 0; fi
    while [ -e "$run_dir/attempts/$(printf '%02d' "$formal_attempt")" ]; do
      formal_attempt=$((formal_attempt + 1))
    done
    local attempt_dir="$run_dir/attempts/$(printf '%02d' "$formal_attempt")"
    mkdir -p "$attempt_dir"
    for file in raw.json response.txt call.json; do
      if [ -f "$run_dir/$file" ]; then mv "$run_dir/$file" "$attempt_dir/$file"; fi
    done
    echo "$sample_id $group retry $retry failed rc=$rc; evidence preserved under attempts/$(printf '%02d' "$formal_attempt")" >>"$log"
    formal_attempt=$((formal_attempt + 1))
    retry=$((retry + 1))
  done
  return 1
}

baseline_rc=0
skill_rc=0
run_group baseline || baseline_rc=$?
run_group skill || skill_rc=$?

normalize_rc=0
validate_rc=0
if [ -s "$bench_dir/skill/$sample_id/response.txt" ]; then
  python3 "$bench_dir/skill/frozen-skill/scripts/normalize_output.py" \
    "$bench_dir/inputs/$sample_id.txt" \
    "$bench_dir/skill/$sample_id/response.txt" \
    "$bench_dir/skill/$sample_id/normalized.json" \
    --changes "$bench_dir/skill/$sample_id/normalization-changes.json" >>"$log" 2>&1 || normalize_rc=$?
  if [ -f "$bench_dir/skill/$sample_id/normalized.json" ]; then
    python3 "$bench_dir/skill/frozen-skill/scripts/validate_output.py" \
      "$bench_dir/inputs/$sample_id.txt" \
      "$bench_dir/skill/$sample_id/normalized.json" \
      > "$bench_dir/skill/$sample_id/validation.json" 2>>"$log" || validate_rc=$?
  fi
fi

update_rc=0
if [ "${SKIP_MANIFEST_UPDATE:-0}" != "1" ]; then
  node /workspace/autoclaim-real-market-eval-20261216/work/update_manifest_results.js "$sample_id" >>"$log" 2>&1 || update_rc=$?
fi
printf 'sample=%s baseline_rc=%s skill_rc=%s normalize_rc=%s validate_rc=%s update_rc=%s\n' "$sample_id" "$baseline_rc" "$skill_rc" "$normalize_rc" "$validate_rc" "$update_rc"
tail -n 6 "$log"
for group in baseline skill; do
  if [ -f "$bench_dir/$group/$sample_id/call.json" ]; then
    jq -c '{group,model,http_status,curl_exit,assistant_response_bytes,api_error}' "$bench_dir/$group/$sample_id/call.json"
  fi
done
if [ -f "$bench_dir/skill/$sample_id/validation.json" ]; then
  jq -c '{passed,problems}' "$bench_dir/skill/$sample_id/validation.json"
fi
[ "$update_rc" -eq 0 ]
