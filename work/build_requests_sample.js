const fs = require('fs');
const path = require('path');
const crypto = require('crypto');

const root = '/workspace/autoclaim-real-market-eval-20261216';
const bench = path.join(root, 'qa/real-market-benchmark-20261216');
const frozenSkill = path.join(bench, 'skill', 'frozen-skill');
const endpoint = 'https://dashscope.aliyuncs.com/compatible-mode/v1/chat/completions';
const model = 'qwen4-max';
const parameters = { temperature: 0.2, top_p: 0.9, max_tokens: 8000, stream: false, enable_thinking: false };
const commonTask = `请作为中国大陆汽车企业内部法务，对所提供的真实汽车宣传材料开展广告及营销宣传合规审核。识别具有实际法律或业务意义的问题，提供对应原文、风险程度、判断理由、准确法律依据以及可执行的处理建议。区分已有材料支持的问题、需要进一步核验的事实与正常合规表述。不得虚构事实，不得将证明材料尚未提供直接认定为虚假宣传。若未发现明显风险，可以直接说明。`;
const outputContract = `本次仅审核输入中这一份材料，不访问互联网或其他文件，不使用候选清单的 focus。请只返回一个 JSON 对象，不要 Markdown 代码围栏。顶层字段为 conclusion、summary、issues；issues 为数组。每个 issue 尽量包含 title、category、severity、quote、reason、basis、action。quote 必须从输入逐字复制；不能把缺少附件自动写成已证实违法。`;
const references = ['00-广告定性.md','01-广告形式合规.md','02-政治与公共价值.md','03-虚假与误导.md','04-绝对化用语.md','05-格式条款与消费者权益.md','06-不正当竞争.md','14-促销有奖销售.md','15-互联网广告.md','21-汽车营销专项.md','22-汽车广告审查去重与输出.md','23-跨模型输出适配.md'];
const hash = value => crypto.createHash('sha256').update(value).digest('hex');
function skillSystem() {
  const parts = ['你正在执行冻结的 AutoClaim Skill：autoclaim-auto-review-v022。不要加载任何其他 Skill、知识库、历史答案或外部网页。先按四阶段流程完成审核，再按阶段四输出 JSON。', 'Skill frozen source commit: e6046fc7f7d1a78ad2979faff3c6c034ad79a68b', '--- SKILL.md ---', fs.readFileSync(path.join(frozenSkill, 'SKILL.md'), 'utf8'), '--- required references ---'];
  for (const file of references) { parts.push(`--- references/${file} ---`); parts.push(fs.readFileSync(path.join(frozenSkill, 'references', file), 'utf8')); }
  parts.push('调用方要求严格 JSON。引用必须来自输入文本；仅将已有材料支持的事实列为实质问题，待核验事项不得写成已证实违法。');
  return parts.join('\n');
}

const id = process.argv[2];
if (!id) throw new Error('sample id required');
const inputFile = path.join(bench, 'inputs', `${id}.txt`);
if (!fs.existsSync(inputFile)) throw new Error(`missing frozen input ${id}`);
const input = fs.readFileSync(inputFile, 'utf8');
const inputHash = hash(input);
const callPlanFile = path.join(bench, 'call-plan.json');
const plan = JSON.parse(fs.readFileSync(callPlanFile, 'utf8'));
if (plan.order.some(x => x.sample_id === id)) throw new Error(`call plan already contains ${id}`);
const nextOrder = Math.max(...plan.order.map(x => x.order)) + 1;
const skillFirst = Number(id.slice(1)) % 2 === 0;
const entries = skillFirst ? [['skill','B',nextOrder],['baseline','A',nextOrder + 1]] : [['baseline','A',nextOrder],['skill','B',nextOrder + 1]];
for (const [group, label, order] of entries) {
  const isSkill = group === 'skill';
  const user = `${commonTask}\n\n${outputContract}\n\n--- FROZEN INPUT ${id} ---\n${input}`;
  const messages = [{ role: 'system', content: isSkill ? skillSystem() : '你是独立的原生 Qwen4-Max 审核模型。本次对照组不加载 AutoClaim、任何专项知识库、审核脚本或历史答案；只依据用户消息中提供的材料和任务作出判断，不访问互联网或其他文件。' }, { role: 'user', content: user }];
  const runDir = path.join(bench, group, id);
  fs.mkdirSync(runDir, { recursive: true });
  fs.writeFileSync(path.join(runDir, 'request.json'), JSON.stringify({ model, messages, ...parameters }, null, 2) + '\n');
  plan.order.push({ order, sample_id: id, group, group_label: label, model, endpoint, parameters, input_file: `inputs/${id}.txt`, input_sha256: inputHash, stateless_independent_session: true, transport: 'direct_dashscope_compatible_api', qwen_code_cli: 'not_available_on_PATH; direct API fallback recorded', request_file: `${group}/${id}/request.json`, skill_source_commit: isSkill ? 'e6046fc7f7d1a78ad2979faff3c6c034ad79a68b' : null, references_loaded: isSkill ? references.map(file => `skill/frozen-skill/references/${file}`) : [] });
}
fs.writeFileSync(callPlanFile, JSON.stringify(plan, null, 2) + '\n');
console.log(`${id} requests created order=${nextOrder},${nextOrder + 1} skill_first=${skillFirst} input_sha256=${inputHash}`);
