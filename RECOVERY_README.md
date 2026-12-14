# AutoClaim Skill v0.2.2 recovery branch

这是从 `/workspace/autoclaim-auto-review-v02.2-experiment-20261212/` 恢复的独立候选版本，保留真实 v0.2.2-rc1 实验 Skill、Schema、确定性校验程序、输入材料、规范化 JSON 结果、验收报告和 diff。

## 分支与来源

- 分支：`recovery/autoclaim-skill-v022`
- 上游基线：`38809af808ad9fad211eb83a63b8516c13b61fe1`
- 上游分支：`experiment/ad-compliance-skill-upstream-20261210`
- Skill 目录：`.agents/skills/autoclaim-auto-review-v022/`
- Skill 元数据版本：`0.2.2-rc1`
- 上游 Skill：`.agents/skills/ad-compliance-review/`，未覆盖
- 许可证：Apache-2.0，原文件保留

## 安装与调用

将 `.agents/skills/autoclaim-auto-review-v022/` 复制到目标项目的 `.agents/skills/` 下，在 Codex 或 Qwen Code 项目会话中使用：

```text
/autoclaim-auto-review-v022
```

该 Skill 不包含 API Key、凭据或 Qwen 私密配置。Qwen 实测需要调用方自行配置 Qwen Code 0.29.10、`qwen3.5-plus` 和合法模型访问权限。

## 本地复现实验

以下命令是历史运行器的原始调用入口；运行器默认读取 `/tmp/autoclaim-qwen-cli/node_modules/.bin/qwen`，如果本机路径不同，应在本地副本中配置 Qwen CLI 路径，不修改 Skill 规则：

```bash
python -m unittest -v qa/test_quality_adapter.py qa/test_runner_validation_propagation.py
python qa/run_business_regression.py R03 R04 X09 N4 X05 N3
python qa/run_qwen_v022.py B C E J K-new N1 N2 N3 X03 X05 X09 X10 N4
```

历史最终结果、校验结果和前后 diff 保存在 `qa/`；原始 Qwen stream、stderr、临时日志和 Python 缓存没有纳入恢复分支，以避免提交临时运行数据和敏感环境信息。保留的 `results-*/*.json` 是结构化结果、变更记录及校验记录，不是 API 凭据。

## 版本核验

Skill 文件 SHA-256 见 `.agents/skills/autoclaim-auto-review-v022/` 的外部恢复记录及 `V0.2.2_RC1_FIX_ACCEPTANCE_REPORT.md`。关键文件包括：

- `SKILL.md`
- `references/00-广告定性.md` 至 `references/23-跨模型输出适配.md`
- `scripts/generate_report.js`
- `scripts/normalize_output.py`
- `scripts/validate_output.py`
- `LICENSE`
- `AUTOCLAIM_ORIGIN.json`

本分支只恢复已有源码和验收材料，不把 v0.2 或 v0.2.1 通过改名伪装成 v0.2.2，也不修改 main。
