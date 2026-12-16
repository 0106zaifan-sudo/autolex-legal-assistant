# 2026 真实汽车营销 A/B 评测：采集阻塞记录

## 状态

本轮正式评测尚未开始。候选清单已读取并完成 30 条计数与 NIO 排除词扫描，但没有任何一条被认定为“冻结样本”。没有创建 A/B 模型输出，也没有计算法律质量指标。

基准 Skill 提交为 `e6046fc7f7d1a78ad2979faff3c6c034ad79a68b`，评测分支为 `eval/autoclaim-real-market-20261216`。Skill 目录仅从该提交复制到 `skill/frozen-skill/`，未作修改。

## 证据

当前云环境状态为 restricted egress，`network_policy.state` 为 `enforced`，自定义 allowlist 只有 `dashscope.aliyuncs.com`，另有预置包管理域名。对候选官方站点的代表性只读请求均被代理拒绝：

| URL 主机 | 结果 |
|---|---|
| `www.xiaopeng.com` | `CONNECT tunnel failed, response 403` |
| `www.avatr.com` | `CONNECT tunnel failed, response 403` |
| `www.byd.com` | `CONNECT tunnel failed, response 403` |
| `www.saicmotor.com` | `CONNECT tunnel failed, response 403` |

这不是企业网页返回的 403，而是云代理在连接阶段拒绝。候选 JSON 自身的状态为 `candidate_sources_only_not_collected_or_tested`，并明确说明没有完整正文、脚注、活动规则或快照，因此不能将候选的 `focus` 或标题当作广告输入。

## 已核对项目

- Qwen Code 版本：`0.29.10`。
- 百炼 `/compatible-mode/v1/models` 实际返回模型 ID：`qwen4-max`。
- `DASHSCOPE_API_KEY` 运行变量状态：ready；密钥值未读取或输出。
- 候选样本数：30。
- NIO、蔚来、乐道、萤火虫等排除品牌匹配数：0。
- 正式 A/B 调用：0/60。

## 不能据此声称的结论

当前没有冻结材料、原始广告文本、网页快照或活动细则，因而不能声称完成真实材料采集、30 对 A/B 审核、precision/recall/F1、法源准确率、Bad Case 分析或 AutoClaim 业务价值结论。历史 AutoClaim/Qwen3.5 结果也没有被移作本轮样本。

## 继续条件

需要在云环境中放行候选官方站点（至少 `xiaopeng.com`、`avatr.com`、`byd.com`、`gacgroup.com`、`saicmotor.com`、`xinhuanet.com`、`people.com.cn`、`sina.com.cn` 等实际重定向主机），或提供每条材料的官方完整网页快照/导出文件。放行后应重新建立连接，逐条保存完整正文、脚注、条件和来源日期，计算哈希后再启动 60 次正式调用。
