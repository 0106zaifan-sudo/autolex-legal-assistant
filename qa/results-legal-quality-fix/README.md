# 2026-12-14 法律质量修复真实模型回归

这是在临时副本中使用 Qwen Code 0.29.10、模型 `qwen3.5-plus` 和本修复分支 Skill
执行的真实会话产物。`*.raw.json` 是 structured output 原始 JSON，`*.json` 是经
normalize 后的报告，`*.validation.json` 是确定性校验结果，`*.changes.json` 是规范化变更，
`*.stream` 是会话事件证据。保存的会话未发现 API key、Authorization 或 Bearer 字符串。

实际运行 16 个独立会话：B、X09、X05（三次）、N4、X10、N3、R03、R04，以及五个
规则回归摘录（S-near-zero、S-absolute、S-conditioned、first-self-test、proof-material）；
其中 S-near-zero 在补充“无依据时提出核验”规则后重测一次。最终保存的 15 份报告均
structured output 成功且通过确定性校验；补充重测也通过。
structured output 成功，14/14 确定性校验通过；X05 三次均为一个
`benefit_terms_conflict` 高风险问题。

R03/R04 使用仓库中已保存的业务材料 `qa/business-materials/R03|R04/clean-input.txt`。
四个 S/first-self-test 输入是本次新增的最小回归摘录，见 `qa/real-case-fixtures/`；
它们不是上汽官网完整材料。

本次任务指定的真实文件 `智己L6宣传合规审核报告.md` 和
`智己L6审核结构化输出.json` 在当前环境未找到，故没有把任何此处的回归摘录冒充为
真实 L6 端到端报告。临时副本及完整会话证据仍位于：
`/tmp/autoclaim-v022-qwen-real-20261214/`。

## 会话指标

| 案例 | duration_ms | total_tokens | 结果 |
|---|---:|---:|---|
| B | 78400 | 92238 | 通过 |
| X09 | 79788 | 119181 | 通过 |
| X05-1 | 71650 | 114373 | 通过 |
| X05-2 | 68178 | 85732 | 通过 |
| X05-3 | 62446 | 93247 | 通过 |
| N4 | 60164 | 93031 | 通过 |
| X10 | 63777 | 93284 | 通过 |
| N3 | 71856 | 93306 | 通过 |
| R03 | 56186 | 65787 | 通过 |
| R04 | 58375 | 81642 | 通过 |
| S-near-zero（修复后重测） | 68345 | 101401 | 通过 |
| S-absolute | 43671 | 63889 | 通过 |
| S-conditioned | 60334 | 109093 | 通过 |
| first-self-test | 65197 | 119304 | 通过 |
| proof-material | 96259 | 107280 | 通过 |
