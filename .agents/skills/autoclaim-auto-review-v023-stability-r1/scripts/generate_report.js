#!/usr/bin/env node
/**
 * AutoClaim V0.2.3 DOCX report generator.
 *
 * Accepts the tiered V0.2.3 object and retains a compatibility path for the
 * V0.2.2 basicInfo/conclusion/riskLevel/issues object. This renderer is a
 * presentation layer only; it does not merge, delete, or reinterpret risks.
 */
const fs = require("fs");
const path = require("path");
const { execSync } = require("child_process");

try { require.resolve("docx"); } catch {
  try {
    const prefix = execSync("npm config get prefix", { encoding: "utf-8" }).trim();
    module.paths.unshift(path.join(prefix, "lib", "node_modules"));
  } catch (_) { /* report a useful require error below */ }
}

const {
  Document, Packer, Paragraph, TextRun, Table, TableRow, TableCell,
  Header, Footer, AlignmentType, HeadingLevel, BorderStyle, WidthType,
  ShadingType, VerticalAlign, PageNumber,
} = require("docx");

const FONT = "仿宋";
const FONT_EN = "Times New Roman";
const SIZE_TITLE = 36;
const SIZE_H1 = 30;
const SIZE_H2 = 26;
const SIZE_BODY = 24;
const SIZE_SMALL = 20;
const LINE_SPACING = 360;
const BLUE = "1A3C6E";
const GREY = "E8EDF3";
const RED = "CC0000";
const ORANGE = "CC7700";
const GREEN = "337733";
const DEFAULT_DISCLAIMER = "本报告基于所提供材料进行工程化合规分析，不构成正式法律意见；证据待核验项不得视为已证实违法。";
const thin = { style: BorderStyle.SINGLE, size: 1, color: "BBBBBB" };
const borders = { top: thin, bottom: thin, left: thin, right: thin };

function run(text, options = {}) {
  return new TextRun({
    text: String(text ?? ""),
    font: { name: FONT, eastAsia: FONT, ascii: FONT_EN, hAnsi: FONT_EN },
    size: options.size || SIZE_BODY,
    bold: Boolean(options.bold),
    color: options.color || "000000",
    italics: Boolean(options.italics),
  });
}
function para(children, options = {}) {
  return new Paragraph({
    spacing: { line: LINE_SPACING, before: options.before || 0, after: options.after || 0 },
    alignment: options.alignment || AlignmentType.JUSTIFIED,
    indent: options.indent,
    children: Array.isArray(children) ? children : [children],
  });
}
function heading(text, level = HeadingLevel.HEADING_1) {
  return new Paragraph({
    heading: level,
    spacing: { before: 280, after: 160, line: LINE_SPACING },
    children: [run(text, { size: level === HeadingLevel.HEADING_1 ? SIZE_H1 : SIZE_H2, bold: true, color: BLUE })],
  });
}
function riskColor(risk) { return risk === "高" ? RED : risk === "中" ? ORANGE : GREEN; }
function infoTable(info) {
  const rows = Object.entries(info || {}).map(([key, value]) => new TableRow({ children: [
    new TableCell({ borders, width: { size: 2200, type: WidthType.DXA }, shading: { fill: GREY, type: ShadingType.CLEAR }, verticalAlign: VerticalAlign.CENTER, children: [para(run(key, { bold: true }), { alignment: AlignmentType.CENTER })] }),
    new TableCell({ borders, width: { size: 7160, type: WidthType.DXA }, verticalAlign: VerticalAlign.CENTER, children: [para(run(value))] }),
  ]}));
  return new Table({ columnWidths: [2200, 7160], rows });
}
function field(label, value, color = "000000") {
  if (value === undefined || value === null || value === "") return null;
  return para([run(`${label}：`, { bold: true }), run(value, { color })], { indent: { left: 420 }, before: 30 });
}
function riskBlock(item, index, type) {
  const label = type === "verification" ? "证据待核验" : "实质风险";
  const nodes = [new Paragraph({ spacing: { before: 160, after: 60, line: LINE_SPACING }, children: [run(`${index + 1}. ${item.title || "未命名事项"}`, { size: SIZE_H2, bold: true })] })];
  nodes.push(field("结果层级", label));
  nodes.push(field("风险等级", item.severity, riskColor(item.severity)));
  nodes.push(field("分类", item.category));
  nodes.push(field("原文", `“${item.quote || ""}”`));
  nodes.push(field("判断理由", item.reason));
  nodes.push(field("依据", item.basis));
  nodes.push(field("处理建议", item.action));
  if (type === "verification") {
    nodes.push(field("需要核验", item.what_to_verify));
    nodes.push(field("核验原因", item.why_needed));
    nodes.push(field("业务负责人", item.business_owner));
    nodes.push(field("可能影响", item.potential_legal_impact));
  }
  return nodes.filter(Boolean);
}
function compliantBlock(item, index) {
  return [
    new Paragraph({ spacing: { before: 140, after: 50, line: LINE_SPACING }, children: [run(`${index + 1}. ${item.title || "正常表述"}`, { size: SIZE_H2, bold: true })] }),
    field("原文", `“${item.quote || ""}”`),
    field("判断", item.reason),
    field("依据", item.basis),
    field("成立条件", item.conditions),
  ].filter(Boolean);
}
function dimensionTable(items) {
  const header = ["维度", "状态", "复核证据", "关联项"].map(value => new TableCell({ borders, shading: { fill: GREY, type: ShadingType.CLEAR }, children: [para(run(value, { bold: true }), { alignment: AlignmentType.CENTER })] }));
  const rows = [new TableRow({ children: header })];
  for (const item of items || []) {
    rows.push(new TableRow({ children: [
      new TableCell({ borders, children: [para(run(item.dimension))] }),
      new TableCell({ borders, children: [para(run(item.status))] }),
      new TableCell({ borders, children: [para(run(item.evidence))] }),
      new TableCell({ borders, children: [para(run((item.item_ids || []).join(", ")))] }),
    ] }));
  }
  return new Table({ columnWidths: [1900, 1500, 5000, 1000], rows });
}
function baseDocument(children) {
  return new Document({
    styles: {
      default: { document: { run: { font: FONT, size: SIZE_BODY } } },
      paragraphStyles: [
        { id: "Heading1", name: "Heading 1", basedOn: "Normal", next: "Normal", quickFormat: true, run: { size: SIZE_H1, bold: true, color: BLUE, font: FONT }, paragraph: { spacing: { before: 280, after: 160 }, outlineLevel: 0 } },
        { id: "Heading2", name: "Heading 2", basedOn: "Normal", next: "Normal", quickFormat: true, run: { size: SIZE_H2, bold: true, font: FONT }, paragraph: { spacing: { before: 160, after: 60 }, outlineLevel: 1 } },
      ],
    },
    sections: [{
      properties: { page: { margin: { top: 1440, right: 1440, bottom: 1440, left: 1440 } } },
      headers: { default: new Header({ children: [new Paragraph({ alignment: AlignmentType.RIGHT, children: [run("AutoClaim 审核报告", { size: SIZE_SMALL, color: "999999" })] })] }) },
      footers: { default: new Footer({ children: [new Paragraph({ alignment: AlignmentType.CENTER, children: [run("第 ", { size: SIZE_SMALL, color: "999999" }), new TextRun({ children: [PageNumber.CURRENT], font: FONT, size: SIZE_SMALL, color: "999999" }), run(" 页 / 共 ", { size: SIZE_SMALL, color: "999999" }), new TextRun({ children: [PageNumber.TOTAL_PAGES], font: FONT, size: SIZE_SMALL, color: "999999" }), run(" 页", { size: SIZE_SMALL, color: "999999" })] })] }) },
      children,
    }],
  });
}

function v023Children(data) {
  const reportVersion = data.version === "0.2.3-stability-r1" ? "V0.2.3 Stability R1" : "V0.2.3";
  const children = [new Paragraph({ alignment: AlignmentType.CENTER, spacing: { before: 300, after: 220, line: LINE_SPACING }, children: [run(`汽车营销宣传合规审核报告 ${reportVersion}`, { size: SIZE_TITLE, bold: true, color: BLUE })] })];
  const info = { ...(data.basicInfo || {}), "材料完整性状态": data.material_status };
  children.push(heading("一、基本信息"), infoTable(info));
  children.push(heading("二、审核结论"));
  children.push(field("总体结论", data.conclusion, data.conclusion === "需修改" ? ORANGE : GREEN));
  children.push(field("摘要", data.summary));
  children.push(heading("三、覆盖复核"), dimensionTable(data.dimension_review || []));
  children.push(heading("四、实质风险"));
  if (data.substantive_risks && data.substantive_risks.length) data.substantive_risks.forEach((item, index) => children.push(...riskBlock(item, index, "substantive")));
  else children.push(para(run("未列出材料已支持的实质风险。", { color: GREEN })));
  children.push(heading("五、证据待核验"));
  if (data.verification_items && data.verification_items.length) data.verification_items.forEach((item, index) => children.push(...riskBlock(item, index, "verification")));
  else children.push(para(run("未列出额外证据待核验事项。", { color: GREEN })));
  children.push(heading("六、正常表述"));
  if (data.compliant_items && data.compliant_items.length) data.compliant_items.forEach((item, index) => children.push(...compliantBlock(item, index)));
  else children.push(para(run("未单列代表性正常表述。", { color: "666666" })));
  children.push(heading("七、数值一致性辅助核验"));
  if (data.numeric_checks && data.numeric_checks.length) data.numeric_checks.forEach((item, index) => {
    children.push(field(`${index + 1}. ${item.status}`, `${item.expression}；${item.result}；${item.note}`));
  });
  else children.push(para(run("材料未触发可计算的数字关系，或未单列数值核验。", { color: "666666" })));
  children.push(heading("八、免责声明"), para(run(data.disclaimer || DEFAULT_DISCLAIMER, { size: SIZE_SMALL, color: "666666" })));
  return children.filter(Boolean);
}

function legacyChildren(data) {
  const children = [new Paragraph({ alignment: AlignmentType.CENTER, spacing: { before: 300, after: 220, line: LINE_SPACING }, children: [run("广告合规审核报告", { size: SIZE_TITLE, bold: true, color: BLUE })] })];
  children.push(heading("一、基本信息"), infoTable(data.basicInfo || {}), heading("二、审核结论"));
  children.push(field("总体结论", data.conclusion, data.conclusion === "通过" ? GREEN : ORANGE));
  children.push(field("风险等级", data.riskLevel, riskColor(data.riskLevel)));
  children.push(heading("三、问题清单"));
  for (const [index, issue] of (data.issues || []).entries()) children.push(...riskBlock({ ...issue, description: issue.description, action: issue.suggestion, basis: issue.violation }, index, "substantive"));
  if (!(data.issues || []).length) children.push(para(run("未发现合规问题。", { color: GREEN })));
  if (data.suggestions) children.push(heading("四、合规建议"), ...String(data.suggestions).split("\n").filter(Boolean).map(value => para(run(value))));
  children.push(heading("五、免责声明"), para(run(data.disclaimer || DEFAULT_DISCLAIMER, { size: SIZE_SMALL, color: "666666" })));
  return children.filter(Boolean);
}

async function generate(inputPath, outputPath) {
  const data = JSON.parse(fs.readFileSync(inputPath, "utf-8"));
  const children = (data.version === "0.2.3" || data.version === "0.2.3-stability-r1") ? v023Children(data) : legacyChildren(data);
  fs.writeFileSync(outputPath, await Packer.toBuffer(baseDocument(children)));
  console.log(`报告已生成: ${outputPath}`);
}

const args = process.argv.slice(2);
if (!args.length) {
  console.error("用法: node generate_report.js <input.json> [output.docx]");
  process.exit(1);
}
const input = args[0];
const output = args[1] || input.replace(/\.json$/, "") + "_report.docx";
generate(input, output).catch(error => { console.error("生成失败:", error.message); process.exit(1); });
