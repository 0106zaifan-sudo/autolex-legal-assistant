# AutoClaim Review 对话 V1 API 契约

后端聊天契约版本为 `1.0`。审核 Skill 继续使用 [POST /api/review 与审核契约](API_REVIEW_CONTRACT.md)。对话端由 `POST /api/chat` 根据本轮指令决定是否执行同一套审核，审核时在 `review` 字段返回原接口的完整响应。两个接口均为同步 HTTP。聊天结果里的文字按纯文本呈现。

## 能力探测

以下是 `GET /api/chat/settings` 的响应示例。

```json
{
  "api_version": "1.0",
  "assessment_version": "1.0",
  "review_available": true,
  "legal_chat_configured": false,
  "cloud_review_available": false,
  "limits": {
    "metadata_bytes": 65536,
    "message_chars": 4000,
    "history_messages": 12,
    "history_chars": 12000,
    "history_message_chars": 2000,
    "report_context_claims": 20
  }
}
```

### Qwen3.5-Plus 接入（私有验收）

默认模板以 `AUTOCLAIM_CHAT_MODEL=qwen3.5-plus` 作为对话模型示例，审核引擎的 `QWEN_MODEL` 不随之更改。使用北京地域的百炼账户，在 **Codespaces Secrets** 中单独设置 `DASHSCOPE_API_KEY`，并在服务端运行环境设置 `AUTOCLAIM_CHAT_MODEL=qwen3.5-plus`。设置 Secrets 后须重新创建或重启 Codespace，重启 Python 服务让变量生效。请勿在前端 `VITE_*` 变量、网页输入框、仓库文件、提交日志或工单中粘贴密钥。

部署前应检查模型是否对该百炼账户及地域开放。访问私有端口的 `GET /api/chat/settings`，仅能证明变量配置存在；还需先授权，再通过一条虚构汽车广告法律咨询实际调用验证 `model_status=used`。遇到 401/403、额度不足或供应商错误，应保持诚实降级；不可标记为真实调用通过。

**费用说明：** 10 元可用余额是账户级余额，不是 AutoClaim 的单独调用预算；仅凭应用端变量无法设置精确的 8 元硬性止损。应在阿里云费用中心设置可用的预算/预警与服务限制，并在平台侧核查计费。不要用私有演示端口公开提供无限制模型访问。

自由咨询使用服务端百炼兼容接口。显式设置 `AUTOCLAIM_CHAT_MODEL`（例如 `qwen-plus`）及 `DASHSCOPE_API_KEY` 启用，可通过 `AUTOCLAIM_CHAT_URL` 指定受限的百炼 HTTPS 兼容端点。配置探测不尝试调用接口，权限、额度和网络以实际请求结果为准。`cloud_review_available` 沿用现有审核密钥的可用性探测。浏览器无需模型密钥或服务端配置详情。

## 提交一轮消息

`POST /api/chat` 需要请求头 `X-AutoClaim-Chat: 1`。无文件的问答可用 `application/json`。上传材料或粘贴较长文案时使用 `multipart/form-data`，将下方 JSON 放入字符串字段 `chat`。在页面中发请求时由浏览器给 FormData 设置 multipart 边界。

```json
{
  "message": "那只写去年全国销量第一可以吗？",
  "history": [
    { "role": "user", "content": "汽车广告声称销量第一，需要提供什么？" },
    { "role": "assistant", "content": "需要核对统计来源、指标、时间范围和地区。" }
  ],
  "service_hint": "consultation",
  "consent": { "chat": true, "case_context": false }
}
```

| JSON 字段 | 约定 |
| --- | --- |
| `message` | 本轮自然语言，默认空。可以单独提问、给审核指令，或与材料同时提交。空消息必须有材料。文字短输入支持明确命令如「请审核以下文案：……」。长文案用表单 `text`。 |
| `history` | 本轮以前按时间顺序排列的可发送消息，只允许 `user` / `assistant` 及 `content`。同一请求最多 12 条、单条 2,000 字、总计 12,000 字。先在前端移除超额旧消息并提示用户覆盖范围。 |
| `service_hint` | 可选 `review`、`verify`、`consultation`。欢迎页的服务选择只作提示，执行依据是当前消息。 |
| `case_id` | 客户端生成的不透明案件 ID，允许 1–64 位 ASCII 字母、数字、下划线、连字符。有主材料、事实/证明附件或报告上下文时必传。独立咨询可省略。 |
| `report_token` | 后端返回的当前报告上下文。报告追问、同案重审时连同 `case_id` 传入。 |
| `consent.chat` | 严格布尔值，默认 `false`。为 `true` 时允许本轮消息及提交的历史消息发给云端自由咨询模型。消息或历史里粘贴的文字也在此授权范围内。 |
| `consent.case_context` | 严格布尔值，默认 `false`。与 `chat: true` 一起使用，可将当前报告的有界摘要发给云端自由咨询模型。摘要可含主张原文片段、适用范围、证据比对数值与状态。 |

FormData 支持 `chat`、`text`、`material`、`settings`、`product_fact_files`、`evidence_files`。除 `chat` 外，字段沿用审核契约。主材料选择 `text` 或 `material` 之一。可重复两个附件字段，合计最多 6 份，每份最多 4 MiB，整份 HTTP 请求最多 13 MiB（含表单开销）。主材料文件最多 12 MiB，纯文字最多 50,000 字，图文 PDF 最多 6 页。JSON 请求及 multipart 的 `chat` 字段各受 64 KiB UTF-8 限制，Token 占用这一预算。

```bash
curl -fsS http://127.0.0.1:8502/api/chat \
  -H 'X-AutoClaim-Chat: 1' \
  --form-string 'chat={"case_id":"ad-1","message":"用证据核验这段文案","service_hint":"review"}' \
  --form-string 'text=CLTC续航650公里。' \
  --form-string 'settings={"product_model":"星海","product_configuration":"远行版"}' \
  -F 'product_fact_files=@spec.txt' \
  -F 'evidence_files=@lab.pdf'
```

聊天模型接收已授权的消息、所选历史和报告摘要，以及材料是否已提交等路由信息。FormData 里的原广告全文、文件名、原始附件及报告 HTML/图片不会传给聊天模型。审核请求中的 `settings.semantic`、`ocr`、`full_ocr`、`vision` 各自控制审核的云端步骤。开启任何云端审核步骤都必须另传 `settings.consent: true` 并配置服务端密钥。图像和原生文字的云端使用范围沿用审核契约。两类授权独立，事实和证明附件在本地解析。请在用户给出本轮授权前，将广告原文放在本地审核字段并从待发送的历史中移除材料和报告内容。

## 响应

HTTP 200 的公共字段为 `api_version`、`case_id`（无案件为 `null`）、`type`、`intent`、`source`、`model_status`、`reply`。客户端可用 `type` 渲染，`reply` 可直接显示到消息流。`intent` 可能为 `review`、`verify`、`rereview`、`consultation`、`report_followup`、`clarify`、`out_of_scope` 或 `null`。

| `type` | `source` | 界面行为及附加字段 |
| --- | --- | --- |
| `clarification` | `system` | 显示短问题。仅上传时附加 `received`，包含 `material`、`product_fact_files`、`evidence_files`。此时只是接收确认，解析状态在真实审核后返回。 |
| `review` | `review_skill` | 显示 `reply` 与 `report_card`。保留 `review` 原始响应及 `report_token`。 |
| `answer` | `cloud_model` | 显示 `answer.observations`、`answer.analysis`、`answer.question`（空字符串时省略）、`answer.sources` 与 `answer.legal_boundary`。若同时显示 `reply`，避免重复展示分析或问题。 |
| `unavailable` | `system` | 显示诚实降级文案，可继续输入明确审核指令离线运行。 |
| `out_of_scope` | `system` | 显示适用领域，留在当前会话。 |

`model_status` 为 `not_used`、`used`、`not_configured`、`consent_required`、`case_consent_required`、`timeout`、`access_denied`、`provider_error` 或 `invalid_response`。云端模型仅负责意图判断时，审核响应中的来源仍是 `review_skill`。审核 Skill 自身的模型和降级状态查看 `review.report.ai_status` 及 `warnings`。模型故障不生成替代咨询答案。`401/403`、超时、无效响应分别触发相应状态，服务端不传回原始供应商响应。单次聊天模型调用的网络超时为 15 秒，无自动重试。

以下是一条独立咨询的响应示例。

```json
{
  "api_version": "1.0",
  "case_id": null,
  "type": "answer",
  "intent": "consultation",
  "source": "cloud_model",
  "model_status": "used",
  "reply": "需要核对排名来源、统计期间及范围。\n所列依据来自静态法源目录，现行效力未实时核验。以上为中国大陆汽车宣传合规的初步分析。正式使用前须核对法源现行效力、事实和适用范围，并由专业人员复核。",
  "answer": {
    "observations": ["提问涉及去年的汽车销量排名。"],
    "analysis": "需要核对排名来源、统计期间及范围。",
    "question": "",
    "sources": [
      {
        "id": "AD-11",
        "title": "中华人民共和国广告法",
        "provision": "第十一条",
        "note": "引证数据资料真实性、准确性、出处和适用范围",
        "url": "https://www.samr.gov.cn/zw/zfxxgk/fdzdgknr/fgs/art/2023/art_5474cf75173c45d6a0379730fb4e8d97.html",
        "snapshot_date": "2026-12-07",
        "current_effect_verified": false
      }
    ],
    "legal_boundary": "所列依据来自静态法源目录，现行效力未实时核验。以上为中国大陆汽车宣传合规的初步分析。正式使用前须核对法源现行效力、事实和适用范围，并由专业人员复核。",
    "report_id": null
  }
}
```

以下是同案重审成功时的报告卡片示例。

```json
{
  "report_id": "AC-BB8AD93E7F01CB54",
  "supersedes_report_id": "AC-9CB22753A92D880F",
  "claim_count": 2,
  "risk_count": 1,
  "outcome_counts": { "fact_conflict": 1, "wording_risk": 0, "evidence_insufficient": 0, "no_issue_found": 1 },
  "risk_counts": { "high": 0, "medium": 1, "needs_review": 0 },
  "priority": "fact_conflict",
  "priority_text": "优先核对同范围冲突数据、原始证明与适用条件。",
  "assessment_outcome": "fact_conflict",
  "ai_status": "disabled",
  "focus": null
}
```

`risk_count` 及 `risk_counts` 排除 `no_issue_found`。优先级为 `high`、`fact_conflict`、`needs_review`、`manual_review`。识别到审查重点时，`focus` 另外给出 `categories`、`claim_count`、`risk_count`，完整报告仍覆盖同一份原材料。使用 `review.report.claims`、`review.report.assessment`、`review.report.extracted_facts` 和 `review.report.attachments` 渲染内容，图文定位使用 `review.report.visual_review` 及 `review.pages`。业务及法务 HTML 分别读取 `review.reports.business_brief` 和 `review.reports.legal_detailed`，与 JSON、原图及标注 PNG 对应同一个 `report_id`。

## Work 集成顺序

1. 单选服务只设置 `service_hint`。仅上传时显示确认和一个选择问题，待用户明确任务后，用同一个 `case_id` 重新发送页面内暂存的原材料。正在执行审核时，页面可展示等待状态。
2. 审核成功后，将 `report_card`、`review` 和 `report_token` 作为一组保存在页面内存。直接走 `/api/review` 的旧调用方式仍可用。需要可追问的报告时，通过 `/api/chat` 生成带 Token 的审核快照。
3. 追问传当前案件的 Token 与相关消息即可。获得本轮授权后，模型可解释当前报告的前 20 条以内的主张及其有限证据摘要。更多主张可从完整报告中查看，或经用户授权将所需片段复制到消息。
4. 追加后重审时，传当前 Token、同一份主材料、已有附件和新增附件，连同最新适用的审核设置。成功返回新的报告 ID 和 Token。校验 `case_id` 仍是页面的当前案件，且 `supersedes_report_id` 等于发出该请求时仍使用的报告 ID，再更新当前卡和下载目标。将被取代的编号标记为历史结果。并行响应由客户端凭案件 ID 和前序编号舍弃过期结果。
5. 更换广告时创建新的案件 ID、清空报告 Token 和上一案件的历史及暂存附件。服务器使用签名校验报告所属案件及主材料指纹。服务端无会话存储，页面负责维护最新报告及历史归属。Token 是有时限的签名数据，按敏感材料处理，仅保存在页面内存中。Token 有效期为 12 小时。若服务进程重启，默认需重新出报告。多进程或要求跨重启校验时，在各服务进程提供同一随机 `AUTOCLAIM_CHAT_CONTEXT_SECRET`（至少 32 字节）。

## 请求失败

错误响应格式为 `{"api_version":"1.0","error":{"code":"invalid_case","message":"…"}}`。

| HTTP | `error.code` | 含义 |
| --- | --- | --- |
| 400 | `invalid_request`、`invalid_message`、`invalid_history`、`invalid_case`、`invalid_report_token`、`invalid_service_hint`、`invalid_consent`、`empty_turn`、`invalid_review_input` | 字段、长度、文件或审核设置不合法。图片或扫描广告缺少可提取文字时可在用户明确授权后启用广告 OCR。 |
| 403 | `invalid_request_source` | 缺少约定的来源请求头。 |
| 409 | `invalid_report_token`、`case_mismatch`、`case_material_mismatch`、`report_context_required`、`case_attachments_missing` | Token 过期、签名无效、案件不符、主材料替换或追加重审未带旧附件。按提示刷新上下文、补齐材料或切换案件。 |
| 413 | `request_too_large` | 超出 JSON、表单或总请求限制。 |
| 415 | `unsupported_media_type` | 请求媒体类型不受支持。 |
| 503 | `review_failed` | 审核中断。保留原报告及当前材料，可重试。 |

云端不可用时，离线可识别常见的明确审核、核验及重审指令。自由表达的法律咨询、隐含意图和报告解释需要授权及真实模型。事实附件识别范围及人工作业边界见审核契约。所有法源均来自静态官方目录，V1 需要人工核对其现行效力。本服务用于私有集成。
