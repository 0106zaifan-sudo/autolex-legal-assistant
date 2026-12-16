const fs = require('fs');
const path = require('path');
const crypto = require('crypto');

const root = '/workspace/autoclaim-real-market-eval-20261216';
const bench = path.join(root, 'qa/real-market-benchmark-20261216');
const manifestFile = path.join(bench, 'manifest.json');
const id = process.argv[2];
if (!id) throw new Error('sample id required');

const manifest = JSON.parse(fs.readFileSync(manifestFile, 'utf8'));
const sample = manifest.samples.find(item => item.id === id);
if (!sample) throw new Error(`sample not found: ${id}`);
const callPlan = JSON.parse(fs.readFileSync(path.join(bench, 'call-plan.json'), 'utf8'));
const calls = callPlan.order.filter(item => item.sample_id === id);
if (calls.length !== 2) throw new Error(`expected two calls for ${id}`);

function isSuccessful(evidence) {
  return evidence.http_status === 200 &&
    evidence.curl_exit === 0 &&
    Number(evidence.assistant_response_bytes || 0) > 0 &&
    !evidence.api_error;
}

function failedAttemptPaths(sampleId) {
  const found = [];
  for (const group of ['baseline', 'skill']) {
    const attempts = path.join(bench, group, sampleId, 'attempts');
    if (!fs.existsSync(attempts)) continue;
    for (const name of fs.readdirSync(attempts).sort()) {
      const dir = path.join(attempts, name);
      if (fs.statSync(dir).isDirectory()) found.push(`${group}/${sampleId}/attempts/${name}`);
    }
  }
  return found;
}

function latestAttemptEvidence(group, sampleId) {
  const attempts = path.join(bench, group, sampleId, 'attempts');
  if (!fs.existsSync(attempts)) return null;
  const names = fs.readdirSync(attempts).filter(name =>
    fs.statSync(path.join(attempts, name)).isDirectory() &&
    fs.existsSync(path.join(attempts, name, 'call.json'))
  ).sort();
  if (!names.length) return null;
  const name = names[names.length - 1];
  return { file: path.join(attempts, name, 'call.json'), evidence: `${group}/${sampleId}/attempts/${name}` };
}

const callEvidence = {};
const evidencePaths = {};
for (const call of calls) {
  const callFile = path.join(bench, call.group, id, 'call.json');
  if (fs.existsSync(callFile)) {
    callEvidence[call.group] = JSON.parse(fs.readFileSync(callFile, 'utf8'));
    evidencePaths[call.group] = `${call.group}/${id}`;
    continue;
  }
  const attempt = latestAttemptEvidence(call.group, id);
  if (!attempt) throw new Error(`missing final and attempt evidence for ${call.group}/${id}`);
  callEvidence[call.group] = JSON.parse(fs.readFileSync(attempt.file, 'utf8'));
  evidencePaths[call.group] = attempt.evidence;
}
const skillValidationFile = path.join(bench, 'skill', id, 'validation.json');
const skillValidation = fs.existsSync(skillValidationFile)
  ? JSON.parse(fs.readFileSync(skillValidationFile, 'utf8'))
  : null;
const inputFile = path.join(bench, 'inputs', `${id}.txt`);
const successfulCalls = calls.filter(call => isSuccessful(callEvidence[call.group])).length;
const failedAttempts = failedAttemptPaths(id);

sample.test_status = successfulCalls === 2 ? 'completed' : 'completed_with_failures';
sample.ab_pair = {
  independent_calls: 2,
  successful_calls: successfulCalls,
  call_order: calls.map(call => `${call.group_label}-${call.group}`),
  input_sha256: crypto.createHash('sha256').update(fs.readFileSync(inputFile)).digest('hex'),
  baseline_evidence: evidencePaths.baseline,
  skill_evidence: evidencePaths.skill,
  skill_validation: skillValidation,
  failed_attempts_recorded: failedAttempts,
};

const completed = manifest.samples.filter(item => item.test_status === 'completed');
const attempted = manifest.samples.filter(item =>
  item.test_status === 'completed' || item.test_status === 'completed_with_failures'
);
const allFailures = new Set(manifest.failed_attempts_recorded || []);
for (const item of manifest.samples) {
  for (const failure of failedAttemptPaths(item.id)) allFailures.add(failure);
}
manifest.failed_attempts_recorded = [...allFailures].sort();
manifest.ab_pairs_completed = completed.length;
manifest.formal_ab_calls_target = Number(manifest.sample_count_candidate || 30) * 2;
manifest.formal_ab_calls_successful = manifest.samples.reduce(
  (total, item) => total + Number(item.ab_pair?.successful_calls || 0), 0
);
const formalCallRecords = callPlan.order.filter(call =>
  fs.existsSync(path.join(bench, call.group, call.sample_id, 'call.json'))
).length;
manifest.formal_ab_calls_started = formalCallRecords + manifest.failed_attempts_recorded.length;
const frozen = manifest.samples.filter(item => item.collection_status === 'frozen');
manifest.sample_count_frozen = frozen.length;
manifest.sample_count_official = frozen.filter(item => item.source_snapshot).length;
if (completed.length === manifest.sample_count_candidate && manifest.formal_ab_calls_successful === manifest.formal_ab_calls_target) {
  manifest.status = 'completed';
} else if (attempted.length === manifest.sample_count_candidate) {
  manifest.status = 'evaluation_completed_with_failures';
} else if (attempted.length > 0) {
  manifest.status = 'evaluation_in_progress';
} else {
  manifest.status = 'collection_in_progress';
}
manifest.last_updated_at_utc = new Date().toISOString().replace(/\.\d{3}Z$/, 'Z');
manifest.resume_note = `${completed.length}/${manifest.sample_count_candidate} samples have two successful formal calls; ${manifest.formal_ab_calls_successful}/${manifest.formal_ab_calls_target} formal calls succeeded. Remaining samples still require official collection and independent A/B calls.`;

fs.writeFileSync(manifestFile, JSON.stringify(manifest, null, 2) + '\n');
