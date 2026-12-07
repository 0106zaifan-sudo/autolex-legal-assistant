# AutoClaim Review V0.6 候选验收版

## Codespaces 启动

在草稿 PR #1 的开发分支打开 Codespaces。使用 Python 3.11+ 和 Node.js 22.12+，8502 端口保持 **Private**。

```bash
git pull --ff-only
cd skills/auto-sales-claim-compliance
python -m pip install -r requirements-workbench.txt
npm --prefix frontend ci
npm --prefix frontend run build
python -m waitress --listen=0.0.0.0:8502 service:app
```

通过 Codespaces **Ports** 面板打开 8502。本机启动可将监听地址替换为 `127.0.0.1:8502`。如需使用原有 Streamlit 入口，请在同一目录运行 `python -m streamlit run workbench.py --server.port 8502` 并确保端口空闲。

## 离线验收

1. **图片 / 图文 PDF → 载入示例 → 开始核验**。预期有 4 项可定位主张，自动驾驶项为高优先级。
2. 点击续航主张。确认原图高亮切换到该文字行，逐项复核显示宣传值 800 公里与登记值 750 公里的冲突。手机可点击「查看原图定位」。切换「原图」可以查看无标注页面。
3. 展开「产品事实与证明材料」，把 750 改为 800。确认旧结果和下载入口立即消失。重新核验后，应显示数值一致、证明材料待核验。添加及删除一条证明材料，确认每次变动都会清除上一份结果。
4. 下载 JSON、HTML 和标注 PNG。核对三份文件名含同一报告编号，JSON 与 HTML 的材料编号和来源文件一致。HTML 分列风险提示、证据状态与待补材料，以及由法务人员填写的核验结论。
5. 在手机宽度下确认表单与审核结果均可阅读。更换 PDF 或文字文件后再次核验，确认显示与导出的材料来源均已更新。

## 自动化回归

在 Skill 目录运行 Python 测试、两套合成种子案例以及前端构建。种子案例用于追踪规则分类变化。

```bash
python -m unittest discover -s tests -v
python scripts/evaluate.py --dataset evals/seed_cases.json --output /tmp/autoclaim-v02.json
python scripts/evaluate_v03.py --dataset evals/seed_cases.json --output /tmp/autoclaim-v03.json
npm --prefix frontend ci
npm --prefix frontend run build
```

启动工作台后，可在另一个终端运行桌面与手机浏览器回归。安装了系统 Chromium 时，可加上 `--chromium /path/to/chromium` 并跳过浏览器下载。

```bash
python -m pip install playwright
python -m playwright install chromium
python tests/browser_acceptance.py --url http://127.0.0.1:8502 --output /tmp/autoclaim-v06
```

## 百炼实测

已通过模拟响应验证 OCR 坐标、文字层合并及 403 降级。真实 OCR、千问主张抽取和视觉关系分析仍待通过有权限的百炼密钥验证。通过 Codespaces Secrets 设置 `DASHSCOPE_API_KEY` 后重启，在工作台授权使用获准的合成材料。详细步骤见 [V0.5 百炼实测](V05_ACCEPTANCE.md#百炼实测)。
