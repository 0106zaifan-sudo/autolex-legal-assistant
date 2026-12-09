import {useState, useRef, useEffect} from "react";
import {Copy, Download} from "lucide-react";
type Box = { page: number; rect: number[]; source: string };
type Line = { text: string; rect: number[] | null; source: string };
type Finding = {
  finding_id: string | null;
  outcome: string;
  issues: { reason: string; action: string }[];
  evidence_relations: {
    source_id: string;
    fact_id?: string;
    filename?: string;
    status: string;
    value?: number;
    unit?: string;
    source_location?: { page?: number; line?: number; row?: number };
  }[];
  id: string;
  quote: string;
  risk: string;
  source: string;
  span: { start: number; end: number };
  reason: string;
  revision_suggestion: string;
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

const outcomes: Record<string, string> = {
  fact_conflict: "事实冲突",
  wording_risk: "表述风险",
  evidence_insufficient: "证据不足",
  no_issue_found: "未发现问题",
};
const parseStatus: Record<string, string> = {
  extracted: "已提取",
  partial: "部分提取",
  no_facts_extracted: "未提取到可比事实",
  no_text: "未读到文字",
  unreadable: "解析失败",
};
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
function changeText(item: Finding) {
  const revision = item.revision_suggestion?.trim();
  if (revision) return revision;
  return item.issues.find((issue) => issue.type === "wording_risk")?.action
    || item.issues[0]?.action || "调整宣传表述。";
}
function reasonText(item: Finding) {
  return item.issues.find((issue) => issue.type === "wording_risk")?.reason
    || item.issues.find((issue) => issue.type === "fact_conflict")?.reason
    || item.reason || "";
}
function numberLabel(n: number) {
  return n < 10 ? "0" + n : String(n);
}

export function Report({
  result,
  sourceText,
  current,
}: {
  result: Result;
  sourceText: string;
  current: boolean;
}) {
  const [legal, setLegal] = useState(false);
  const [pageIndex, setPageIndex] = useState(0);
  const [marked, setMarked] = useState(true);
  const [selected, setSelected] = useState("");
  const [copied, setCopied] = useState("");
  const heading = useRef<HTMLHeadingElement>(null);
  const claims = result.report.claims || [];
  const wording = claims.filter((c) => hasIssue(c, "wording_risk"));
  const urgent = wording.filter((c) => c.risk === "high").slice(0, 6);
  const secondary = wording.filter((c) => !urgent.includes(c));
  const legalFindings = claims.filter((c) =>
    hasIssue(c, "wording_risk") || hasIssue(c, "fact_conflict"));
  const factConflicts = legalFindings.filter((c) => hasIssue(c, "fact_conflict"));
  const visual = result.report.visual_review;
  const page = result.pages[pageIndex];
  const sourceName = result.report.material_filename || "本次宣传材料";
  const exportName = result.report.report_id;
  const shown = legal ? legalFindings : urgent;

  useEffect(() => {
    heading.current?.focus();
  }, []);

  async function copySuggestion(item: Finding) {
    try {
      await navigator.clipboard.writeText(changeText(item));
      setCopied(item.id);
    } catch {
      setCopied("error");
    }
  }
  function locate(item: Finding) {
    const box = visual?.claim_locations?.[item.id]?.[0];
    if (!box) return;
    const index = result.pages.findIndex((p) => p.page === box.page);
    if (index >= 0) {
      setPageIndex(index);
      setMarked(true);
      setSelected(item.id);
      requestAnimationFrame(() =>
        document.getElementById("source-preview")?.scrollIntoView({
          behavior: "smooth", block: "nearest",
        }));
    }
  }
  const selectedBoxes = page
    ? visual?.claim_locations?.[selected]?.filter((b) => b.page === page.page) || []
    : [];

  function renderFinding(item: Finding, index: number, detail: boolean) {
    const hasWord = hasIssue(item, "wording_risk");
    const hasConflict = hasIssue(item, "fact_conflict");
    const evidence = item.evidence_relations || [];
    return (
      <article className="decision-item" key={item.id}>
        <div className="decision-item-top">
          <span className="decision-ordinal">{numberLabel(index + 1)}</span>
          <div className="decision-item-content">
            <div className="decision-heading">
              <h3>{item.quote}</h3>
              {detail && (
                <span className="decision-kind">
                  {hasConflict ? "事实冲突" : item.risk === "high" ? "优先修改" : "表述风险"}
                </span>
              )}
            </div>
            {detail && <p className="decision-why">{reasonText(item)}</p>}
            {hasWord && (
              <div className="decision-change">
                <strong>修改建议</strong>
                <p>{changeText(item)}</p>
              </div>
            )}
            {hasConflict && !hasWord && (
              <div className="decision-change">
                <strong>需要核对的差异</strong>
                <p>{reasonText(item)}</p>
              </div>
            )}
            {detail && (
              <>
                {item.legal_bases?.length > 0 && (
                  <div className="decision-law">
                    <strong>相关依据</strong>
                    {item.legal_bases.map((law) => (
                      <a key={law.id} href={law.url} target="_blank" rel="noreferrer">
                        {law.title} · {law.provision}
                      </a>
                    ))}
                  </div>
                )}
                {evidence.length > 0 && (
                  <details className="decision-evidence">
                    <summary>查看事实对照</summary>
                    {evidence.map((relation, i) => {
                      const fact = result.report.extracted_facts.find((f) => f.id === relation.fact_id);
                      return (
                        <p key={i}>
                          {relation.filename || "关联资料"}
                          {fact?.standard ? " · " + fact.standard : ""}
                          {relation.value !== undefined ? " · " + relation.value + " " + (relation.unit || "") : ""}
                        </p>
                      );
                    })}
                  </details>
                )}
              </>
            )}
            <div className="decision-actions">
              {hasWord && (
                <button type="button"
                  aria-label={"复制第 " + (index + 1) + " 条修改建议"}
                  onClick={() => void copySuggestion(item)}>
                  <Copy size={16}/>{copied === item.id ? "已复制" : "复制修改建议"}
                </button>
              )}
              {visual?.claim_locations?.[item.id]?.length ? (
                <button type="button" onClick={() => locate(item)}>定位原文</button>
              ) : sourceText && Array.from(sourceText)
                .slice(item.span.start, item.span.end).join("") === item.quote ? (
                <details className="decision-text-source">
                  <summary>定位原文</summary>
                  <p>{Array.from(sourceText)
                    .slice(Math.max(0, item.span.start - 35), item.span.start).join("")}
                    <mark>{item.quote}</mark>
                    {Array.from(sourceText).slice(item.span.end, item.span.end + 35).join("")}
                  </p>
                </details>
              ) : null}
            </div>
          </div>
        </div>
      </article>
    );
  }

  return (
    <section id="results" className="decision-report" aria-labelledby="results-title">
      <header className="decision-header">
        <div>
          <h2 id="results-title" tabIndex={-1} ref={heading}>
            {legal ? "法务审查" : "修改清单"}
          </h2>
          <p className="decision-source">{sourceName}{!current && " · 历史报告"}</p>
        </div>
        {current && (
          <div className="decision-exports">
            <button type="button" onClick={() => download(
              exportName + (legal ? "_legal.html" : "_business.html"),
              new Blob([legal ? result.reports.legal_detailed : result.reports.business_brief],
                {type: "text/html;charset=utf-8"}))}>
              <Download size={17}/>导出{legal ? "法务报告" : "修改意见"}
            </button>
            <button type="button" onClick={() => download(
              exportName + "_review.json",
              new Blob([JSON.stringify(result.report, null, 2)],
                {type: "application/json"}))}>
              <Download size={17}/>原始数据
            </button>
          </div>
        )}
      </header>
      <div className="decision-tabs" role="tablist" aria-label="报告视图">
        <button type="button" role="tab" aria-selected={!legal} onClick={() => setLegal(false)}>
          业务修改建议
        </button>
        <button type="button" role="tab" aria-selected={legal} onClick={() => setLegal(true)}>
          法务审查依据
        </button>
      </div>
      <div className="decision-hero">
        <strong>{legal
          ? (legalFindings.length ? legalFindings.length + " 处需要法律复核" : "暂无需列出的实质风险")
          : (urgent.length ? urgent.length + " 处优先修改" : "没有识别到高优先级表述风险")}
        </strong>
        {legal && factConflicts.length > 0 && (
          <span>{factConflicts.length} 处事实冲突需要核对</span>
        )}
      </div>
      <div className={"decision-layout " + (page ? "has-preview" : "")}>
        <section className="decision-list" aria-label={legal ? "法务审查依据" : "优先修改建议"}>
          {shown.map((item, index) => renderFinding(item, index, legal))}
          {!legal && secondary.length > 0 && (
            <details className="decision-secondary">
              <summary>其他可优化表述（{secondary.length}）</summary>
              <div className="decision-secondary-items">
                {secondary.map((item, index) =>
                  renderFinding(item, index + urgent.length, false))}
              </div>
            </details>
          )}
          {!shown.length && (!secondary.length || legal) && (
            <p className="decision-empty">
              {legal ? "本次没有识别到需要单独列出的表述风险或事实冲突。"
                : "当前没有必须优先修改的高风险措辞。"}
            </p>
          )}
        </section>
        {page && (
          <aside className="decision-preview" id="source-preview">
            <div className="decision-preview-bar">
              <h3>原文</h3>
              <select
                aria-label="查看页码"
                value={pageIndex}
                onChange={(e) => setPageIndex(Number(e.target.value))}>
                {result.pages.map((p, index) => <option key={p.page} value={index}>
                  第 {p.page} 页
                </option>)}
              </select>
              <button type="button" onClick={() => setMarked((old) => !old)}>
                {marked ? "看原图" : "看标注"}
              </button>
            </div>
            <div className="decision-image">
              <img alt={"第 " + page.page + " 页"} width={page.width} height={page.height}
                src={"data:image/png;base64," + (marked ? page.marked_png : page.original_png)}/>
              {marked && selectedBoxes.length > 0 && (
                <svg className="image-focus" aria-hidden="true"
                  viewBox={"0 0 " + page.width + " " + page.height}>
                  {selectedBoxes.map(({rect:[left,top,right,bottom]}, index) => (
                    <rect key={index} x={left} y={top} width={right-left}
                      height={bottom-top} className="focus-box" rx={3}/>
                  ))}
                </svg>
              )}
            </div>
            {current && <a className="decision-download-image"
              download={exportName + "_p" + page.page + ".png"}
              href={"data:image/png;base64," + page.marked_png}>
              <Download size={16}/>下载标注图
            </a>}
          </aside>
        )}
      </div>
      {copied === "error" && <p role="alert">复制失败，请检查剪贴板权限。</p>}
    </section>
  );
}
