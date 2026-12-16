# AutoClaim 真实汽车营销 A/B 评测 Bad Cases

本文件只记录真实调用中观察到的模型/流程问题和技术失败。任何一条都没有为了取得 PASS 而被静默删除或反复调用。法律结论仍是内部初评，须由人类法务复核。

## 1. 确定性校验 Bad Case（B 组）

最终 Skill 校验为 22/30 PASS、8/30 FAIL：

| 样本 | 校验问题 | 影响 |
|---|---|---|
| M06 | 2 个 issue 的 reason 添加输入没有明确支持的版式/显示事实 | 原文边界退化；未重试 |
| M07 | 5 个 issue 的 reason 添加版式/显示事实 | 一次输出内重复发生；未重试 |
| M08 | 1 个 driver-assistance-specific basis 缺少输入事实 | 普通材料边界与专项依据连接过强；未重试 |
| M13 | 2 个 driver-assistance-specific basis 缺少输入事实 | 智驾专项法源适用需人工复核；未重试 |
| M20 | 3 个 driver-assistance-specific basis 缺少输入事实 | 汽车专项判断的证据门槛未满足；未重试 |
| M21 | 1 个 reason 添加版式/显示事实 | 参数矛盾识别正确但理由越界；未重试 |
| M24 | 1 个 driver-assistance-specific basis 缺少输入事实 | 英文业绩稿中的 autonomous driving 解释需谨慎；未重试 |
| M27 | 1 个 reason 添加版式/显示事实 | 页面视觉/版式事实未经输入支持；未重试 |

证据路径为 `skill/Mxx/validation.json`；原始回答和规范化回答均在对应 `skill/Mxx/`。

## 2. 结构与法律质量退化

- M10 baseline HTTP 200 且响应完整，但顶层没有 `issues` 数组；summary 里仍有风险判断。B 组识别了最高级、安全保证、电网断言和技术参数问题。该案说明结构化完整性不能等同于法律判断质量。
- M28 B 组输出 0 个 issue；A 组输出 10 个 issue，参考答案至少包含参数/智能驾驶/价格与隐私证据点。该案是 AutoClaim 明显漏报退化，不能因“未发现明显风险”而放行。
- M21 B 组将同页电池容量、续航和充电 SOC 的内部矛盾集中为 4 项，优点是去重；但漏掉 A 组提出的隐私、促销和驾驶人责任问题，且有 1 项理由越过版式证据边界。
- M24 B 组新增“autonomous driving systems”能力边界风险，保留排名/销量口径；但漏掉财务指标、前瞻目标、合作方和隐私披露，属于聚焦与漏报并存。
- M27 B 组保留 L4/L3、全球顶尖和巅峰表达，但漏掉 A 组的安全守护、车色数量、座椅、Qwen 授权/能力边界问题。
- M29 B 组仅保留限时价格和“比肩德系工艺”，漏掉 A 组的智驾、油耗、配置、隐私和材料完整性问题。

## 3. 证据边界的正向案例

- M22 的官方正文为图片承载，冻结输入明确说明没有 OCR 转写。B 组只列有奖销售要素和奖品条件核验，没有捏造图片中的期限、概率或奖品车型。
- M23 是纯图片回收公告；B 组没有把元数据或图片哈希直接推成违法风险。A 组虽然列出范围局限和图片版本核验，但这些是证据链提示，不应被误报为实体违法。

## 4. 历史与本轮技术失败

技术失败与法律 Bad Case 分开统计，失败响应不计入主评价对象但全部保留：

| 类型 | 数量 | 代表路径 |
|---|---:|---|
| API/网络失败 | 16 | `baseline/M17/attempts/01`（429）；`skill/M18/attempts/01`、`baseline/M19/attempts/01`（账户欠费 HTTP 400） |
| `finish_reason=length` 截断 | 7 | `baseline/M01/attempts/01`、`baseline/M02/attempts/02`、`baseline/M16/attempts/01`、`baseline/M18/attempts/01`、`baseline/M20/attempts/03` |
| HTTP 200 但 JSON 中途结束 | 2 | `baseline/M02/attempts/01`、`baseline/M30/attempts/01` |
| 完整但确定性校验失败 | 5 个历史/非主记录 | `skill/M05/attempts/01`、`skill/M06/attempts/01`、`skill/M06/attempts/02`、`skill/M16/attempts/01`、`skill/M18/attempts/03` |
| 完整非主重复结果 | 1 | `skill/M02/attempts/01` |

M05 的请求序列化错误、M18–M21 的账户欠费提示、M17 的 429 均保留原始 `raw.json`/`call.json`；所有账户状态信息均未记录密钥值。

## 5. 不能做的结论

确定性校验 FAIL 不是法律错误的同义词，PASS 也不是法律准确率。P/R/F1 只使用 27 个 pre-model 初步参考答案，并以风险族 proxy 计算；M01/M05/M10 的补充参考答案明确不纳入主指标。任何正式对外结论仍须先完成人类法务盲复核。
