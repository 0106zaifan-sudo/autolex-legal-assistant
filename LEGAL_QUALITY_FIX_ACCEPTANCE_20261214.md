# AutoClaim Skill v0.2.2 法律质量修复与回归验收

## 1. 范围与基线

- 远端恢复分支已同步：`origin/recovery/autoclaim-skill-v022`
- 基线提交：`01c97d8ae07b76cebfaeeb629a3754a850d29d29`
- 修复分支：`fix/autoclaim-v022-legal-quality-20261214`
- Skill：`.agents/skills/autoclaim-auto-review-v022/`
- Skill 名称和四阶段流程未改变；`report-v022.schema.json` 未扩充类别。
- `AUTOCLAIM_ORIGIN.json` 保留 `version: 0.2.2-rc1`，增加 `legal_quality_fix: 2026-12-14` 与基线提交字段，用于区分线上旧版。

上游 `ad-compliance-review`、旧 AutoClaim、v0.1、主仓库 `main` 及 Word 生成脚本均未修改。

## 2. 缺陷与最小修复

### P0：第二十八条第二款项号错配

原因分层：扩展规则此前没有把两项的事实类型写成明确映射；确定性校验器只检查结构、原文和驾驶辅助法源，不检查项号；因此模型或人工模板把科研/统计证明材料写成第（四）项时不会被拦截。

修复内容：

1. `references/21-汽车营销专项.md`、`22-汽车广告审查去重与输出.md`、`23-跨模型输出适配.md` 明确写出：
   - 第二十八条第二款第（三）项：虚构、伪造或无法验证的科研成果、统计资料、调查结果、文摘、引用语等证明材料；
   - 第二十八条第二款第（四）项：虚构使用商品或者接受服务的效果。
2. 三份规则同时要求区分“材料未提供/来源待核验”和“已证明证明材料虚假或无法验证”，不因附件缺失直接认定第（三）项。
3. `scripts/validate_output.py` 增加窄范围 `article_28_mapping_errors()`：科学/统计证明材料与第（四）项错配、使用商品/服务效果与第（三）项错配均返回失败。该检查不判断事实是否已经证明。
4. `qa/test_legal_quality_fix.py` 增加正、反两组项号回归和缺证据不等于已证明的测试。

### P1：安全性能分类边界

规则新增“几乎不可能失控”“极大降低失控概率”等带概率或程度限定表述的边界：它们不自动归入 `unconditional_safety_guarantee`；只有已有测试条件、统计口径、车型范围或数据冲突时，才可用现有 `verified_parameter_conflict` 表示核验问题。明确的“永远不会发生碰撞事故”仍保留 `unconditional_safety_guarantee`。没有新增 Schema 类别。

Qwen 真实回归：初次裸输入曾输出无明显风险；规则补充“无工况、数据或来源时提出同一主张下低优先级核验项”后重测，`S-near-zero` 输出 `verified_parameter_conflict/低`，没有误归无条件安全保证；`S-absolute` 输出 `unconditional_safety_guarantee/高`；有工况、报告编号和限制条件的 `S-conditioned` 输出无明显风险。最终保存的 S-near-zero 报告为修复后重测版本。

### P1：“全球首款”与《广告法》第十一条

规则现在区分企业自有测试、统计、调查资料与明确引用的第三方研究/调查/引用语。首创主张需核对认定时间、比较范围、技术定义、方法和留存记录；只有第三方引证才按第十一条和 2026 年《广告引证内容执法指南》核对出处、范围等，不因“首款”或未附公开第三方链接自动认定违法。

Qwen 真实回归：`R04` 对“行业首个整车智能辅助驾驶系统”输出 `superlative/中`，理由为首创事实依据待核验而非自动认定第九条违法；`first-self-test` 输出首创核验问题并单列“全系标配”参数核验，均通过 Schema 与确定性校验。

### P2：广告定性与技术论证

扩展 Skill 的阶段一及 `references/00-广告定性.md` 不再把“自有媒介 + 客观介绍 + 无推销”写成通用三项豁免条件，改为结合主体、推广目的、受众、传播场景和交易引导综合判断。四阶段顺序不变。

`references/21` 增加 10FIT 等可靠性指标的边界：没有整车测试报告、适用边界和因果证明，不得从指标外推整车失控概率或直接认定不当技术外推。`R03` 真实回归对有条件的“安全兜底一年”输出无明显风险，没有把“城市领航辅助”缺少 L2/L3 等级自动变成能力夸大。

## 3. 修改文件

### Skill 与规则

- `.agents/skills/autoclaim-auto-review-v022/SKILL.md`
- `.agents/skills/autoclaim-auto-review-v022/AUTOCLAIM_ORIGIN.json`
- `.agents/skills/autoclaim-auto-review-v022/references/00-广告定性.md`
- `.agents/skills/autoclaim-auto-review-v022/references/21-汽车营销专项.md`
- `.agents/skills/autoclaim-auto-review-v022/references/22-汽车广告审查去重与输出.md`
- `.agents/skills/autoclaim-auto-review-v022/references/23-跨模型输出适配.md`
- `.agents/skills/autoclaim-auto-review-v022/scripts/validate_output.py`

### 回归测试与证据

- `qa/test_legal_quality_fix.py`
- `qa/real-case-fixtures/`：本次最小摘录和说明，不是完整智己 L6 官方材料
- `qa/results-legal-quality-fix/`：15 个 Qwen 独立会话的 raw/normalized/changes/validation/stream 产物及指标说明

未修改 `normalize_output.py`、`report-v022.schema.json`、`generate_report.js`、原版 references 01–20 和许可证。

## 4. 自动化回归

| 检查 | 命令/范围 | 实际结果 |
|---|---|---|
| Python 单元测试 | `PYTHONDONTWRITEBYTECODE=1 python -m unittest discover -s qa -p 'test_*.py'` | 25/25 通过 |
| Schema + 确定性校验 | `qa/results-legal-quality-fix` 的 15 份规范化报告 | Schema 15/15；validator 15/15 |
| 既有 v0.2.2 结果 | `qa/results-v0.2.2` | 15 份 Schema/validator 均通过 |
| 既有 rc1 修复结果 | `qa/results-v022-rc1-fix` | 8 份 Schema/validator 均通过 |
| Word 导出 | `node .agents/skills/autoclaim-auto-review-v022/scripts/generate_report.js qa/word-sample.json <临时docx>`；`unzip -t` | DOCX 生成成功，压缩包无错误 |
| 故意失败传播 | `test_runner_validation_propagation.py`、`test_v0222_regressions.py` | 非零状态正确传播，失败不计为通过 |

历史 `results-pre-*`、`results-v022-rc1-fix-first` 中的故意失败样本保持原样，未用修改预期答案掩盖缺陷。

## 5. Qwen Code 真实回归

环境：Qwen Code `0.29.10`、模型 `qwen3.5-plus`、当前修复副本、原有 JSON Schema 和确定性校验器；每案独立会话。首轮 15 个会话全部成功；补充规则后仅重测 S-near-zero 1 次，最终保存的 15 份报告均 structured output 成功、validator 通过。完整产物见 `qa/results-legal-quality-fix/`，临时会话证据另存于 `/tmp/autoclaim-v022-qwen-real-20261214/`。

| 案例 | 实际结果 |
|---|---|
| B | `ability_overclaim/高`、`superlative/中`、`safety_comparison/中` |
| X09 | `superlative/中`、`unconditional_safety_guarantee/高`；未引用驾驶辅助专项法源 |
| X05（3 次） | 每次仅一个 `benefit_terms_conflict/高`，无重复问题 |
| N4 | `unconditional_safety_guarantee/高`；普通汽车安全未套用工信部专项法源 |
| X10 | 一个 `promotion_eligibility_conflict/高` |
| N3 | 一个 `benefit_terms_conflict/中` |
| R03 | `未发现明显风险`；保留经济损失/服务兜底与零事故保证的边界 |
| R04 | 一个 `superlative/中`，首创事实待核验 |
| S-near-zero | 一个 `verified_parameter_conflict/低`，要求补充依据但没有误归无条件安全保证 |
| S-absolute | 一个 `unconditional_safety_guarantee/高` |
| S-conditioned | `未发现明显风险` |
| first-self-test | `superlative/中` + `verified_parameter_conflict/中` |
| proof-material | 一个 `verified_parameter_conflict/低`，引用第十一条；未生成第二十八条项号错配 |

## 6. 智己 L6 真实材料限制

本环境中未找到用户指定的 `智己L6宣传合规审核报告.md`、`智己L6审核结构化输出.json`，也没有可读取的本轮附件副本。官方 URL 仅作为用户提供的待核验来源，未将网页不可见内容补写进输入。因此本轮完成的是规则、确定性校验和独立 Qwen 回归，不宣称智己 L6 真实报告的端到端复测通过。收到两份真实文件后，应在不改 Skill 的前提下重新运行该单案，并重点检查第（三）/（四）项和“几乎不可能失控”分类。

## 7. 剩余风险

1. 确定性项号检查只拦截明确写出的错配，不替代律师判断证明材料是否已被证明虚构、伪造或无法验证。
2. “全球首款”事实仍需企业提供完整技术定义、时间、范围和留存材料；模型输出的“待核验”不是违法结论。
3. 安全性能主张的真实性仍依赖测试条件、统计口径和整车技术资料；无证据时不得把“无明显风险”理解为性能已被证实。
4. 本报告不是对上汽智己 L6 真实官网新闻稿的最终法律意见。
