import {useState, useRef, useEffect} from "react";
import {Download} from "lucide-react";
type Box = { page: number; rect: number[]; source: string };
type Line = { text: string; rect: number[] | null; source: string };
type Finding = {
  finding_id: string | null;
  outcome: string;
  issues: { type: string; reason: string; action: string }[];
  evidence_relations: {
    source_id: string;
    fact_id?: string;
    filename?: string;
    status: string;
    value?: number;
    unit?: string;
    source_location?: { page?: number; line?: number; row?: number; quote?: string };
    reference_excerpt?: string;
  }[];
  id: string;
  quote: string;
  risk: string;
  source: string;
  layout_context?: { standard: string; caption: string; model_label?: string | null };
  span: { start: number; end: number };
  reason: string;

  requested_evidence: string[];
  submitted_evidence: { id: string }[];
  fact_check: {
    status: string;
    claimed_value?: number;
    unit?: "km" | "CNY";
    comparisons?: {
      id: string;
      status: string;
      value: number;
      source_id?: string;
    }[];
  };
  legal_bases: { id: string; title: string; provision: string; url: string }[];
};
type Visual = {
  page_sources: string[];
  claim_locations: Record<string, Box[]>;
  unlocated_findings: string[];
  located_findings: number;
  regions: (Line & { page: number })[];
  reading_conflicts: { page: number; native: Line; ocr: Line }[];
  source_notes?: { page: number; rect: number[]; text: string; source: string }[];
  visual_relationships?: {
    page: number;
    headline: string;
    disclaimer: string;
  }[];
};
export type Result = {
  report: {
    report_id: string;
    material_id: string;
    material_filename: string | null;
    ai_status: string;
    claims: Finding[];
    assessment: { claim_count: number; outcome_counts: Record<string, number> };
    attachments: Parsed[];
    extracted_facts: Fact[];
    warnings: string[];
    visual_review?: Visual;
  };
  pages: {
    page: number;
    width: number;
    height: number;
    original_png: string;
    marked_png: string;
  }[];
  reports: { legal_detailed: string; business_brief: string };
};

function download(name: string, data: Blob) {
  const url = URL.createObjectURL(data);
  const link = Object.assign(document.createElement("a"), {
    href: url,
    download: name,
  });
  link.click();
  window.setTimeout(() => URL.revokeObjectURL(url), 60000);
}

type Parsed = {
  id: string;
  filename: string;
  role: string;
  status: string;
  extracted_fact_count: number;
};
type Fact = {
  id: string;
  source_id: string;
  kind: string;
  value: number;
  product_model?: string;
  configuration?: string;
  standard?: string;
};

function hasIssue(item: Finding, type: string) {
  return item.issues?.some((issue) => issue.type === type) ?? false;
}
function issueReason(item: Finding) {
  const reasons = item.issues.filter((issue) =>
    issue.type === "wording_risk" || issue.type === "fact_conflict" || issue.type === "reference_discrepancy")
    .map((issue) => issue.reason).filter(Boolean);
  return ([...new Set(reasons)].join(" ") || item.reason || "")
    .replace(/；?不直接作违法认定[。；]?/g, "。")
    .replace(/。。/g, "。");
}
// Safe presentation emphasis: React escapes every text fragment.
const RISK_HIGHLIGHTS = /无需驾驶员接管|驾驶员仍承担动态驾驶任务|持续关注道路|及时接管|指定金融分期方案|特定金融方案|首任非营运车主|起止 SOC 区间|明显误导风险|绝对安全|终身免费|零事故|同一配置|适用范围|适用条件|不可叠加|不得叠加|存在差异|测试工况|待核对|核对|(?<![\w.])\d+(?:[.,]\d+)*(?:\s*(?:公里|万元|分钟|元|年|度|km|%))(?!\w)/gi;
function emphasizeRisk(value: string) {
  const nodes: React.ReactNode[] = [];
  let start = 0;
  const regex = new RegExp(RISK_HIGHLIGHTS.source, RISK_HIGHLIGHTS.flags);
  for (const match of value.matchAll(regex)) {
    const index = match.index ?? 0;
    if (index > start) nodes.push(value.slice(start, index));
    nodes.push(<strong className="risk-keyword" key={index}>{match[0]}</strong>);
    start = index + match[0].length;
  }
  if (start < value.length) nodes.push(value.slice(start));
  return nodes;
}

function priority(item: Finding) {
  if (hasIssue(item, "wording_risk") && item.risk === "high") return 0;
  if (hasIssue(item, "fact_conflict")) return 1;
  if (hasIssue(item, "reference_discrepancy")) return 2;
  return 3;
}

export function Report({
  result, sourceText, current,
}: {
  result: Result;
  sourceText: string;
  current: boolean;
}) {
  const [pageIndex, setPageIndex] = useState(0);
  const [marked, setMarked] = useState(true);
  const [selected, setSelected] = useState("");
  const heading = useRef<HTMLHeadingElement>(null);
  const claims = result.report.claims || [];
  const findings = claims.filter((item) =>
    hasIssue(item, "wording_risk") || hasIssue(item, "fact_conflict") ||
    hasIssue(item, "reference_discrepancy")
  ).sort((a, b) => priority(a) - priority(b)
    || a.span.start - b.span.start);
  // Visually located numeric ad claims can require verification without being
  // legal risks; keep them visible below risk cards, never in the former top banner.
  const spatialParameters = claims.filter((item) =>
    item.source === "spatial_ocr_bounded" &&
    !findings.includes(item) && item.layout_context?.standard);
  const visual = result.report.visual_review;
  const page = result.pages[pageIndex];
  const sourceName = result.report.material_filename || "本次宣传材料";
  const exportName = result.report.report_id;

  useEffect(() => {
    heading.current?.focus();
  }, []);

  function locate(item: Finding) {
    const box = visual?.claim_locations?.[item.id]?.[0];
    if (!box) return;
    const index = result.pages.findIndex((entry) => entry.page === box.page);
    if (index < 0) return;
    setPageIndex(index);
    setMarked(true);
    setSelected(item.id);
    requestAnimationFrame(() =>
      document.getElementById("source-preview")?.scrollIntoView({
        behavior: "smooth", block: "nearest",
      }));
  }
  const selectedBoxes = page
    ? visual?.claim_locations?.[selected]?.filter((box) => box.page === page.page) || []
    : [];

  function originalExcerpt(item: Finding) {
    const chars = Array.from(sourceText);
    const start = item.span?.start ?? -1;
    const end = item.span?.end ?? -1;
    // Preserve exact source offsets. Never reconstruct a quote that cannot
    // be verified against the submitted material.
    if (start < 0 || end < start || chars.slice(start, end).join("") !== item.quote) {
      return <p className="decision-sourcequote"><mark>{item.quote}</mark></p>;
    }
    const from = Math.max(0, start - 42);
    const to = Math.min(chars.length, end + 42);
    return (
      <p className="decision-sourcequote">
        {from > 0 ? "…" : ""}
        {chars.slice(from, start).join("")}
        <mark>{item.quote}</mark>
        {chars.slice(end, to).join("")}
        {to < chars.length ? "…" : ""}
      </p>
    );
  }

  return (
    <section id="results" className="decision-report" aria-labelledby="results-title">
      <header className="decision-header">
        <div>
          <h2 id="results-title" tabIndex={-1} ref={heading}>宣传合规审核报告</h2>
          {(sourceName !== "本次宣传材料" || !current) && (
            <p className="decision-source">
              {sourceName !== "本次宣传材料" ? sourceName : "历史报告"}
              {sourceName !== "本次宣传材料" && !current ? " · 历史报告" : ""}
            </p>
          )}
        </div>
        {current && (
          <div className="decision-exports">
            <button type="button" onClick={() => download(
              exportName + "_review.html",
              new Blob([result.reports.legal_detailed], {type: "text/html;charset=utf-8"}))}>
              <Download size={17}/>导出审核报告
            </button>
            <button type="button" onClick={() => download(
              exportName + "_review.json",
              new Blob([JSON.stringify(result.report, null, 2)], {type: "application/json"}))}>
              <Download size={17}/>原始数据
            </button>
          </div>
        )}
      </header>

      <div className="decision-hero">
        <strong>{findings.length ? findings.length + " 处风险需要审查"
          : spatialParameters.length ? spatialParameters.length + " 项宣传参数待核对"
          : "未识别到明确的表述风险或事实冲突"}</strong>
      </div>

      <div className={"decision-layout " + (page ? "has-preview" : "")}>
        <section className="decision-list" aria-label="逐项审核结果">
          {findings.map((item, index) => {
            const conflicting = hasIssue(item, "fact_conflict") ||
              hasIssue(item, "reference_discrepancy");
            const evidence = item.evidence_relations || [];
            const actions = [...new Set((item.issues || [])
              .filter((issue) => ["wording_risk", "fact_conflict", "reference_discrepancy"].includes(issue.type))
              .map((issue) => issue.action).filter(Boolean))];
            return (
              <article className="decision-item" key={item.id}>
                <div className="decision-item-top">
                  <span className="decision-ordinal">
                    {String(index + 1).padStart(2, "0")}
                  </span>
                  <div className="decision-item-content">
                    <div className="decision-heading">
                      <h3>{item.quote}</h3>
                    </div>
                    <strong className="decision-field">对应原文</strong>
                    {originalExcerpt(item)}
                    <strong className="decision-field">法律风险</strong>
                    <p className="decision-why">{emphasizeRisk(issueReason(item))}</p>
                    {item.legal_bases?.length > 0 && (
                      <div className="decision-law">
                        <strong>相关依据</strong>
                        {item.legal_bases.map((law) => (
                          <a key={law.id} href={law.url}
                            target="_blank" rel="noreferrer">
                            {law.title} · {law.provision}
                          </a>
                        ))}
                      </div>
                    )}
                    {actions.length > 0 && (
                      <details className="decision-evidence decision-action">
                        <summary>建议处理</summary>
                        {actions.map((action, i) => <p key={i}>{action}</p>)}
                      </details>
                    )}
                    {conflicting && evidence.length > 0 && (
                      <details className="decision-evidence">
                        <summary>查看事实对照</summary>
                        {evidence.map((relation, i) => {
                          const fact = result.report.extracted_facts.find(
                            (entry) => entry.id === relation.fact_id);
                          return (
                            <p key={i}>
                              {relation.filename || "关联材料"}
                              {relation.source_location?.page
                                ? " · 第" + relation.source_location.page + "页" : ""}
                              {relation.source_location?.line ? " · 第" + relation.source_location.line + "行" : ""}
                              {relation.reference_excerpt
                                ? " · “" + relation.reference_excerpt + "”" : ""}
                              {fact?.standard ? " · " + fact.standard : ""}
                              {relation.value !== undefined
                                ? " · " + relation.value + " " + (relation.unit || "") : ""}
                            </p>
                          );
                        })}
                      </details>
                    )}
                    {visual?.claim_locations?.[item.id]?.length ? (
                      <div className="decision-actions">
                        <button type="button" onClick={() => locate(item)}>定位原图 <span aria-hidden="true">↗</span></button>
                      </div>
                    ) : null}
                  </div>
                </div>
              </article>
            );
          })}
          {spatialParameters.length > 0 && (
            <section className="decision-parameter-review" aria-label="待核对的宣传参数">
              <h3>需核对的宣传参数</h3>
              <p>以下数值与测试工况来自原图识别，尚未独立核验产品配置和检测报告。</p>
              {spatialParameters.map((item) => {
                const layout = item.layout_context!;
                const sourceLabel = layout.model_label || "对应车型待确认";
                return (
                  <article className="decision-parameter-item" key={item.id}>
                    <div>
                      <strong>{sourceLabel} · {item.quote}</strong>
                      <p>{layout.caption} · 证据待核验</p>
                    </div>
                    {visual?.claim_locations?.[item.id]?.length ? (
                      <button type="button" onClick={() => locate(item)}>定位原图 ↗</button>
                    ) : null}
                  </article>
                );
              })}
            </section>
          )}
          {!!visual?.source_notes?.length && (
            <details className="decision-evidence decision-source-notes">
              <summary>查看原图小字说明 · {visual.source_notes.length} 处</summary>
              <p>以下内容由原图文字识别取得，是否清晰可见、是否充分解释宣传参数，仍需人工核对。</p>
              {visual.source_notes.map((note, i) => (
                <p key={i}>第 {note.page} 页 · {note.text}</p>
              ))}
            </details>
          )}
          {!findings.length && !spatialParameters.length && (
            <p className="decision-empty">
              本次未识别到需要单独列示的表述风险或事实冲突。未命中不代表已确认合规。
            </p>
          )}
        </section>
        {page && (
          <aside className="decision-preview" id="source-preview">
            <div className="decision-preview-bar">
              <h3>原始材料</h3>
              <select
                aria-label="查看页码"
                value={pageIndex}
                onChange={(e) => setPageIndex(Number(e.target.value))}>
                {result.pages.map((entry, index) => (
                  <option key={entry.page} value={index}>第 {entry.page} 页</option>
                ))}
              </select>
              <button type="button" onClick={() => setMarked((old) => !old)}>
                {marked ? "看原图" : "看标注"}
              </button>
            </div>
            <div className="decision-image">
              <img
                alt={"第 " + page.page + " 页"}
                width={page.width}
                height={page.height}
                src={"data:image/png;base64," +
                  (marked ? page.marked_png : page.original_png)}
              />
              {marked && selectedBoxes.length > 0 && (
                <svg className="image-focus" aria-hidden="true"
                  viewBox={"0 0 " + page.width + " " + page.height}>
                  {selectedBoxes.map(({rect: [left, top, right, bottom]}, index) => (
                    <rect key={index} x={left} y={top} width={right - left}
                      height={bottom - top} className="focus-box" rx={3}/>
                  ))}
                </svg>
              )}
            </div>
            {current && (
              <a className="decision-download-image"
                download={exportName + "_p" + page.page + ".png"}
                href={"data:image/png;base64," + page.marked_png}>
                <Download size={16}/>下载标注图
              </a>
            )}
          </aside>
        )}
      </div>
    </section>
  );
}
