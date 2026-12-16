const fs = require('fs');
const path = require('path');

const bench = '/workspace/autoclaim-real-market-eval-20261216/qa/real-market-benchmark-20261216';
const now = new Date().toISOString().replace(/\.\d{3}Z$/, 'Z');
const remaining = ['M22', 'M23', 'M24', 'M25', 'M26', 'M27', 'M28', 'M29', 'M30'];

const manifestFile = path.join(bench, 'manifest.json');
const manifest = JSON.parse(fs.readFileSync(manifestFile, 'utf8'));
for (const id of remaining) {
  const sample = manifest.samples.find(item => item.id === id);
  if (!sample) throw new Error(`missing sample ${id}`);
  if (sample.test_status === 'pending_ab' || sample.test_status === 'not_run') {
    sample.test_status = 'blocked_api_access';
    sample.evaluation_blocker = 'DashScope returned HTTP 400 account access denied / overdue payment before a complete model response; no result was substituted.';
  }
}
manifest.status = 'blocked_api_access';
manifest.evaluation_blocker = {
  provider: 'DashScope compatible API',
  model: 'qwen4-max',
  observed_http_status: 400,
  reason: 'Access denied, please make sure your account is in good standing; overdue payment message returned before model completion.',
  first_observed_sample: 'M18',
  confirmed_by_samples: ['M18', 'M19', 'M20', 'M21'],
  complete_model_response_obtained: false,
  action_required: 'Restore the authorized DashScope account or provide an authorized working runtime credential; do not rerun completed samples.',
};
manifest.last_updated_at_utc = now;
manifest.resume_note = '17 samples have two successful formal calls; M18 has one successful call plus preserved API failures; M19-M21 have preserved API failures; M22-M30 are frozen but blocked before model completion. No mock or substituted model result was created.';
fs.writeFileSync(manifestFile, JSON.stringify(manifest, null, 2) + '\n');

const modelCheckFile = path.join(bench, 'model_check.json');
const modelCheck = JSON.parse(fs.readFileSync(modelCheckFile, 'utf8'));
modelCheck.status = 'blocked_api_access';
modelCheck.formal_calls_started = 55;
modelCheck.formal_successful_calls = 35;
modelCheck.formal_target_calls = 60;
modelCheck.formal_successful_sample_pairs = 17;
modelCheck.failure_retry_policy = 'Only network/API/truncation failures were retried; legal, quote, and deterministic validation failures were retained as Bad Cases.';
modelCheck.account_blocker = {
  observed_http_status: 400,
  first_observed_sample: 'M18',
  confirmed_by_samples: ['M18', 'M19', 'M20', 'M21'],
  provider_message: 'Access denied / overdue payment before model completion',
  credential_values_logged: false,
};
modelCheck.failed_or_truncated_attempts = [
  { path: 'baseline/M01/attempts/01', http_status: 200, finish_reason: 'length', type: 'truncation', reason: 'qwen4-max consumed the 8000-token budget in reasoning and returned no assistant body' },
  { path: 'skill/M05/attempts/01', http_status: 200, finish_reason: 'stop', type: 'deterministic_validation_bad_case', reason: 'assistant JSON failed frozen validation because reason used the layout term 脚注 absent from the input' },
  { path: 'skill/M05/attempts/02', http_status: 400, finish_reason: null, type: 'api_failure', reason: 'request serialization error before model completion' },
  { path: 'skill/M06/attempts/01', http_status: 200, finish_reason: 'stop', type: 'deterministic_validation_bad_case', reason: 'assistant output introduced unsupported layout/display facts' },
  { path: 'skill/M06/attempts/02', http_status: 200, finish_reason: 'stop', type: 'deterministic_validation_bad_case', reason: 'assistant output introduced unsupported layout/display facts' },
  { path: 'baseline/M17/attempts/01', http_status: 429, finish_reason: null, type: 'api_failure', reason: 'rate limit response; successful independent baseline response retained after retry' },
  { path: 'skill/M18/attempts/01', http_status: 400, finish_reason: null, type: 'api_failure', reason: 'account access denied / overdue payment before model completion' },
  { path: 'skill/M18/attempts/02', http_status: 400, finish_reason: null, type: 'api_failure', reason: 'account access denied / overdue payment before model completion' },
  ...['M19', 'M20', 'M21'].flatMap(id => ['baseline', 'skill'].flatMap(group => [
    { path: `${group}/${id}/attempts/01`, http_status: 400, finish_reason: null, type: 'api_failure', reason: 'account access denied / overdue payment before model completion' },
    { path: `${group}/${id}/attempts/02`, http_status: 400, finish_reason: null, type: 'api_failure', reason: 'account access denied / overdue payment before model completion' },
  ])),
];
fs.writeFileSync(modelCheckFile, JSON.stringify(modelCheck, null, 2) + '\n');
