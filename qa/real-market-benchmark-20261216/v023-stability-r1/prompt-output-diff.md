# 精简前后 Prompt 与输出结构对照

## 模型与程序职责

| 能力 | 模型原始输出 | 程序派生/校验 |
|---|---|---|
| 法律判断 | 实质风险、证据待核验、代表性正常表述及理由/法源/建议 | 只做字段形状、引用、边界和条件性校验，不改写判断 |
| 七维复核 | 七项 `dimensions`，每项只有维度、状态、简短 note | 生成 canonical ID 和 `dimension_review.item_ids` |
| 数值核验 | `numeric_observations`：逐字 `source_quotes` + `legal_significance` | 计算表达式、结果、状态和 `NC-*`；不把算术信号直接等同虚假 |
| 兼容结构 | 不输出 `issues` | 从实质风险和待核验项生成旧版 `issues` 投影 |
| 稳定编号 | 不输出 `SR/VR/CI/NC` 编号 | 按数组顺序生成并保证关联一致 |
| Word 报告 | 不负责排版字段重复 | 读取最终结构，沿用现有 Word 入口 |

## 顶层字段变化

旧 V0.2.3 的模型合同要求直接返回：

`version`、`conclusion`、`summary`、`material_status`、`dimension_review`、`substantive_risks`、`verification_items`、`compliant_items`、`numeric_checks`，并允许兼容 `issues`。

Stability R1 的模型原始合同严格限定为：

`version`、`conclusion`、`summary`、`material_status`、`dimensions`、`substantive_risks`、`verification_items`、`compliant_items`、`numeric_observations`。

最终规范化对象仍提供企业流程需要的完整结构：

`dimension_review`、三层结果、`numeric_checks` 和 `issues` 均由程序补齐，因此 Word 和旧调用方不需要重新开发。

## 保留的法律能力

候选运行器仍按材料触发条件加载现有汽车、促销、金融隐私、第三方授权及证据边界参考文件；候选 `23-跨模型输出适配.md` 仅更新输出契约，不删除通用法源。运行时继续要求：

- 只有当前问题的正向 NOA/NCA/LCC/ACC/AEB/AES、自动跟车、车道保持、领航辅助等事实才能触发驾驶辅助专项法源；否定语义和无关全局术语不能触发。
- 外部测试报告、配置表、授权文件、隐私日志缺失优先进入 `verification_items`，不直接改写为宣传材料不完整或虚假。
- `quote` 必须是连续逐字子串；版式/视觉事实不能从建议、文件名或页面结构臆造。
- 同一事实、同一风险机制和同一处理措施才去重；不同数字、车型、权益条件、授权主体或业务责任人保留独立事项。

## 不能由程序代替的部分

程序不会凭空增加模型没有完成的法律审查，也不会把七维 `checked` 状态解释成已经发现或排除所有风险。若模型遗漏结果项、错误引用法源或没有保持条件性表述，候选版仍应失败并保存原始响应。
