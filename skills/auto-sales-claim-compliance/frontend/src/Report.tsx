import { useState, useRef, useEffect } from "react";
import { ArrowUpRight, Copy, Download, AlertTriangle } from "lucide-react";
import { SelectMenu } from "./SelectMenu";
const riskLabels: Record<string, string> = {
  high: "高优先级",
  medium: "需核验证据",
  needs_review: "待复核",
};
const factLabels: Record<string, string> = {
  numeric_conflict_pending_human_review: "数值冲突 · 待人工复核",
  condition_scope_mismatch_pending_review: "配置或条件不一致",
  numeric_bound_consistent_unverified: "满足数值门槛，来源待核验",
  numeric_match_unverified: "数值一致 · 证明材料待核验",
  test_standard_mismatch_pending_review: "工况不一致或缺失",
  product_scope_mismatch_pending_review: "车型范围不一致或缺失",
  no_comparable_fact: "缺少可比产品事实",
  human_context_review_required: "请结合证明材料人工复核",
};
const sourceLabels: Record<string, string> = {
  pdf_text: "PDF 文字层",
  pdf_native: "PDF 文字层",
  qwen_ocr: "千问 OCR",
  pdf_text_plus_qwen_ocr: "PDF 文字层与千问 OCR",
  unrecognized_image: "未提取文字",
};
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
function businessAction(claim: Finding) {
  return [...new Set(claim.issues.map((issue) => issue.action))].join(" ");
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
  const [filter, setFilter] = useState("");
  const [copied, setCopied] = useState("");
  const resultsHeading = useRef<HTMLHeadingElement>(null);
  const claims = result?.report.claims ?? [];
  const findings = claims.filter(
    (c) => legal || c.outcome !== "no_issue_found",
  );
  const counts = result?.report.assessment.outcome_counts;
  const riskCount =
    (result?.report.assessment.claim_count ?? 0) -
    (counts?.no_issue_found ?? 0);
  const visual = result?.report.visual_review;
  const page = result?.pages[pageIndex];
  const selectedBoxes = page
    ? (visual?.claim_locations[selected]?.filter(
        (box) => box.page === page.page,
      ) ?? [])
    : [];
  const highFindings = findings.filter((f) => f.risk === "high");
  const conflictCount = findings.filter(
    (f) => f.fact_check.status === "numeric_conflict_pending_human_review",
  ).length;

  const materialStem = [...(result?.report.material_id || "")]
    .slice(0, 32)
    .join("")
    .replace(/[^\p{L}\p{N}_-]/gu, "_");
  const exportName = materialStem
    ? materialStem + "_" + result?.report.report_id
    : result?.report.report_id;
  async function copySuggestion(id: string, suggestion: string) {
    try {
      await navigator.clipboard.writeText(suggestion);
      setCopied(id);
    } catch {
      setCopied("copy-error");
    }
  }

  useEffect(() => {
    resultsHeading.current?.focus();
  }, []);
  return (
    <section id="results" aria-labelledby="results-title">
      <div className="result-head clear-result-head">
        <div>
          <span className="result-overline">
            {current ? "当前报告" : "历史结果"}
          </span>
          <h2 id="results-title" tabIndex={-1} ref={resultsHeading}>
            审核结果
          </h2>
          <p>
            {[
              result.report.report_id,
              result.report.material_id,
              result.report.material_filename,
            ]
              .filter(Boolean)
              .join(" / ") || "本次宣传材料"}
          </p>
        </div>
        {current && (
          <div className="exports">
            <button
              className="button subtle"
              onClick={() =>
                download(
                  exportName + (legal ? "_legal.html" : "_business.html"),
                  new Blob(
                    [
                      legal
                        ? result.reports.legal_detailed
                        : result.reports.business_brief,
                    ],
                    { type: "text/html;charset=utf-8" },
                  ),
                )
              }
            >
              <Download size={17} />
              {legal ? "法务 HTML" : "业务 HTML"}
            </button>
            <button
              className="button subtle"
              onClick={() =>
                download(
                  exportName + "_review.json",
                  new Blob([JSON.stringify(result.report, null, 2)], {
                    type: "application/json",
                  }),
                )
              }
            >
              <Download size={17} />
              JSON
            </button>
          </div>
        )}
      </div>
      {result.report.attachments.map((a) => (
        <p key={a.id}>
          {a.filename} · {parseStatus[a.status] || a.status} · 提取{" "}
          {a.extracted_fact_count} 项事实
        </p>
      ))}
      <div className="segments" aria-label="报告视图">
        <button aria-pressed={!legal} onClick={() => setLegal(false)}>
          业务审核意见
        </button>
        <button aria-pressed={legal} onClick={() => setLegal(true)}>
          法务详细报告
        </button>
      </div>
      <div className="clear-result-summary" role="status">
        <div>
          <h3>
            {riskCount
              ? "发现 " + riskCount + " 项待处理风险"
              : "未发现规则覆盖的明显问题"}
          </h3>
          <p>
            {riskCount
              ? "请先处理高优先级问题，再补齐其余主张所需材料。"
              : "可继续核对其他材料或调整审核设置。"}
          </p>
        </div>
        {riskCount > 0 && (
          <div className="clear-result-tags">
            <span>{highFindings.length} 处优先处理</span>
            {conflictCount > 0 && <span>{conflictCount} 处数值不一致</span>}
          </div>
        )}
      </div>
      {!!result.report.warnings.length && (
        <details className="review-warnings">
          <summary>
            <AlertTriangle size={18} /> 查看 {result.report.warnings.length}{" "}
            项识别提示
          </summary>
          <ul>
            {result.report.warnings.map((warning, index) => (
              <li key={index}>{warning}</li>
            ))}
          </ul>
        </details>
      )}
      <div
        className={
          "review-grid clear-review-grid " +
          (page ? "with-preview" : "text-review")
        }
      >
        {page && (
          <section
            className="panel preview"
            id="source-preview"
            aria-label="原图对照"
          >
            <div className="panel-head">
              <h3>原图对照</h3>
              <SelectMenu
                label="查看页码"
                className="compact-select"
                value={String(pageIndex)}
                options={result.pages.map((p, index) => ({
                  value: String(index),
                  label: "第 " + p.page + " 页",
                }))}
                onChange={(value) => setPageIndex(Number(value))}
              />
            </div>
            <div className="segments">
              <button aria-pressed={marked} onClick={() => setMarked(true)}>
                风险标注
              </button>
              <button aria-pressed={!marked} onClick={() => setMarked(false)}>
                原图
              </button>
            </div>
            <div className="image-stage">
              <img
                alt={"第 " + page.page + " 页" + (marked ? "风险标注" : "原图")}
                src={
                  "data:image/png;base64," +
                  (marked ? page.marked_png : page.original_png)
                }
                width={page.width}
                height={page.height}
              />
              {marked && selectedBoxes.length > 0 && (
                <svg
                  className="image-focus"
                  aria-hidden="true"
                  viewBox={"0 0 " + page.width + " " + page.height}
                >
                  {selectedBoxes.map(
                    ({ rect: [left, top, right, bottom] }, index) => (
                      <rect
                        key={index}
                        x={left}
                        y={top}
                        width={right - left}
                        height={bottom - top}
                        rx="3"
                        className="focus-box"
                        vectorEffect="non-scaling-stroke"
                      />
                    ),
                  )}
                </svg>
              )}
            </div>
            {current && (
              <a
                className="button subtle preview-download"
                download={exportName + "_p" + page.page + ".png"}
                href={"data:image/png;base64," + page.marked_png}
              >
                <Download size={17} />
                下载标注图
              </a>
            )}
            {legal && visual && (
              <details className="audit-trace">
                <summary>原文识别记录</summary>
                <p>
                  第 {page.page} 页 ·{" "}
                  {sourceLabels[visual.page_sources[pageIndex]] || "来源待核对"}
                </p>
                <ul className="lines">
                  {visual.regions
                    .filter((r) => r.page === page.page)
                    .map((r, i) => (
                      <li key={i}>
                        {r.text}
                        <small>
                          {sourceLabels[r.source] || "来源待核对"}
                          {!r.rect && " · 未定位"}
                        </small>
                      </li>
                    ))}
                </ul>
              </details>
            )}
          </section>
        )}
        <section className="clear-recommendations" aria-label="修改建议">
          <div className="clear-list-heading">
            <h3>风险与处理意见</h3>
            <SelectMenu
              label="风险筛选"
              className="compact-select"
              value={filter}
              options={[
                { value: "", label: "全部等级" },
                ...Object.entries(riskLabels).map(([value, label]) => ({
                  value,
                  label,
                })),
              ]}
              onChange={(value) => {
                setFilter(value);
                setSelected("");
              }}
            />
          </div>
          {!findings.some((f) => !filter || f.risk === filter) && (
            <p className="empty-findings">当前筛选没有建议</p>
          )}
          <div className="clear-recommendation-list">
            {findings
              .filter((f) => !filter || f.risk === filter)
              .map((f, index) => (
                <article
                  className={
                    "clear-recommendation" +
                    (selected === f.id ? " is-selected" : "")
                  }
                  key={f.id}
                >
                  <div className="clear-source-line">
                    <span className="clear-number">
                      {String(index + 1).padStart(2, "0")}
                    </span>
                    <div>
                      <span className="clear-original-label">
                        原宣传语 · {f.id}
                        {page && f.finding_id && " · 图标 " + f.finding_id}
                      </span>
                      <h4>{f.quote}</h4>
                    </div>
                    <span className={"risk " + f.risk}>
                      {outcomes[f.outcome]}
                    </span>
                  </div>
                  <p className="risk-reason">
                    {f.issues.map((issue) => issue.reason).join(" ") ||
                      f.reason}
                  </p>
                  {f.issues.length > 0 && (
                    <div className="clear-suggestion">
                      <span className="clear-suggestion-label">
                        业务处理意见
                      </span>
                      <p>{businessAction(f)}</p>
                    </div>
                  )}
                  <div className="clear-card-actions">
                    {f.issues.length > 0 && (
                      <button
                        className="clear-action"
                        type="button"
                        aria-label={"复制 " + f.id + " 修改建议"}
                        onClick={() => copySuggestion(f.id, businessAction(f))}
                      >
                        <Copy size={17} />
                        {copied === f.id ? "已复制" : "复制建议"}
                      </button>
                    )}
                    {visual?.claim_locations[f.id]?.length ? (
                      <a
                        className="clear-action"
                        href="#source-preview"
                        onClick={(event) => {
                          event.preventDefault();
                          const box = visual.claim_locations[f.id][0];
                          const index = result.pages.findIndex(
                            (p) => p.page === box.page,
                          );
                          if (index >= 0) setPageIndex(index);
                          setSelected(f.id);
                          setMarked(true);
                          // After React paints the newly selected annotation, scroll to
                          // the REAL measured OCR/PDF rectangle rather than the panel top.
                          window.requestAnimationFrame(() => {
                            const target = document.querySelector(
                              "#source-preview .focus-box",
                            ) as SVGRectElement | null;
                            (
                              target ||
                              document.querySelector("#source-preview")
                            )?.scrollIntoView({
                              behavior: "auto",
                              block: "center",
                              inline: "nearest",
                            });
                          });
                        }}
                      >
                        定位原文
                      </a>
                    ) : sourceText &&
                      Array.from(sourceText)
                        .slice(f.span.start, f.span.end)
                        .join("") === f.quote ? (
                      <details className="text-location">
                        <summary>定位原文</summary>
                        <p>
                          {Array.from(sourceText)
                            .slice(Math.max(0, f.span.start - 48), f.span.start)
                            .join("")}
                          <mark>{f.quote}</mark>
                          {Array.from(sourceText)
                            .slice(f.span.end, f.span.end + 48)
                            .join("")}
                        </p>
                      </details>
                    ) : null}
                    {legal && (
                      <section className="legal-details">
                        <div className="clear-details-content">
                          <div>
                            <strong>原文位置</strong>
                            <p>
                              字符区间 [{f.span.start}, {f.span.end})
                            </p>
                            {visual?.claim_locations[f.id]?.map((box, i) => (
                              <p key={i}>
                                第 {box.page} 页 · 坐标 {box.rect.join("，")}
                              </p>
                            ))}
                            {visual &&
                              !visual.claim_locations[f.id]?.length && (
                                <p>未取得页面坐标</p>
                              )}
                          </div>
                          <div>
                            <strong>事实与证据</strong>
                            {f.evidence_relations.map((r, i) => {
                              const fact = result.report.extracted_facts.find(
                                (item) => item.id === r.fact_id,
                              );
                              const loc = r.source_location;
                              return (
                                <p key={i}>
                                  {r.filename || r.source_id} ·{" "}
                                  {[
                                    fact?.product_model,
                                    fact?.configuration,
                                    fact?.standard,
                                    r.value,
                                    r.unit,
                                  ]
                                    .filter((v) => v !== undefined && v !== "")
                                    .join(" ")}{" "}
                                  · {factLabels[r.status] || r.status}
                                  {loc?.page && " · 第 " + loc.page + " 页"}
                                  {loc?.line && " · 第 " + loc.line + " 行"}
                                  {loc?.row && " · 记录 " + loc.row}
                                </p>
                              );
                            })}
                            {!f.evidence_relations.length && (
                              <p>暂无关联资料</p>
                            )}
                            {f.requested_evidence.length > 0 && (
                              <p>待补材料：{f.requested_evidence.join("、")}</p>
                            )}
                          </div>
                          <div>
                            <strong>法规线索</strong>
                            <ul className="laws">
                              {f.legal_bases.map((law) => (
                                <li key={law.id}>
                                  <a
                                    href={law.url}
                                    target="_blank"
                                    rel="noreferrer"
                                  >
                                    {law.title} · {law.provision}{" "}
                                    <ArrowUpRight size={15} />
                                  </a>
                                </li>
                              ))}
                            </ul>
                          </div>
                          <small>
                            来源：
                            {f.source === "qwen_candidate"
                              ? "千问候选"
                              : "本地规则"}{" "}
                            · 字符 {f.span.start}–{f.span.end}
                          </small>
                        </div>
                      </section>
                    )}
                  </div>
                </article>
              ))}
          </div>
          {copied === "copy-error" && (
            <p className="copy-error" role="alert">
              浏览器无法复制，请检查剪贴板权限。
            </p>
          )}
          {legal &&
          (visual?.reading_conflicts.length ||
            visual?.visual_relationships?.length) ? (
            <details className="clear-extra">
              <summary>文字差异与视觉线索</summary>
              {visual?.reading_conflicts.map((c, i) => (
                <p key={"conflict" + i}>
                  第 {c.page} 页 · 文字层「{c.native.text}」 / OCR「{c.ocr.text}
                  」
                </p>
              ))}
              {visual?.visual_relationships?.map((c, i) => (
                <p key={"visual" + i}>
                  第 {c.page} 页 · 「{c.headline}」 / 「{c.disclaimer}」
                </p>
              ))}
            </details>
          ) : null}
        </section>
      </div>
      <p className="clear-review-note">
        审核建议用于内部修改，具体宣传内容应以经确认的产品事实及有效材料为准。
      </p>
    </section>
  );
}
