# AutoClaim Review — 汽车销售宣传合规核验 Skill

面向中国大陆汽车销售宣传审核场景的 Agent Skills 目录。包含 Skill 工作流程、官方法源索引、离线规则核验程序、JSON 输入输出及单元测试。

## 安装与调用

- 在支持 Agent Skills 的 Codex、Claude Code 等工具中，将本目录加载为一个 Skill。根据宿主工具的版本使用其指定的 skills 目录或配置方法。
- 单独执行规则初筛：

    python3 scripts/review.py -i examples/sample_input.json -o review.json

- 运行回归测试：

    python3 -m unittest discover -s tests -v

Python 3.10+，仅使用标准库，无需模型 API 密钥或外部依赖。

## 目前支持

绝对化用语、销量排名、辅助驾驶表述、续航性能、优惠价格、终身服务或升级承诺、安全绝对保证；逐字定位文案，输出风险优先级、法源链接、证据需求和修改建议。

**重要：这不是自动违法认定/广告批准系统。** 法规有效性、广告形式、产品真实能力、价格政策和材料证明力须人工核查。无规则命中也不表示已合规。

## 未来迭代

基于真实脱敏的广告样本建立人工标注 Gold Set，评估误报/漏报；结合产品手册和检测报告进行证据绑定；扩充图像/视频分析、版本管理和法规更新提醒。


## V0.2 更新（2026-12-07）

本版新增部分充电性能主张、续航中文数字、排名表达、辅助驾驶及安全承诺的否定语境过滤，以及主张—证据矩阵和离线规则评测。

运行命令：

    python3 -m unittest discover -s tests -v
    python3 scripts/evaluate.py --dataset evals/seed_cases.json --output eval_report.json
    python3 scripts/evidence_matrix.py -i examples/sample_input.json -o evidence_matrix.md
    python3 scripts/evidence_matrix.py -i examples/sample_input.json --format json -o evidence_matrix.json

42 条合成案例是临时人工设计标签，包含开发时已参考的样本，不构成真实广告法务 Gold Set 或业务准确率。2026-12-07 本地结果：33/33 单元测试通过，42 条合成案例中 35 条类别集合完全匹配（类别 TP=25、FP=1、FN=6）。具体盲区见 [evals/known_limitations.md](evals/known_limitations.md)。规则未命中不能视为合规，提交证据不等于验证证明力，更不能自动批准发布。

架构思路参考 [Anthropic Marketing Claims Review](https://github.com/anthropics/claude-for-legal/blob/main/product-legal/skills/marketing-claims-review/SKILL.md)、[Skill Creator](https://github.com/anthropics/skills/blob/main/skills/skill-creator/SKILL.md) 和 [obra/superpowers](https://github.com/obra/superpowers)。中国法源映射、规则程序与合成测试独立编写。
