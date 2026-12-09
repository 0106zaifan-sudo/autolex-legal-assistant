# AutoClaim Review V0.3 · 内部法务工作台

本工具是一个可重复执行的中国大陆汽车销售宣传合规**初筛**工作台，不是广告自动批准系统、法律意见书或事实鉴定。沿用 V0.2 的规则程序与静态法源库，在其基础上增加有限的语义样式初筛、国内 Qwen 接口、产品事实对照和可下载的审查报告。

## 本地 / Codespaces 启动

从仓库根目录进入 Skill：

```bash
cd skills/auto-sales-claim-compliance
python -m pip install -r requirements-workbench.txt
python -m unittest discover -s tests -v
streamlit run workbench.py --server.address 0.0.0.0 --server.port 8502
```

浏览器打开端口 `8502`。GitHub Codespaces 可在此开发分支中通过预配置容器安装环境；GitHub Codespaces 端口必须设置成 **Private**。不代表已部署公网网址。

## 国内 AI（可选）

1. 按阿里云百炼官方说明开通千问模型调用，创建北京地域适用的 API Key。
2. 在 Codespaces **Secrets** 中配置 `DASHSCOPE_API_KEY`，不要把密钥粘贴在前端或提交到 GitHub。Windows/Mac 本地环境用 shell 环境变量设置。`QWEN_MODEL` 默认 `qwen-plus`；如业务空间启用专属域名，设置 `QWEN_API_URL` 为对应的完整 HTTPS `/chat/completions` 地址。
3. 在工作台选择“千问增强”。只有手动点击“执行合规核验”时才发送**当前宣传文案**至百炼；文案不应包含未经授权的商业秘密、身份证号等个人敏感信息。
4. 规则模式无需 API、无外部 AI 请求。没有密钥也能运行并演示。AI 输出仅作为**候选主张**，必须与输入原文逐字匹配；不能由模型认定事实、编造法源或批准发布。

官方 API 文档：https://help.aliyun.com/zh/model-studio/compatibility-of-openai-with-dashscope

## V0.3 输入与输出

工作台可粘贴文案，上传 `txt` / `md` / **文本型 PDF**（最多 15MB、60 页；暂不支持 OCR）。登记车型、审核编号、产品事实 JSON。

`product_facts` 示例：

```json
[
  {"id":"F001", "kind":"range_km", "value":750, "standard":"CLTC", "product_model":"示例电动车 Pro", "source_id":"DOC-01"},
  {"id":"F002", "kind":"price_yuan", "value":199000, "product_model":"示例电动车 Pro", "source_id":"DOC-02"}
]
```

程序对续航、售价可检测**数值冲突线索**和**车型 / 工况口径不一致**，但输入值无论是否标记为 `approved` 都视为用户未独立核验的事实。即使数值一致，也显示 `numeric_match_unverified`；所有结论必须交给法务人工复核。

审核结果包含原文坐标、风险优先级、法规线索、证据状态、待补文件和修订方向，可导出 JSON 和主张—证据矩阵 Markdown。不会存储用户账户、审核材料或 API Key，无持久化数据库。

## 测试与局限

```bash
python -m unittest discover -s tests -v
python scripts/evaluate.py --dataset evals/seed_cases.json --output eval_v02.json
python scripts/evaluate_v03.py --dataset evals/seed_cases.json --output eval_v03.json
```

V0.3 在 42 条**曾参与规则改进的合成种子样例**上实现 42/42 的分类集合回归匹配，不能据此推断真实宣传素材的准确率或泛化效果。需要收集新、脱敏、未参与调试的真实业务材料，由两名法律标注人员独立标注后评价。V0.2 的已知失效项仍保存在 `evals/known_limitations.md`，方便追踪修复历史。

现阶段仍缺少：扫描 PDF OCR、广告画面/字幕整体识别、真实报告真实性验证、法规现行效力自动查询、正式授权审批、基于真实脱敏样本的独立评测。**不允许将本工作台设置为无人审核的对外发布系统。**
