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
