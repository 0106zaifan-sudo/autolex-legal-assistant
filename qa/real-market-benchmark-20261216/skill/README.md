# Group B evidence

`frozen-skill/` 是基准提交中的 Skill 只读副本。M01、M05、M10 各完成一次独立的 `qwen4-max` 调用；每个目录保留 request、API 原始 JSON、助手正文、规范化输出、changes、校验结果和调用记录。M05 的一次校验失败及一次请求序列化失败保留在 `attempts/`，没有被静默丢弃。
