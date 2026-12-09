# AutoClaim Review · UI 重构与 Skill 来源核查

> 2026-12-08；从 GitHub REST 读取当日仓库星标，**单位是仓库 GitHub Stars，而非该 Skill 独立安装数**。Stars 只用于筛选参考资料，不代表设计质量或对现有项目的适配性。本记录不表示已安装或执行第三方插件/代码；实际做法是阅读官方 SKILL.md 并选择性实施规则。

## 检索的 8 项高关注度 UI/前端资源

| 仓库（对应 Skill/方向） | GitHub Stars | 在本项目中的使用方式 |
| --- | ---: | --- |
| [anthropics/skills](https://github.com/anthropics/skills/tree/main/skills/frontend-design) · frontend-design | 205,772 | 已阅读，提炼明确的视觉主体、去模板化排版和删去无意义标签 |
| [nextlevelbuilder/ui-ux-pro-max-skill](https://github.com/nextlevelbuilder/ui-ux-pro-max-skill) · ui-ux-pro-max | 161,016 | 已阅读，参考 WCAG 对比度、16px 正文字号、44px 触控和渐进展开 |
| [shadcn-ui/ui](https://github.com/shadcn-ui/ui/tree/main/skills/shadcn) · shadcn | 130,234 | 已阅读；现有工作台未采用其组件注册表，**不为重构而换框架/依赖** |
| [leonxlnx/taste-skill](https://github.com/leonxlnx/taste-skill/tree/main/skills/taste-skill) · design-taste-frontend | 127,024 | 已阅读，参考避免模板感和实际浏览器审查；跳过其偏落地页的“一屏一节”等规则 |
| [pbakaus/impeccable](https://github.com/pbakaus/impeccable) · impeccable | 123,911 | 已阅读，按 Operate/Read 模式优先考虑扫描效率、文字层级、法条折叠与编辑/错误状态 |
| [addyosmani/agent-skills](https://github.com/addyosmani/agent-skills/tree/main/skills/frontend-ui-engineering) · frontend-ui-engineering | 123,482 | 已阅读，参考键盘可用、独立组件、键盘菜单、移动端信息结构 |
| [Nutlope/hallmark](https://github.com/Nutlope/hallmark/tree/main/skills/hallmark) · hallmark | 68,508 | 已阅读但不直接调用；其 Skill 明确要求**不要在既有设计上触发，除非用户指名** |
| [vercel-labs/agent-skills](https://github.com/vercel-labs/agent-skills/tree/main/skills/web-design-guidelines) · web-design-guidelines | 35,651 | 已阅读含 `references/command.md`，核验 focus-visible、辅助标签、图片尺寸和 reduced-motion |

## 产品设计选择

**对象**：汽车销售宣传内审工作的法务人员和审核人员。

**目标**：首眼知道哪些表述存在什么待核查线索，并能将事实、证明材料、修改意见与原图对应起来；不需要先阅读实现细节、字符编号或每条法条。

**视觉方向**：云白纸色、墨青、玉青和珊瑚色，而不是红绿满屏的“风险仪表盘”。高风险的红色有明确语义；玻璃层只用于交互面板和少量景深。正文阅读优先。保留已受用户肯定的首页标题和汽车插图。

**新版信息顺序**：

1. 审核结果：**本次优先核查什么**（主张原文 + 核验原因）和 3 个可核实计数；
2. 逐项复核：仅呈现大字的主张、等级，点开后突出**核验重点／修改建议**；
3. 事实与证据：单独显示事实状态、宣传值、登记事实和待补材料；
4. 技术明细与法条：默认折叠，不误删且保持点击可查；人工复核责任必须清楚。
5. 图文模式：原图与选中框保持同页联动；文本模式：紧凑侧栏展示当前关注事项。

**下拉控件**：使用轻量 `SelectMenu.tsx`，支持点击外部关闭、箭头键、Home/End、Enter/Space、Escape、可见焦点；相比浏览器默认 `<select>` 更符合统一视觉。当前仅用于固定短列表（投放渠道、指标、工况、页码、风险等级），不用于搜索或自由输入。

## 验收

- 原有法律审核引擎、证据判定、原图位置、JSON/HTML/PNG 导出与报告快照失效不应改动。
- 现有 Python CI 测试与 React 生产构建通过。
- 新增独立 Chromium 工作流，校验 1440×960 / 390×844 的上传、筛选、键盘下拉框、表单编辑、报告失效、风险高亮和导出。
- 不能接入用户的私有 Codespaces 做真实百炼模型调用；真实 OCR/视觉关系以及独立法务准确性依旧待用户授权场景验收。

**注意**：本轮 Skill 仅作为设计和工程参考资料，不作为被授权下载、复制或安装的外部依赖；不拉取远端字体、不复制第三方作品素材。
