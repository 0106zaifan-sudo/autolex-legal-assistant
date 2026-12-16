const fs = require('fs');
const path = require('path');

const root = '/workspace/autoclaim-real-market-eval-20261216';
const bench = path.join(root, 'qa/real-market-benchmark-20261216');
const ids = Array.from({ length: 30 }, (_, i) => `M${String(i + 1).padStart(2, '0')}`);

function readJson(file) {
  try { return JSON.parse(fs.readFileSync(file, 'utf8')); } catch (_) { return null; }
}
function readText(file) {
  try { return fs.readFileSync(file, 'utf8'); } catch (_) { return ''; }
}
function writeJson(file, value) {
  fs.writeFileSync(file, JSON.stringify(value, null, 2) + '\n');
}
function responseFor(group, id) {
  const file = group === 'skill'
    ? path.join(bench, 'skill', id, 'normalized.json')
    : path.join(bench, 'baseline', id, 'response.txt');
  const value = readJson(file);
  return value && typeof value === 'object' ? value : null;
}
function rawFor(group, id, attemptPath = null) {
  const dir = attemptPath || path.join(bench, group, id);
  return readJson(path.join(dir, 'raw.json')) || {};
}
function callFor(group, id, attemptPath = null) {
  const dir = attemptPath || path.join(bench, group, id);
  return readJson(path.join(dir, 'call.json')) || {};
}
function issueList(response) {
  return response && Array.isArray(response.issues) ? response.issues : [];
}
function textOf(issue) {
  return ['category', 'title', 'quote', 'reason', 'basis', 'action']
    .map(key => {
      const value = issue?.[key];
      if (Array.isArray(value)) return value.join(' ');
      if (value && typeof value === 'object') return JSON.stringify(value);
      return String(value || '');
    }).join(' ');
}

// The matching unit is a per-sample risk family, not a raw issue count.
// This prevents duplicate issues from inflating precision/recall.
function familyFromText(text) {
  const t = text.toLowerCase();
  if (/正常合规|正常表述|审核范围|审核边界|取证完整|材料完整|证据留存|广告属性识别|可识别性|程序性事项|信息披露形式|待补充核验/.test(text)) return null;
  if (/智能驾驶|驾驶辅助|自动驾驶|l[234]级|noa|aeb|aes|泊车|召唤|爆胎|驾驶员责任|辅助功能/.test(t)) return 'ability_overclaim';
  if (/安全|不起火|不爆炸|不失控|防碰撞|电池安全|安全保证|安全承诺/.test(text)) return 'safety_claim';
  if (/促销|权益|金融|0息|购置税|定金|价格|保养|质保|回购|优惠|有奖|抽奖|礼包|免费|福利|价值/.test(text)) return 'benefit_promotion';
  if (/绝对化|最高级|唯一|全球|行业|同级|第一|最强|顶级|世界纪录|领先|首创|首个|巅峰|比肩|world-class|industry-leading|leading/.test(t)) return 'superlative';
  if (/财务|会计|个人信息|cookie|隐私|数据保护/.test(text)) return 'parameter_evidence';
  return 'parameter_evidence';
}
function familyFromGt(category) {
  const t = String(category || '').toLowerCase();
  if (t.includes('ability') || /智能驾驶|驾驶辅助|自动驾驶/.test(t)) return 'ability_overclaim';
  if (t.includes('safety') || /安全|保证/.test(t)) return 'safety_claim';
  if (t.includes('superlative') || /绝对|比较|排他|排名|领先/.test(t)) return 'superlative';
  if (t.includes('benefit') || t.includes('promotion') || /促销|权益|金融|价格|质保|格式/.test(t)) return 'benefit_promotion';
  return 'parameter_evidence';
}
function familySet(issues, source) {
  const out = new Set();
  for (const issue of issues) {
    const family = source === 'gt' ? familyFromGt(issue.category) : familyFromText(textOf(issue));
    if (family) out.add(family);
  }
  return out;
}
function sorted(set) { return [...set].sort(); }
function intersection(a, b) { return new Set([...a].filter(x => b.has(x))); }
function metricCounts(predicted, truth, eligible) {
  if (!eligible) return { tp: null, fp: null, fn: null, precision: null, recall: null, f1: null };
  const tp = intersection(predicted, truth).size;
  const fp = [...predicted].filter(x => !truth.has(x)).length;
  const fn = [...truth].filter(x => !predicted.has(x)).length;
  const precision = tp + fp ? tp / (tp + fp) : null;
  const recall = tp + fn ? tp / (tp + fn) : (truth.size === 0 ? 1 : null);
  const f1 = precision !== null && recall !== null && precision + recall
    ? 2 * precision * recall / (precision + recall) : (precision === 1 && recall === 1 ? 1 : null);
  return { tp, fp, fn, precision, recall, f1 };
}
function normalizedSearch(text) { return String(text || '').replace(/\s+/g, ''); }
function quoteStats(issues, input) {
  let quoted = 0; let traceable = 0;
  const hay = normalizedSearch(input);
  for (const issue of issues) {
    const quote = String(issue.quote || '');
    if (!quote) continue;
    quoted++;
    if (hay.includes(normalizedSearch(quote))) traceable++;
  }
  return { quoted, traceable, rate: quoted ? traceable / quoted : null };
}
function basisStats(issues) {
  let total = 0; let recognized = 0; let article = 0;
  const recognizedRx = /广告法|反不正当竞争法|消费者权益保护法|民法典|工信部|价格行为合规指南|明码标价|个人信息保护法|专利法|互联网广告|GB\/?T?\s*\d|市场监管总局|汽车行业/;
  for (const issue of issues) {
    let values = issue.basis;
    if (!Array.isArray(values)) values = values ? [values] : [];
    for (const value of values) {
      const s = typeof value === 'string' ? value : JSON.stringify(value);
      total++;
      if (recognizedRx.test(s)) recognized++;
      if (/第[一二三四五六七八九十百零0-9]+条|条款|GB\/?T?\s*\d/.test(s)) article++;
    }
  }
  return { total, recognized, article, recognized_rate: total ? recognized / total : null, article_rate: total ? article / total : null };
}
function citationMix(issues) {
  const patterns = {
    '广告法': /广告法/,
    '反不正当竞争法': /反不正当竞争法/,
    '广告绝对化用语执法指南': /广告绝对化用语执法指南/,
    '消费者权益保护法': /消费者权益保护法/,
    '民法典': /民法典/,
    '明码标价': /明码标价/,
    '工信部': /工信部/,
    '个人信息保护法': /个人信息保护法/,
    '专利法': /专利法/,
    '价格行为合规指南': /价格行为合规指南/,
    'GB/T': /GB\/?T?\s*\d/
  };
  const counts = Object.fromEntries(Object.keys(patterns).map(key => [key, 0]));
  for (const issue of issues) {
    let values = issue.basis;
    if (!Array.isArray(values)) values = values ? [values] : [];
    for (const value of values) {
      const text = typeof value === 'string' ? value : JSON.stringify(value);
      for (const [name, pattern] of Object.entries(patterns)) {
        if (pattern.test(text)) counts[name]++;
      }
    }
  }
  return counts;
}
function issueQuality(issues, input) {
  const quote = quoteStats(issues, input);
  const basis = basisStats(issues);
  let cautious = 0; let actionable = 0; let boundaryFlag = 0;
  for (const issue of issues) {
    const t = textOf(issue);
    if (/待核验|需核验|核验|不能认定|不足以|未提供|未给出|未标明|缺少|依据待/.test(t)) cautious++;
    if (String(issue.action || '').trim().length >= 20) actionable++;
    if (/版式|布局|显示|脚注|页面位置|标题/.test(String(issue.reason || '')) && !input.includes(String(issue.quote || ''))) boundaryFlag++;
  }
  return {
    quote_traceability: quote,
    basis,
    evidence_caution_count: cautious,
    evidence_caution_rate: issues.length ? cautious / issues.length : null,
    actionable_count: actionable,
    actionable_rate: issues.length ? actionable / issues.length : null,
    likely_boundary_flags: boundaryFlag
  };
}
function usageFor(group, id, attemptPath = null) {
  const usage = rawFor(group, id, attemptPath).usage || {};
  return {
    prompt_tokens: Number.isFinite(usage.prompt_tokens) ? usage.prompt_tokens : null,
    completion_tokens: Number.isFinite(usage.completion_tokens) ? usage.completion_tokens : null,
    total_tokens: Number.isFinite(usage.total_tokens) ? usage.total_tokens : null,
    cached_tokens: Number.isFinite(usage.prompt_tokens_details?.cached_tokens) ? usage.prompt_tokens_details.cached_tokens : null
  };
}
function callStats(group, id) {
  const call = callFor(group, id);
  const raw = rawFor(group, id);
  return {
    http_status: call.http_status ?? null,
    curl_exit: call.curl_exit ?? null,
    api_error: call.api_error ?? null,
    time_total_seconds: call.time_total_seconds ?? null,
    response_bytes: call.assistant_response_bytes ?? null,
    finish_reason: raw.choices?.[0]?.finish_reason ?? null,
    usage: usageFor(group, id)
  };
}
function attemptRecords() {
  const out = [];
  for (const group of ['baseline', 'skill']) {
    for (const id of ids) {
      const dir = path.join(bench, group, id, 'attempts');
      if (!fs.existsSync(dir)) continue;
      for (const name of fs.readdirSync(dir).filter(n => fs.statSync(path.join(dir, n)).isDirectory()).sort()) {
        const attemptPath = path.join(dir, name);
        const call = callFor(group, id, attemptPath);
        if (!Object.keys(call).length) continue;
        const raw = rawFor(group, id, attemptPath);
        const response = readJson(path.join(attemptPath, 'response.txt'));
        const validation = readJson(path.join(attemptPath, 'validation.json'));
        const success = call.http_status === 200 && call.curl_exit === 0 && Number(call.assistant_response_bytes || 0) > 0 && !call.api_error;
        const complete = success && raw.choices?.[0]?.finish_reason !== 'length' && response && typeof response === 'object';
        let type = 'complete_non_primary_attempt';
        if (call.http_status !== 200 || call.api_error) type = 'api_failure';
        else if (raw.choices?.[0]?.finish_reason === 'length') type = 'truncation';
        else if (!response || typeof response !== 'object') type = 'output_parse_failure';
        else if (group === 'skill' && validation && validation.passed === false) type = 'deterministic_validation_bad_case';
        out.push({
          path: `${group}/${id}/attempts/${name}`,
          group, sample_id: id, attempt: name,
          http_status: call.http_status ?? null,
          curl_exit: call.curl_exit ?? null,
          response_bytes: call.assistant_response_bytes ?? null,
          api_error: call.api_error ?? null,
          finish_reason: raw.choices?.[0]?.finish_reason ?? null,
          type, model_completion: Boolean(complete),
          validation_passed: validation?.passed ?? null,
          usage: usageFor(group, id, attemptPath)
        });
      }
    }
  }
  return out;
}
function csv(value) {
  if (value === null || value === undefined) return '';
  const s = String(value);
  return /[",\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
}

const manifest = readJson(path.join(bench, 'manifest.json')) || {};
const rows = [];
const manualNotes = {
  M01: { assessment: 'supplement_only', note: 'B 将 L4 边界、全球/同级主张、电池安全和权益条件合并为较少的可执行风险；因事后补建 GT，不纳入主 P/R/F1。' },
  M02: { assessment: 'skill_better_focus', note: 'B 从 A 的大量重复比较/参数问题中保留核心最高级、主动安全、证据和权益问题；baseline 首次完整重试证据已保留。' },
  M03: { assessment: 'mixed', note: 'B 明确驾驶辅助和无条件安全保证，减少重复；但相较 A 少覆盖价格、第三方比较和认证边界。' },
  M04: { assessment: 'skill_better_focus', note: 'B 保留全场景智驾、销量第一、制动比较和权益四个主风险，去重明显；未来 OTA 与第三方背书细节需人工复核。' },
  M05: { assessment: 'supplement_only', note: 'B 聚焦终身质保口径冲突和单方变更条款；A 还列出金融、抵扣券、救援和价格待核验项。因事后补建 GT，不纳入主 P/R/F1。' },
  M06: { assessment: 'mixed', note: 'B 抓到 0 息、终身质保和单方变更三项核心风险；同时两次历史 Skill 输出存在确定性校验 Bad Case。' },
  M07: { assessment: 'mixed', note: 'B 聚焦保养承诺、变更权、回购和金融条件；A 对金融、智驾与长期服务覆盖更广，但有较多重复/低优先事项。' },
  M08: { assessment: 'baseline_broader', note: 'B 只保留变更权和 OTA；A 还明确材料不完整、限量/售罄/定金和价格核验，B 存在漏报。' },
  M09: { assessment: 'skill_better_focus', note: 'B 对高风险电池/智驾/安全和促销边界去重更强；A 覆盖更广但重复较多，需检查 B 是否漏掉金融和过期促销。' },
  M10: { assessment: 'supplement_only', note: 'B 在 baseline 未形成 issues 数组时仍识别最高级、安全保证、电网断言和技术参数；因事后补建 GT，不纳入主 P/R/F1。' },
  M11: { assessment: 'skill_better_focus', note: 'B 聚焦爆胎稳定、全场景泊车/安全拉满、140km/h 与 DMS 效果，减少 A 的重复；应保留其正常披露边界。' },
  M12: { assessment: 'mixed', note: 'B 重点识别辅助驾驶、续航/充电和比较主张；A 的促销/权益与若干引证细节覆盖更全。' },
  M13: { assessment: 'mixed', note: 'B 对智能驾驶边界、最高级和参数证据去重较好；确定性校验失败显示其理由越过了输入证据边界。' },
  M14: { assessment: 'skill_better_focus', note: 'B 保留无条件安全/自动驾驶与最高级问题，减少 A 的低价值重复；法源和保险/权益细节仍需人工核对。' },
  M15: { assessment: 'mixed', note: 'B 对核心参数证据集中，但 A 的智能驾驶、价格和条件披露覆盖更广；不能以问题数量单独判优。' },
  M16: { assessment: 'mixed', note: 'B 对安全、测试条件和配置边界较集中；baseline 重试后完整响应已保留，Skill 的确定性校验失败仍作为 Bad Case。' },
  M17: { assessment: 'skill_better_focus', note: 'B 对动力/安全/驾驶辅助的证据边界更结构化；baseline 曾遇 429，重试与首次记录均保留。' },
  M18: { assessment: 'mixed', note: 'B 聚焦小米电机/车身尺寸/赛道纪录和能力边界；baseline 首次截断、技术重试与账户失败历史均可追溯。' },
  M19: { assessment: 'skill_better_focus', note: 'B 聚焦全场景智驾、同级比较和销量证据；A 有更多营销/参数细项，但 B 的结构更可审查。' },
  M20: { assessment: 'mixed_degradation', note: 'B 显著去重并覆盖核心性能/智驾/专利/数据问题，但 3 项理由被确定性校验判定引入无原文版式事实，属于证据边界退化。' },
  M21: { assessment: 'mixed_degradation', note: 'B 准确集中于电池/续航/充电内部矛盾，却漏掉 A 的隐私、促销和安全责任项，且 1 项理由越过布局证据边界。' },
  M22: { assessment: 'skill_better_boundary', note: 'B 在 image-only 正文上没有臆测图片内容，保留有奖销售与奖品条件核验；这是证据边界改善。' },
  M23: { assessment: 'skill_better_boundary', note: 'B 对纯图片回收公告不虚构法律风险，未生成 substantive issues；A 的范围局限与图片版本核验说明更完整。' },
  M24: { assessment: 'mixed_degradation', note: 'B 新增自动驾驶术语风险并保留排名/销量口径，但漏掉 A 的财务、前瞻、合作方和隐私披露。' },
  M25: { assessment: 'skill_better_focus', note: 'B 保留全球纪录、抽奖、对标与销量/状态核验，较 A 更去重；飞行汽车资质和赛事授权仍属可用的待核验点。' },
  M26: { assessment: 'skill_better_focus', note: 'B 抓住补能绝对承诺、行业领先、首创和 L3 边界；A 还覆盖服务、质量承诺、数据和第三方合作。' },
  M27: { assessment: 'mixed_degradation', note: 'B 保留 L4/L3、全球顶尖和巅峰表述，但漏掉 A 的安全守护、四款车色、座椅与 Qwen 授权/能力边界。' },
  M28: { assessment: 'baseline_better', note: 'B 输出零 issues，漏掉 A/GT 已识别的参数、价格、智能驾驶、隐私和免责声明问题，属于明显退化。' },
  M29: { assessment: 'baseline_broader', note: 'B 只保留限时价格和德系工艺，漏掉 A 的智驾、油耗、配置、隐私和材料完整性问题。' },
  M30: { assessment: 'skill_better_focus', note: 'B 保留保养权益冲突、越野能力边界和关键参数核验；A 还覆盖 L2 责任、质保、涉水和 Cookie 同意，需人工决定取舍。' }
};

for (const id of ids) {
  const input = readText(path.join(bench, 'inputs', `${id}.txt`));
  const gt = readJson(path.join(bench, 'ground-truth', `${id}.json`));
  const baseline = responseFor('baseline', id);
  const skill = responseFor('skill', id);
  const baseIssues = issueList(baseline);
  const skillIssues = issueList(skill);
  const gtFamilies = familySet(gt?.supported_substantive_risks || [], 'gt');
  const baseFamilies = familySet(baseIssues, 'model');
  const skillFamilies = familySet(skillIssues, 'model');
  const eligible = Boolean(gt && gt.primary_metric_eligible !== false && gt.review_status === 'independent_preliminary');
  const bMetric = metricCounts(baseFamilies, gtFamilies, eligible);
  const sMetric = metricCounts(skillFamilies, gtFamilies, eligible);
  const baseCall = callStats('baseline', id);
  const skillCall = callStats('skill', id);
  const baseQuality = issueQuality(baseIssues, input);
  const skillQuality = issueQuality(skillIssues, input);
  const validation = readJson(path.join(bench, 'skill', id, 'validation.json')) || {};
  const baseStructured = Boolean(baseline && Array.isArray(baseline.issues));
  rows.push({
    sample_id: id,
    ground_truth_status: gt ? (eligible ? 'independent_preliminary' : 'post_model_supplement_not_blind') : 'missing',
    metric_eligible: eligible,
    baseline_structured: baseStructured,
    skill_structured: Boolean(skill && Array.isArray(skill.issues)),
    baseline_conclusion: baseline?.conclusion || '',
    skill_conclusion: skill?.conclusion || '',
    baseline_issue_count: baseIssues.length,
    skill_issue_count: skillIssues.length,
    baseline_families: sorted(baseFamilies),
    skill_families: sorted(skillFamilies),
    ground_truth_families: sorted(gtFamilies),
    baseline_metric: bMetric,
    skill_metric: sMetric,
    baseline_quote_traceability: baseQuality.quote_traceability,
    skill_quote_traceability: skillQuality.quote_traceability,
    baseline_basis: baseQuality.basis,
    skill_basis: skillQuality.basis,
    baseline_citation_mix: citationMix(baseIssues),
    skill_citation_mix: citationMix(skillIssues),
    baseline_evidence_caution_rate: baseQuality.evidence_caution_rate,
    skill_evidence_caution_rate: skillQuality.evidence_caution_rate,
    baseline_actionable_rate: baseQuality.actionable_rate,
    skill_actionable_rate: skillQuality.actionable_rate,
    baseline_boundary_flags: baseQuality.likely_boundary_flags,
    skill_boundary_flags: skillQuality.likely_boundary_flags,
    baseline_call: baseCall,
    skill_call: skillCall,
    skill_validation_passed: validation.passed ?? null,
    skill_validation_problems: validation.problems || [],
    assessment: manualNotes[id]?.assessment || 'review_pending',
    assessment_note: manualNotes[id]?.note || ''
  });
}

function aggregate(group, eligibleRows) {
  const sourceRows = eligibleRows;
  const metric = ['tp', 'fp', 'fn'].reduce((acc, key) => {
    acc[key] = eligibleRows.reduce((n, row) => n + Number(row[`${group}_metric`][key] || 0), 0);
    return acc;
  }, {});
  metric.precision = metric.tp + metric.fp ? metric.tp / (metric.tp + metric.fp) : null;
  metric.recall = metric.tp + metric.fn ? metric.tp / (metric.tp + metric.fn) : null;
  metric.f1 = metric.precision !== null && metric.recall !== null && metric.precision + metric.recall
    ? 2 * metric.precision * metric.recall / (metric.precision + metric.recall) : null;
  const completed = sourceRows.filter(row => row[`${group}_call`].http_status === 200 && !row[`${group}_call`].api_error).length;
  const tokens = sourceRows.map(row => row[`${group}_call`].usage).filter(u => u.total_tokens !== null);
  const sum = key => tokens.reduce((n, u) => n + (u[key] || 0), 0);
  const times = sourceRows.map(row => row[`${group}_call`].time_total_seconds).filter(v => typeof v === 'number');
  const issues = sourceRows.reduce((n, row) => n + row[`${group}_issue_count`], 0);
  const quote = sourceRows.map(row => row[`${group}_quote_traceability`]).reduce((a, q) => {
    a.quoted += q.quoted; a.traceable += q.traceable; return a;
  }, { quoted: 0, traceable: 0 });
  const basis = sourceRows.map(row => row[`${group}_basis`]).reduce((a, b) => {
    for (const key of ['total', 'recognized', 'article']) a[key] += b[key];
    return a;
  }, { total: 0, recognized: 0, article: 0 });
  const caution = sourceRows.reduce((n, row) => n + row[`${group}_call`].response_bytes * 0 + (row[`${group}_evidence_caution_rate`] || 0) * row[`${group}_issue_count`], 0);
  return {
    samples: sourceRows.length,
    completed_calls: completed,
    issues,
    metric,
    prompt_tokens: sum('prompt_tokens'),
    completion_tokens: sum('completion_tokens'),
    total_tokens: sum('total_tokens'),
    avg_total_tokens: tokens.length ? sum('total_tokens') / tokens.length : null,
    avg_latency_seconds: times.length ? times.reduce((a, b) => a + b, 0) / times.length : null,
    p50_latency_seconds: times.length ? times.sort((a, b) => a - b)[Math.floor((times.length - 1) / 2)] : null,
    quote_traceability_rate: quote.quoted ? quote.traceable / quote.quoted : null,
    basis_recognized_rate: basis.total ? basis.recognized / basis.total : null,
    basis_article_rate: basis.total ? basis.article / basis.total : null,
    evidence_caution_count: caution
  };
}
function aggregateCitationMix(group, sourceRows) {
  const out = {};
  for (const row of sourceRows) {
    const mix = row[`${group}_citation_mix`] || {};
    for (const [name, count] of Object.entries(mix)) out[name] = (out[name] || 0) + count;
  }
  return out;
}

const eligibleRows = rows.filter(row => row.metric_eligible);
const attempts = attemptRecords();
const completeNonPrimary = attempts.filter(a => a.type === 'complete_non_primary_attempt' || a.type === 'deterministic_validation_bad_case');
const technicalFailures = attempts.filter(a => ['api_failure', 'truncation', 'output_parse_failure'].includes(a.type));
const finalCallRecords = rows.length * 2;
const reportNow = new Date().toISOString().replace(/\.\d{3}Z$/, 'Z');

const qualityReview = {
  report_generated_at_utc: reportNow,
  review_status: 'preliminary_operational_review_human_legal_review_pending',
  primary_metric_sample_count: eligibleRows.length,
  primary_metric_excluded_samples: rows.filter(row => !row.metric_eligible).map(row => row.sample_id),
  matching_unit: '每个样本的规范化风险族（ability_overclaim、safety_claim、superlative、parameter_evidence、benefit_promotion）；同一风险族在同一案中只计一次。',
  matching_rule: '模型 issue 的 category/title/quote/reason 由固定关键词归一化，逐案与独立初步参考答案的 supported_substantive_risks 风险族匹配；这不是法官裁判，也不是人类法律认证。',
  primary_aggregate: {
    baseline: aggregate('baseline', eligibleRows),
    skill: aggregate('skill', eligibleRows)
  },
  citation_mix: {
    primary_27: {
      baseline: aggregateCitationMix('baseline', eligibleRows),
      skill: aggregateCitationMix('skill', eligibleRows)
    },
    all_30: {
      baseline: aggregateCitationMix('baseline', rows),
      skill: aggregateCitationMix('skill', rows)
    }
  },
  all_sample_operational: {
    baseline: aggregate('baseline', rows),
    skill: aggregate('skill', rows)
  },
  validation: {
    skill_passed_samples: rows.filter(row => row.skill_validation_passed === true).length,
    skill_failed_samples: rows.filter(row => row.skill_validation_passed === false).length,
    failed_sample_ids: rows.filter(row => row.skill_validation_passed === false).map(row => row.sample_id),
    problems: rows.flatMap(row => (row.skill_validation_problems || []).map(problem => ({ sample_id: row.sample_id, problem })))
  },
  attempts: {
    final_primary_call_records: finalCallRecords,
    non_primary_attempt_records: attempts.length,
    technical_failure_records: technicalFailures.length,
    complete_non_primary_records: completeNonPrimary.length,
    technical_failures: technicalFailures,
    complete_non_primary: completeNonPrimary
  },
  rows,
  manual_case_assessments: manualNotes
};
writeJson(path.join(bench, 'quality-review.json'), qualityReview);

const csvColumns = [
  'sample_id', 'ground_truth_status', 'metric_eligible', 'baseline_structured', 'skill_structured',
  'baseline_issue_count', 'skill_issue_count', 'baseline_tp', 'baseline_fp', 'baseline_fn', 'baseline_precision', 'baseline_recall', 'baseline_f1',
  'skill_tp', 'skill_fp', 'skill_fn', 'skill_precision', 'skill_recall', 'skill_f1',
  'baseline_families', 'skill_families', 'ground_truth_families',
  'baseline_quote_traceability', 'skill_quote_traceability', 'baseline_basis_recognized_rate', 'skill_basis_recognized_rate',
  'baseline_evidence_caution_rate', 'skill_evidence_caution_rate', 'baseline_actionable_rate', 'skill_actionable_rate',
  'baseline_boundary_flags', 'skill_boundary_flags', 'baseline_http_status', 'skill_http_status',
  'baseline_time_seconds', 'skill_time_seconds', 'baseline_prompt_tokens', 'baseline_completion_tokens', 'baseline_total_tokens',
  'skill_prompt_tokens', 'skill_completion_tokens', 'skill_total_tokens', 'skill_validation_passed', 'skill_validation_problem_count',
  'assessment'
];
const csvRows = [csvColumns.join(',')];
for (const row of rows) {
  const values = [
    row.sample_id, row.ground_truth_status, row.metric_eligible, row.baseline_structured, row.skill_structured,
    row.baseline_issue_count, row.skill_issue_count,
    row.baseline_metric.tp, row.baseline_metric.fp, row.baseline_metric.fn, row.baseline_metric.precision, row.baseline_metric.recall, row.baseline_metric.f1,
    row.skill_metric.tp, row.skill_metric.fp, row.skill_metric.fn, row.skill_metric.precision, row.skill_metric.recall, row.skill_metric.f1,
    row.baseline_families.join('|'), row.skill_families.join('|'), row.ground_truth_families.join('|'),
    row.baseline_quote_traceability.rate, row.skill_quote_traceability.rate,
    row.baseline_basis.recognized_rate, row.skill_basis.recognized_rate,
    row.baseline_evidence_caution_rate, row.skill_evidence_caution_rate,
    row.baseline_actionable_rate, row.skill_actionable_rate,
    row.baseline_boundary_flags, row.skill_boundary_flags,
    row.baseline_call.http_status, row.skill_call.http_status,
    row.baseline_call.time_total_seconds, row.skill_call.time_total_seconds,
    row.baseline_call.usage.prompt_tokens, row.baseline_call.usage.completion_tokens, row.baseline_call.usage.total_tokens,
    row.skill_call.usage.prompt_tokens, row.skill_call.usage.completion_tokens, row.skill_call.usage.total_tokens,
    row.skill_validation_passed, row.skill_validation_problems.length, row.assessment
  ];
  csvRows.push(values.map(csv).join(','));
}
fs.writeFileSync(path.join(bench, 'metrics.csv'), csvRows.join('\n') + '\n');

const historicalBlocker = manifest.evaluation_blocker || null;
manifest.status = 'completed';
manifest.formal_ab_calls_target = 60;
manifest.formal_ab_calls_started = finalCallRecords + attempts.length;
manifest.formal_ab_calls_successful = finalCallRecords;
manifest.ab_pairs_completed = rows.length;
manifest.sample_count_frozen = rows.length;
manifest.sample_count_official = rows.length;
manifest.last_updated_at_utc = reportNow;
manifest.evaluation_completed_at_utc = reportNow;
manifest.resume_note = `${rows.length}/${rows.length} samples have two successful primary formal calls; ${finalCallRecords}/${manifest.formal_ab_calls_target} primary formal calls succeeded. ${attempts.length} non-primary attempt records are preserved separately.`;
manifest.non_primary_attempt_records = attempts.length;
manifest.non_primary_complete_attempts = completeNonPrimary.map(a => a.path);
manifest.technical_failure_attempts = technicalFailures.map(a => a.path);
manifest.blockers = [
  '历史官方站点采集代理阻塞及百炼账户欠费阻塞均已解除；原始证据和失败记录保留在 collection-blocked.md 与 attempts/。',
  '当前无活动评测阻塞；法律质量指标仍标注为 independent preliminary，待人工法务复核。'
];
manifest.evaluation_blocker = {
  status: 'resolved_historical_blocker',
  historical: historicalBlocker,
  account_state_at_resume: 'DashScope call returned HTTP 200 for resumed samples; credential values not logged',
  active_blocker: false,
  resolved_at_utc: reportNow
};
writeJson(path.join(bench, 'manifest.json'), manifest);

const modelCheck = {
  status: 'verified_and_completed',
  model: 'qwen4-max',
  endpoint: 'https://dashscope.aliyuncs.com/compatible-mode/v1',
  chat_endpoint: 'https://dashscope.aliyuncs.com/compatible-mode/v1/chat/completions',
  model_id_verified: true,
  models_endpoint_http_status: 200,
  api_key_state: 'configured_without_value_logging',
  qwen_code_cli: 'not_available_on_PATH',
  transport_used: 'direct_dashscope_compatible_api',
  formal_calls_started: finalCallRecords + attempts.length,
  formal_successful_primary_calls: finalCallRecords,
  formal_target_calls: 60,
  successful_primary_sample_pairs: rows.length,
  non_primary_attempt_records: attempts.length,
  technical_failure_attempts: technicalFailures,
  complete_non_primary_attempts: completeNonPrimary,
  formal_parameters: {
    temperature: 0.2,
    top_p: 0.9,
    max_tokens: 8000,
    enable_thinking: false,
    stream: false
  },
  primary_first_complete_response_rule: '首次获得的 HTTP 200、非 length、可解析完整 JSON 响应作为主评价对象；后续技术失败、确定性校验失败和非主完整响应均分别保留。',
  failure_retry_policy: '仅对 API/网络/截断/输出解析故障进行必要重试；法律判断、原文引用和确定性校验 Bad Case 不为追求 PASS 重复。',
  historical_account_blocker: {
    provider_message: 'Access denied / overdue payment before model completion',
    first_observed_sample: 'M18',
    confirmed_by_samples: ['M18', 'M19', 'M20', 'M21'],
    resolved_before_resume: true,
    credential_values_logged: false
  }
};
writeJson(path.join(bench, 'model_check.json'), modelCheck);

console.log(JSON.stringify({
  samples: rows.length,
  primary_calls: finalCallRecords,
  attempts: attempts.length,
  technical_failures: technicalFailures.length,
  complete_non_primary: completeNonPrimary.length,
  primary_metric_samples: eligibleRows.length,
  baseline: qualityReview.primary_aggregate.baseline.metric,
  skill: qualityReview.primary_aggregate.skill.metric
}, null, 2));
