# 广告合规 Skill 独立复现记录

**状态：已导入完整上游文件；尚未通过 Agent 运行与模型审查结果的端到端验证。**
本实验分支不接入、不替换或修改 AutoClaim Review 的现有功能。

## 开源来源与许可证
- 原仓库：https://github.com/zh-xx/legal-assistant-skills
- 原目录：`ad-compliance-review/`
- 固定上游提交：`3094afd0b68aba332febae333fb5599c19e5ff49`
- 上游许可：Apache-2.0，完整原文位于 `.agents/skills/ad-compliance-review/LICENSE`。
- `SKILL.md`、全部 `references/` 和 `scripts/generate_report.js` 均原样复制，没有改写上游内容。
- 分支来源：AutoClaim `feature/auto-sales-claim-compliance-skill-v01` 的提交 `18224976de4d38c1257b6bf1bb494b6b9e4a5521`。

## 在 Codex 中独立试用
1. 切换到本实验分支，重启或刷新 Codex 会话，使其发现项目级 `.agents/skills/ad-compliance-review`。
2. 发送“请使用 `$ad-compliance-review` 审核以下虚构汽车广告素材，按原始四阶段流程输出报告；每项指出原文、规则依据与待核验事实。”
3. 将原版输出与原 AutoClaim 的输出分开存档，先记录差异，不直接接通原项目。
4. 重点检查：是否正确识别广告；有无误报漏报；是否识别优惠条件、引用依据、行业专项；有无将“缺乏证明材料”直接断言为违法。

## Word 导出验证
上游的 `scripts/generate_report.js` 是独立 Node.js 生成器，依赖 `docx` NPM 包。需先在受控测试环境准备依赖，再执行：
```bash
node .agents/skills/ad-compliance-review/scripts/generate_report.js <input.json> [output.docx]
```
注意：导出报告功能不能证明广告审查逻辑正确；审查逻辑是由 Agent 按 `SKILL.md` 执行的。

## 后续评估假设
上游已涵盖通用广告规则，但没有独立的汽车行业专项参考文件。汽车辅助驾驶、续航、充电、优惠附加条件、终身权益相关规则拟作为**独立增量**设计；实施前应验证法源时效性和已有 AutoClaim 的识别质量。

## 当前不做
不修改主分支、不合并、不上线、不上传真实企业资料、不使用真实个人数据、不调用付费模型。
