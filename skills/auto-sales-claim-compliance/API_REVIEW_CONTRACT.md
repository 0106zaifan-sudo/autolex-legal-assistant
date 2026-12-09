# AutoClaim Review 后端接口与 Work 集成

结构化审核版本为 `assessment_version: "1.0"`。通过 `GET /api/settings` 探测。HTTP 审核沿用 `POST /api/review` 和请求头 `X-AutoClaim-Review: 1`。

## 提交材料

使用 `FormData`。广告材料必填，在 `material` 和 `text` 中提供一项。两项同时发送时沿用文件优先。支持 UTF-8 TXT/Markdown、PDF、JPEG、PNG 和 WebP。广告文件上限为 12 MiB，图文 PDF 上限为 6 页，文字上限为 50,000 字符。

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `text` | 字符串 | 粘贴的广告文案 |
| `material` | 文件 | 单份广告材料 |
| `settings` | JSON 字符串 | 原有 `material_id`、`product_model`、`channel`、人工 `product_facts`、人工 `evidence` 和模型开关。可增加 `product_configuration`，用于匹配明确登记的车型配置。 |
| `product_fact_files` | 可重复的文件字段 | 可选产品事实附件 |
| `evidence_files` | 可重复的文件字段 | 可选证明附件 |

两种可选附件字段合计最多 6 份，每份 1 字节至 4 MiB，请求总量仍为 13 MiB，含 multipart 开销。已有人工登记可与附件同时提交，两个登记列表各最多 100 条。附件解析成功的记录返回在 `report.extracted_facts`，人工记录仍原样返回在 `report.product_facts` 和 `report.evidence`。解析出的事实最多 100 条。

可选附件在本地处理。支持 UTF-8 TXT、Markdown、CSV、JSON 和带文字层的 PDF，PDF 上限 25 页，每份提取文字上限 100,000 字符。CSV 首行包含 `kind,value`。JSON 可采用记录数组或 `{"product_facts": [...]}`。原生 PDF、TXT 和 Markdown 优先识别明确的“车型：”“配置：”“测试工况：”标签与数值记录。

```text
车型：星海
配置：远行版
测试工况：CLTC
续航里程：620公里
```

| `kind` | `value` | 用于比对的可选字段 |
| --- | --- | --- |
| `range_km` | 公里 | `product_model`、`configuration`、`standard`、`range_type`（`electric`、`combined`、`real_world`） |
| `price_yuan` | 人民币元 | `product_model`、`configuration`、`price_kind`（`starting_price`、`promotion_price`、`list_price`、`net_price`、`vehicle_price`、`on_road`、`down_payment`、`monthly_payment`）、`conditions` |
| `charge_minutes` | 分钟 | `product_model`、`configuration`、`soc_start`、`soc_end`、`charge_range_km`、`conditions` |
| `charge_power_kw` | 千瓦 | `product_model`、`configuration`、`power_kind`（峰值用 `peak`）、`conditions` |
| `driving_level` | 0–5 | `product_model`、`configuration` |

`conditions` 可用“贷款购车”这类短文本，多个条件以顿号分隔。带条件的比较依赖可定位的文本和明确范围。SKU 编码、术语同义关系和复杂证明条件需要人工判断。建议在附件中写明车型、配置、工况和条件。原生文本附件的车型范围缺失时仍提供事实候选和位置，数值冲突须有可比的车型范围。使用“车型：”和“配置：”标题可在广告中绑定不同主张的适用范围。

```bash
curl -fsS http://127.0.0.1:8502/api/review \
  -H 'X-AutoClaim-Review: 1' \
  --form-string 'text=CLTC续航650公里。' \
  --form-string 'settings={"product_model":"星海","product_configuration":"远行版","material_id":"AD-1"}' \
  -F 'product_fact_files=@spec.txt' \
  -F 'evidence_files=@lab.pdf'
```

## 读取结果

响应保留 `report`、`pages` 和 `readable_report`。对用户只提供一份《宣传合规审核报告》，逐项展示原文、风险理由与法源链接。`reports.legal_detailed` 和 `reports.business_brief` 为历史客户端兼容字段，**返回同一份 HTML**，不得再作为两份不同报告使用。`readable_report` 与二者一致。JSON、图片定位和 HTML 对应同一 `report_id`。

| 字段 | 格式 |
| --- | --- |
| `report.assessment` | `outcome`、`claim_count`、按主结论统计的 `outcome_counts` |
| `report.claims[]` | `id` 如 `C-001`、原有规则条目 `finding_id` 或 `null`、`category`、`risk`、`quote`、`span`、`source`、`metric`、`qualifiers`、`outcome`、`issues`、`fact_check`、`evidence_relations`、`legal_bases` |
| `claims[].issues[]` | `type`、`reason`、`action`、`legal_basis_ids` |
| `claims[].qualifiers[]` | `type`、`quote`、与主张使用同一原文坐标的 `span`，例如价格附加条件、工况、SOC、驾驶员义务 |
| `claims[].scope` | 已解析的 `product_model`、`configuration`，取明确的广告标题或设置。无单独范围时可缺省。 |
| `report.findings[]` | 保留旧字段与 `F-xxx` 级定位，增加 `claim_id` 和本轮审核字段。历史规则可能将充电增加的里程独立列项，结构化结果会把它归到同一充电主张。 |
| `report.attachments[]` | `id` 如 `AUTO-DOC-001`、`filename`、`role`、`content_sha256`、`status`、`warnings`、`unread_pages`、`extracted_fact_count` |
| `report.extracted_facts[]` | 每条的 `id`、`source_id`、`kind`、`value`、适用字段、`source_location`、`source: "attachment_unverified"` 和附件用途 |
| `report.reference_checks[]` | 附件原文定位的条件、义务或版本范围差异候选，包括 `claim_id`、`category`、`reason`、`reference.filename`、`reference.page`、`reference.line`、`reference.quote`。仅建立待确认的对照，不推定附件真伪或数值必然可比。 |
| `claims[].evidence_relations[]` | `basis` 为 `registered_quote`、`fact_comparison` 或 `verbatim_reference_excerpt`，包含 `status`、`source_id` 等。事实比对行还包含 `fact_id`、数值和单位；跨资料条目包含 `reference_excerpt`、文件名、页码/行号。 |
| `report.visual_review.claim_locations` | 图文模式按 `C-xxx` 查页码、真实文字行矩形 `rect` 和 `source` |
| `report.input_fingerprint` | 当前输入及有效配置的 SHA-256 字符串。可用于标识审核快照。 |

主结论按 `fact_conflict`（适用范围内数值冲突）、`reference_discrepancy`（已定位的参考材料表述差异，适用范围待核验）、`wording_risk`（表述风险）、`evidence_insufficient`（证据不足）、`no_issue_found`（未发现问题）的顺序确定。一项可有多条 `issues`。用户界面只显示一份法务报告，结构化 JSON 保留未发现问题的条目。所有结果仍保留人工审核要求。

`numeric_conflict_pending_human_review` 代表存在可比记录冲突，`numeric_match_unverified` 代表数值一致且仍待核查。`numeric_bound_consistent_unverified` 代表可比记录满足宣传数值门槛，仍需核实。新 `condition_scope_mismatch_pending_review` 代表配置、价格口径、SOC 或其他条件缺失或不一致。比较列表保留各相关事实的比对状态。仅提供附件、登记证明、数值匹配或模型候选时，仍需核查证明力。原有 `submitted_evidence` 继续保存与广告原文匹配的人工证据登记；自动关联从 `evidence_relations` 读取。

附件状态为 `extracted`、`partial`、`no_facts_extracted`、`no_text` 或 `unreadable`。同时显示 `report.warnings` 及附件对应警示。无法解析的可选附件不会阻断广告审核。超限、空附件或缺少广告材料返回 `400 {"error":"..."}`，超出整请求限制返回 413。辅助附件 OCR 未启用。原有广告 OCR、视觉与语义模式仍需显式授权。

截取结果示例

```json
{
  "assessment_version": "1.0",
  "assessment": {
    "outcome": "fact_conflict",
    "claim_count": 1,
    "outcome_counts": {"fact_conflict": 1, "wording_risk": 0, "evidence_insufficient": 0, "no_issue_found": 0}
  },
  "claims": [{
    "id": "C-001",
    "finding_id": "F-001",
    "quote": "CLTC续航650公里",
    "span": {"start": 0, "end": 11},
    "outcome": "fact_conflict",
    "metric": {"kind": "range_km", "value": 650, "unit": "km", "standard": "CLTC"},
    "evidence_relations": [{
      "basis": "fact_comparison",
      "fact_id": "AUTO-FACT-001",
      "source_id": "AUTO-DOC-001",
      "filename": "spec.txt",
      "value": 620,
      "unit": "km",
      "source_location": {"line": 4, "quote": "续航里程：620公里", "span": {"start": 0, "end": 10}},
      "status": "numeric_conflict_pending_human_review"
    }]
  }]
}
```

`span` 为 Python Unicode 字符索引，左闭右开。含 emoji 的 JS 文案可用 `Array.from(text).slice(start, end).join("")` 取原文。PDF/OCR 文本以 `visual_review.regions` 的起止索引定位同行文本。附件 `page`、`line`、`row` 从 1 开始，附件内 `span` 按该行字符定位。JSON 记录的 `row` 对应数组位置；CSV 多行字段使用记录末行号。

## 快照和下载

编辑广告、替换或删除文件、修改人工登记或云端设置时，Work 应立即清除当前结果和所有下载入口，包括两份 HTML。保留现有请求序号检查，丢弃编辑前发出的迟到响应。后端无会话结果缓存，`input_fingerprint` 覆盖主材料内容、名称、附件原始字节、名称、用途和设置。同一输入重复审核可有同一指纹，每次响应都有新报告编号。保存或导出时从同一响应读取 HTML、JSON 和 PNG。HTML 建议按原有 Blob 下载方式交付。
