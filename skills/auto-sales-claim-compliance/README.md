# AutoClaim Review — 汽车销售宣传合规核验 Skill（V0.2）

适用于 Agent Skills 目录规范的中国大陆汽车销售宣传**风险初筛** Skill。包含 `SKILL.md` 工作流程、法源目录、离线规则程序及回归测试；独立于 AutoLex 既有代码，不改动原应用。

## 单一法务审核报告

工作台只显示一份《宣传合规审核报告》，按优先级直接列出问题关键词、引用原文、法律风险及对应法源；确有事实数值冲突时可展开关联证据。缺少材料本身不构成违规结论。原有 JSON 证据链、图片标注、OCR 授权与报告追问继续保留。旧业务/法务 HTML 字段仅作为同一报告的兼容别名，不对应两个界面。不生成广告语。

## V0.6 React 审核工作台

Codespaces 快速启动和验收见 [V0.6 验收说明](V06_ACCEPTANCE.md)。原有 CLI 和 Streamlit 入口可继续使用。

## 开始使用

```bash
python3 scripts/review.py -i examples/sample_input.json -o review.json
python3 -m unittest discover -s tests -v
```

或在支持 Agent Skills 的编程助手中加载本目录，然后提交文案及可用证据，由代理按 `SKILL.md` 执行法源核验、语义复核和报告整理。

## 产品边界（以最初合规审查定位为准）

AutoClaim Review 只做汽车宣传主张的风险识别、原文定位、风险分级、法律依据线索、事实与证据关联、业务审核意见、法务复核与报告导出。**不生成或重写广告语，不提供可直接投放的替代营销文案；不自动认定违法、批准发布或把缺少证据等同于虚假宣传。**

完整约束见 [SKILL.md](SKILL.md) 的“产品范围”，后续开发与回归测试必须遵循。

## 当前能力

- 文本逐字定位、风险分级、条号及官方页面挂接；基于相同输入稳定输出 JSON。
- 初始规则覆盖绝对化用语、销售排名、辅助驾驶能力夸大、续航、价格、服务承诺及安全保证。
- 证明材料只登记为“已提交待核验”；不会被模型或脚本直接视作有效证据。
- 不接外网、不使用模型 API，不自动认定违法、查证产品真假、核验法规时效性或批准广告发布。

## 下一步

- 加入真实但匿名的宣传素材，按人工 Gold Set 评测误报与漏报。
- 打通用户手册/检测报告的可靠检索和版本差异核对。
- 建立法规更新流程与法务审核归档记录；完善图片/视频宣传审查。

**注意：这是离线风险初筛工具，不构成正式法律意见。**

## 开源借鉴与原创边界

结构上参考 [Anthropic Marketing Claims Review](https://github.com/anthropics/claude-for-legal/blob/main/product-legal/skills/marketing-claims-review/SKILL.md)、[Anthropic Skill Creator](https://github.com/anthropics/skills/blob/main/skills/skill-creator/SKILL.md)、[obra/superpowers](https://github.com/obra/superpowers) 以及中文 [claim-evidence-matrix](https://github.com/CSlawyer1985/legal-skillhub/blob/main/skills/claim-evidence-matrix/SKILL.md) 的方法论；本项目 Python 程序、合成测试案例与中国法源映射独立编写，没有直接复制第三方源码或直接套用外国法。

## 已知局限

详见 [evals/known_limitations.md](evals/known_limitations.md)。例如跨句暗示、变体价格表达、竞品对比、充电描述变体和某些否定语境仍会漏报或误报。离线规则程序不会自动批准发布；法律解释与产品证据仍须人工复核。

## V0.4 · 图文宣传审核（2026-12-07）

工作台新增「图片 / 图文 PDF」模式：支持 JPG/PNG/WebP 和最多六页 PDF；对包含数字文字层的 PDF 离线提取文字行及页面坐标。图片、扫描 PDF 必须明确勾选同意并使用 `qwen3.5-ocr` 的 `advanced_recognition`，通过官方返回的旋转矩形定位文字，无法定位则不画框；无 API Key 不会调用云服务。可选 `qwen3-vl-plus` 对主标题与免责声明的视觉关系生成**待人工复核线索**，只接受与 OCR/PDF 原始行逐字一致的引文，不自动改变风险等级或批准投放。

输出包含红/橙/蓝标注的 PNG，可下载单页或多页 ZIP，仍可导出结构化 JSON。标注是 **文字行范围**，而不是逐字边界，尚未证明图片暗示、脚注显著性或法律适用已完成审查。

代码：`scripts/visual.py`（离线提取、OCR 请求、审核坐标绑定、模型候选关系、标注输出），`visual_workbench.py`（工作台页面），`tests/test_visual.py`（伪造模型响应的本地测试）。运行：`python -m unittest discover -s tests -v`。

### 隐私与调用费用

- 视觉模型调用必须先明确勾选授权，不默认上传宣传图。除 OCR 的**对应页面图片**和视觉关系分析的**对应页面图片及 OCR 文字行**，程序不向模型传送产品事实 JSON。
- 每次按下开始审核将重新调用所选模型，可能计费；OCR 最多三页。匿名用户或共享端口不应公开使用此演示工作台。
- `.env.example` 仅记录配置字段，不要在工作台输入真实密钥，也不要将密钥提交到 GitHub。Codespaces 端口应保持 Private。
- PDF 文件最大 12 MB、六页；图片最多 1600 万像素，服务端限制图片上传大小。复杂长篇广告、完整视觉暗示和法律现行性仍需人工复核。

官方技术依据：
- [百炼 Qwen OCR 图像文字与坐标](https://help.aliyun.com/zh/model-studio/qwen-vl-ocr)
- [百炼 Qwen-VL OpenAI 兼容调用](https://help.aliyun.com/zh/model-studio/qwen-vl-compatible-with-openai)
