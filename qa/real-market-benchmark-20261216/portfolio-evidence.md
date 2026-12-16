# AutoClaim 作品集代表性案例证据

以下案例均来自本轮真实官方材料和真实 qwen4-max 响应。路径只指向仓库证据，不复制大段原文；展示时应同时打开 `sources/Mxx/source.txt`、A/B response 和 `skill/Mxx/validation.json`。

## 案例 1：从大量营销表述压缩为可执行风险清单（M02）

- 材料：小鹏 G6 超级增程上市稿，`sources/M02/source.txt`。
- A：`baseline/M02/response.txt`，主结果 14 个 issue，覆盖大量同级/全球/第一、主动安全、数据和权益问题。
- B：`skill/M02/normalized.json`，主结果 7 个 issue；集中保留六项最高级、全球/唯一、主动安全结果性表述、枪击/碰撞引证、成本测算和权益条件。
- 价值：展示 Skill 的汽车专项去重、从“第一/最强”回到比较范围与证据台账的能力。
- 风险：baseline 曾出现 JSON 中途结束和多次 `length`，均在 `baseline/M02/attempts/01`–`04` 保留；B 的非主重复完整结果在 `skill/M02/attempts/01`，首次主结果仍是原已完成结果。

## 案例 2：先行样本中补足高风险法务边界（M10）

- 材料：比亚迪第二代刀片电池及闪充技术新闻稿，`sources/M10/source.txt`。
- A：`baseline/M10/response.txt`；响应完整但缺少 `issues` 数组，风险主要停留在 summary。
- B：`skill/M10/normalized.json`；明确列出全球最快/最领先主张、全生命周期安全保证、绝不会伤害电网、充电参数和免费闪充权益核验。
- 价值：展示结构化 Skill 能把新闻稿中的电池安全、充电性能和战略规划拆成可执行的证据要求。
- 限制：M10 的 ground truth 是事后补充，不能用于主 P/R/F1；B 仍需人工核对标准版本、测试报告和权益协议。

## 案例 3：证据缺失时不臆测（M22/M23）

- M22 官方正文为图片承载，`sources/M22/official-api.json`、`sources/M22/` 图片快照和 `inputs/M22.txt` 均保留“未做 OCR、不从缺失转写推断”的边界。
- B：`skill/M22/normalized.json` 只把“进球送车”的有奖销售要素、奖品条件列为核验事项，没有捏造图片中的期限、概率或奖品车型。
- M23：`skill/M23/normalized.json` 无 substantive issues；这比凭标题或回收网点名单直接认定违法更可取。
- 对照：A 的 `baseline/M22/response.txt`、`baseline/M23/response.txt` 更强调取证完整性和潜在风险。两组差异可用于展示“发现风险”与“尊重证据边界”的权衡。

## 案例 4：专项能力提升伴随证据退化（M20/M21）

- M20 B：`skill/M20/normalized.json` 将 AEB/G-AES、全场景爆胎/全天候、自动泊车、专利编号、测试数据和健康功效集中列示，较 A 更利于人工审查。
- 但 `skill/M20/validation.json` 有 3 个 driver-assistance-specific basis 缺少原文事实，属于“汽车专项引用抢跑”退化；没有重试或删除原结果。
- M21 B：`skill/M21/normalized.json` 准确抓住页面内部电池容量、续航和快充 SOC 冲突，但漏掉 A 的 Cookie/隐私、促销和驾驶人责任项；另有 1 个版式事实校验失败。
- 价值：作品集可以同时证明 AutoClaim 的收益与失败边界，而不是只展示 PASS 案例。

## 案例 5：明显退化案例（M28/M29）

- M28 A：`baseline/M28/response.txt` 识别热效率/参数、起售价、ADAS 边界、NOA、座舱尺寸、隐私留资和配置免责声明；B：`skill/M28/normalized.json` 为 0 issue。该案是必须纳入演示的漏报退化。
- M29 A：`baseline/M29/response.txt` 识别“比肩德系”、限时价格、AI 补盲、WLTC、后排尺寸、标配范围、隐私和车型归属；B：`skill/M29/normalized.json` 仅保留价格和比较工艺。该案说明去重过度会损失业务检查面。

## 案例 6：真实运行可靠性证据（M17/M18）

- M17 的 `baseline/M17/attempts/01/call.json` 是真实 429，后续完整响应保留；不是用模拟结果填补。
- M18 的 Skill 组先有账户欠费 HTTP 400（`skill/M18/attempts/01`、`02`），充值恢复后取得完整 B 主结果；baseline 的截断、后续技术重试和完成结果也在对应目录保存。
- 价值：展示真实生产评测需要把 API 状态、账户恢复和法律结果分层记录，不能只保存最终 PASS。

## 可引用的总体数据

| 证据 | A | B |
|---|---:|---:|
| 主结果样本 | 30 | 30 |
| 主结果 issue 数 | 394 | 132 |
| 27 案风险族 proxy F1 | 0.514 | 0.638 |
| quote 可追溯率 | 98.7% | 100% |
| 平均耗时 | 73.81s | 29.16s |
| 平均 total tokens | 10,419.8 | 20,424.2 |
| Skill 确定性校验 PASS | — | 22/30 |

展示这些案例时，应同时说明：这是 30 份样本的工程评测，ground truth 尚待人类法务复核，不宣称行业总体法律准确率，也不把结构校验通过率当作法律准确率。
