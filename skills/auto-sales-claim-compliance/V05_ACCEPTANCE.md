# AutoClaim Review V0.5 验收

## Codespaces 快速启动

在 PR #1 的开发分支打开 Codespaces，使用 Python 3.11+、Node.js 22.12+。保持 8502 端口为 **Private**。

```bash
git pull --ff-only
cd skills/auto-sales-claim-compliance
python -m pip install -r requirements-workbench.txt
npm --prefix frontend ci
npm --prefix frontend run build
python -m waitress --listen=0.0.0.0:8502 service:app
```

从 Codespaces 的 **Ports** 面板打开 8502。本机运行时可将监听地址改为 `127.0.0.1:8502`。旧 Streamlit 入口仍可使用，运行 `python -m streamlit run workbench.py --server.port 8502` 前先退出占用该端口的工作台。

## 三分钟离线验收

1. **文字材料 → 载入演示 → 开始核验**。确认有 4 个主张，自动驾驶项为高优先级，续航项显示 800 公里与登记的 750 公里存在冲突。
2. **图片 / 图文 PDF → 载入演示 → 开始核验**。确认有 4 个可定位主张，切换「原图 / 风险标注」，选择「高优先级」筛选。合成 PDF 使用原生文字层坐标。
3. 下载 JSON、HTML 审核报告与 PNG。HTML 可离线打开、通过浏览器打印。JSON 包含实际文字行、坐标及来源、风险主张、证据对照及页面覆盖情况。
4. 在手机宽度下重复第 2 步。查看设置、原图和逐项复核是否能顺序阅读。

## 百炼实测

通过 Codespaces Secrets 配置 `DASHSCOPE_API_KEY`，重启工作台。默认使用国内百炼，语义模型默认 `qwen-plus`，OCR 默认 `qwen3.5-ocr`。可按已有权限配置 `QWEN_MODEL`、`QWEN_OCR_MODEL`、`QWEN_VISUAL_MODEL`，或使用获准的官方百炼地址 `QWEN_API_URL`、`QWEN_OCR_URL`。密钥只从服务端环境读取。

1. 上传获授权的合成海报 PNG。启用 OCR 并勾选本次授权，检查识别原文、框线和 JSON 中的 `qwen_ocr` 来源。
2. 对含图片的短 PDF 勾选整份 PDF 补充 OCR。检查双来源重复行去重、冲突读数保留及部分页面失败提示。
3. 开启千问主张抽取。服务端返回 403 时，应保留已有结果，并显示降级及错误码。单独开启视觉关系检查时，确认观察线索的两段引文均来自实测文字行。
4. 当前开发环境无真实密钥。上述云端步骤仍待实测，自动化用例中的模型返回均为模拟。

事实比对范围为登记的续航和价格。其他主张、证据真伪、法规时效、活动条件以及复杂视觉暗示仍需人工核对。图文识别受 PDF 6 页、OCR 3 页和文件 12 MB 限制。标注采用文字行框。当前工作台在请求内处理材料，下载是保留结果的方式。

## 自动化回归

在 Skill 目录执行以下命令。种子案例统计用于跟踪规则漏报和误报，不作为真实法律准确率。

```bash
python -m unittest discover -s tests -v
python scripts/evaluate.py --dataset evals/seed_cases.json --output /tmp/autoclaim-v02.json
python scripts/evaluate_v03.py --dataset evals/seed_cases.json --output /tmp/autoclaim-v03.json
npm --prefix frontend ci
npm --prefix frontend run build
```
