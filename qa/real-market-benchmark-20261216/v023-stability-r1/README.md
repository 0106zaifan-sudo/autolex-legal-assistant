# AutoClaim V0.2.3 Stability R1

这是基于 `f0ba3d2a15c6721ae355b3e574095b1e9b21a6aa` 的独立运行稳定性候选版。它只处理输出截断、结构冗余和已发现的结构校验问题，不覆盖原 V0.2.2/V0.2.3 Skill、30 份冻结材料或历史模型响应。

当前状态：

- 候选版本：`0.2.3-stability-r1`
- 模型配置：`qwen4-max`，temperature 0.2、top_p 0.9、max_tokens 8000、非流式、关闭 thinking
- 离线模型调用：0 次
- 账户恢复后的首轮正式预算：最多 3 份材料，计划为 M13、M24、M28；默认不自动技术重试
- 候选锁定哈希：见 `candidate-hashes.json`
- 历史 41 次调用元数据、3 份完整响应和所有失败/截断记录：继续位于 `../v023/representative/`

证据文件：

- `truncation-analysis.md`：25 次截断、13 次 HTTP 400 和 3 次完整响应的根因分析
- `prompt-output-diff.md`：精简前后提示词、模型字段和程序派生字段对照
- `offline-test-results.json` 及三个 `offline-tests-*.log`：既有 41/41、候选 10/10、合计 51/51 的离线记录
- `offline-replay.json`：M08、M24、M29 历史响应的只读校验回放
- `final-report.md`：本轮结论、未完成的真实回归闸门和复现命令

本目录不包含新的真实模型响应；这是有意保持的账户恢复前安全边界。
