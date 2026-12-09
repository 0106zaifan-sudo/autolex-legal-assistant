import { useEffect, useRef, useState, type FormEvent } from 'react';
import { createRoot } from 'react-dom/client';
import { ArrowUpRight, Copy, FileText, ScanLine, ShieldCheck, Upload, Download, AlertTriangle, LoaderCircle, X } from 'lucide-react';
import { SelectMenu } from './SelectMenu';
import carSketch from './car-sketch.svg';
import './style.css';
import './design-glass.css';
import './design-review.css';
import './design-clarity.css';
import './workspace.css';

const demoText = '真正的全自动驾驶\nCLTC续航800公里\n限时价低至19.9万元，终身免费升级\n本功能仅为 L2 级\n辅助驾驶，驾驶员须随时接管。';
const demoModel = '示例电动车 Pro';
const riskLabels: Record<string, string> = {high:'高优先级', medium:'需核验证据', needs_review:'待复核'};
const factLabels: Record<string, string> = {
  numeric_conflict_pending_human_review:'数值冲突 · 待人工复核',
  condition_scope_mismatch_pending_review:'配置或条件不一致', numeric_bound_consistent_unverified:'满足数值门槛，来源待核验',
  numeric_match_unverified:'数值一致 · 证明材料待核验',
  test_standard_mismatch_pending_review:'工况不一致或缺失',
  product_scope_mismatch_pending_review:'车型范围不一致或缺失',
  no_comparable_fact:'缺少可比产品事实',
  human_context_review_required:'请结合证明材料人工复核',
};
const sourceLabels: Record<string, string> = {
  pdf_text:'PDF 文字层', pdf_native:'PDF 文字层', qwen_ocr:'千问 OCR',
  pdf_text_plus_qwen_ocr:'PDF 文字层与千问 OCR', unrecognized_image:'未提取文字',
};
const channels = ['海报 / 物料', '官网 / 电商', '销售话术', '短视频 / 社交媒体', '其他'];

type Box = {page: number; rect: number[]; source: string};
type Line = {text: string; rect: number[] | null; source: string};
type Finding = {
  finding_id:string|null; outcome:string; issues:{reason:string; action:string}[];
  evidence_relations:{source_id:string; fact_id?:string; filename?:string; status:string; value?:number; unit?:string; source_location?:{page?:number; line?:number; row?:number}}[];
  id: string; quote: string; risk: string; source: string;
  span: {start: number; end: number}; reason: string; revision_suggestion: string;
  requested_evidence: string[]; submitted_evidence: {id:string}[];
  fact_check: {status: string; claimed_value?: number; unit?: 'km' | 'CNY'; comparisons?: {id:string; status:string; value:number; source_id?:string}[]};
  legal_bases: {id:string; title:string; provision:string; url:string}[];
};
type Visual = {
  page_sources: string[]; claim_locations: Record<string, Box[]>; unlocated_findings: string[];
  located_findings: number; regions: (Line & {page: number})[];
  reading_conflicts: {page:number; native:Line; ocr:Line}[];
  visual_relationships?: {page:number; headline:string; disclaimer:string}[];
};
type Result = {
  report: {report_id:string; material_id:string; material_filename:string | null; ai_status:string; claims: Finding[]; assessment:{claim_count:number; outcome_counts:Record<string,number>}; attachments:Parsed[]; extracted_facts:Fact[]; warnings: string[]; visual_review?:Visual};
  pages: {page:number; width:number; height:number; original_png:string; marked_png:string}[];
  reports:{legal_detailed:string; business_brief:string};
};

function download(name: string, data: Blob) {
  const url = URL.createObjectURL(data);
  const link = Object.assign(document.createElement('a'), {href:url, download:name});
  link.click();
  window.setTimeout(() => URL.revokeObjectURL(url), 60000);
}

const outcomes: Record<string,string> = {fact_conflict:'事实冲突', wording_risk:'表述风险', evidence_insufficient:'证据不足', no_issue_found:'未发现问题'};
const parseStatus: Record<string,string> = {extracted:'已提取', partial:'部分提取', no_facts_extracted:'未提取到可比事实', no_text:'未读到文字', unreadable:'解析失败'};
const roles = {product_fact_files:'产品资料', evidence_files:'证明材料'} as const;
type Role = keyof typeof roles;
type Attachment = {file: File; role: Role};
type Parsed = {id:string; filename:string; role:string; status:string; extracted_fact_count:number};
type Fact = {id:string; source_id:string; kind:string; value:number; product_model?:string; configuration?:string; standard?:string};
function businessAction(claim: Finding) {
  return [...new Set(claim.issues.map(issue => issue.action))].join(' ');
}

function App() {
  const [mode, setMode] = useState<'text' | 'visual'>('text');
  const [text, setText] = useState('');
  const [file, setFile] = useState<File>();
  const [materialId, setMaterialId] = useState('');
  const [model, setModel] = useState('');
  const [channel, setChannel] = useState(channels[0]);
  const [attachments, setAttachments] = useState<Attachment[]>([]);
  const [legal, setLegal] = useState(false);
  const [sourceText, setSourceText] = useState('');
  const [configuration, setConfiguration] = useState('');
  const [cloudAvailable, setCloudAvailable] = useState(false);
  const [semantic, setSemantic] = useState(false);
  const [ocr, setOcr] = useState(false);
  const [fullOcr, setFullOcr] = useState(false);
  const [vision, setVision] = useState(false);
  const [consent, setConsent] = useState(false);
  const [result, setResult] = useState<Result>();
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);
  const [pageIndex, setPageIndex] = useState(0);
  const [marked, setMarked] = useState(true);
  const [selected, setSelected] = useState('');
  const [filter, setFilter] = useState('');
  const [copied, setCopied] = useState('');
  const revision = useRef(0);
  const upload = useRef<HTMLInputElement>(null);
  const resultsHeading = useRef<HTMLHeadingElement>(null);
  const claims = result?.report.claims ?? [];
  const findings = claims.filter(c => legal || c.outcome !== 'no_issue_found');
  const counts = result?.report.assessment.outcome_counts;
  const riskCount = (result?.report.assessment.claim_count ?? 0) - (counts?.no_issue_found ?? 0);
  const visual = result?.report.visual_review;
  const page = result?.pages[pageIndex];
  const selectedBoxes = page ? visual?.claim_locations[selected]?.filter(box => box.page === page.page) ?? [] : [];
  const showOptions = semantic || (mode === 'visual' && (ocr || fullOcr || vision));
  const highFindings = findings.filter(f => f.risk === 'high');
  const conflictCount = findings.filter(f => f.fact_check.status === 'numeric_conflict_pending_human_review').length;

  useEffect(() => {
    fetch('/api/settings').then(r => r.json()).then(s => setCloudAvailable(s.cloud_available)).catch(() => {});
  }, []);
  useEffect(() => {
    if (result) resultsHeading.current?.focus();
  }, [result]);

  function invalidateReview() {
    setCopied('');
    revision.current += 1;
    setResult(undefined);
    setError('');
  }

  function selectMaterial(next?: File) {
    invalidateReview();
    if (!next) return;
    if (!/\.(txt|md|pdf|png|jpe?g|webp)$/i.test(next.name) || next.size > 12 * 1024 ** 2) {
      setError('请选择 12 MB 以内的 TXT、MD、PDF、PNG、JPG 或 WebP 文件。');
      return;
    }
    setMode(/\.(txt|md)$/i.test(next.name) ? 'text' : 'visual');
    setFile(next);
    setFullOcr(false);
    setConsent(false);
  }

  async function loadDemo() {
    invalidateReview();
    setLoading(true);
    try {
      if (mode === 'visual') {
        const response = await fetch('/api/demo.pdf');
        if (!response.ok) throw new Error('演示 PDF 加载失败。');
        setFile(new File([await response.blob()], 'AutoClaim-合成海报.pdf', {type:'application/pdf'}));
      } else {
        setFile(undefined);
        setText(demoText);
      }
      setMaterialId('DEMO-001');
      setModel(demoModel); setConfiguration('');
      setAttachments([]);
      setSemantic(false); setOcr(false); setFullOcr(false); setVision(false); setConsent(false);
    } catch (e) { setError(e instanceof Error ? e.message : '演示材料加载失败。'); }
    finally { setLoading(false); }
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    invalidateReview();
    const submittedRevision = revision.current;
    setLoading(true);
    try {
      const originalText = mode === 'text' ? (file ? await file.text() : text) : '';
      const body = new FormData();
      body.append('settings', JSON.stringify({
        material_id:materialId.trim(), product_model:model.trim(), product_configuration:configuration.trim(), channel, semantic, ocr:mode === 'visual' && ocr,
        full_ocr:mode === 'visual' && fullOcr, vision:mode === 'visual' && vision, consent,
      }));
      attachments.forEach(({role,file}) => body.append(role,file));
      if (file) body.append('material', file);
      else body.append('text', text);
      const response = await fetch('/api/review', {method:'POST', body, headers:{'X-AutoClaim-Review':'1'}});
      if (!response.headers.get('content-type')?.includes('application/json')) throw new Error('审核服务暂时不可用。');
      const data = await response.json();
      if (!response.ok) throw new Error(data.error || '审核失败。');
      if (submittedRevision !== revision.current) return;
      setSourceText(originalText);
      setLegal(false);
      setPageIndex(0); setMarked(true); setFilter(''); setSelected(data.report.claims[0]?.id ?? '');
      setResult(data);
    } catch (e) {
      if (submittedRevision === revision.current) setError(e instanceof Error ? e.message : '审核失败。');
    }
    finally { setLoading(false); }
  }

  const materialStem = [...(result?.report.material_id || '')].slice(0, 32).join('').replace(/[^\p{L}\p{N}_-]/gu, '_');
  const exportName = materialStem ? materialStem + '_' + result?.report.report_id : result?.report.report_id;
  async function copySuggestion(id: string, suggestion: string) {
    try {
      await navigator.clipboard.writeText(suggestion);
      setCopied(id);
    } catch {
      setCopied('copy-error');
    }
  }

  const updatePointerGlow = (event: React.PointerEvent<HTMLElement>) => {
    if (event.pointerType !== 'mouse') return;
    if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) return;
    const element = (event.target as Element).closest('.panel') as HTMLElement | null;
    if (!element) return;
    const bounds = element.getBoundingClientRect();
    element.style.setProperty('--mx', (event.clientX - bounds.left) + 'px');
    element.style.setProperty('--my', (event.clientY - bounds.top) + 'px');
  };
  return <>
    <header className="topbar">
      <div className="top-inner">
        <a href="#workspace" className="brand"><span className="logo"><ShieldCheck size={24}/></span>AutoClaim <strong>Review</strong></a>

      </div>
    </header>
    <main id="workspace" onPointerMove={updatePointerGlow}>
      <section className="intro">
        <h1>宣传合规核验</h1>
        <img className="car-sketch" src={carSketch} alt="" width={420} height={136}/>
      </section>
      <form onSubmit={submit} onChange={invalidateReview}>
        <fieldset disabled={loading} className="intake">
          <section className="panel material">
            <div className="panel-head"><div><h2>宣传材料</h2></div>
              <button type="button" className="button text-action" onClick={loadDemo}>载入示例</button>
            </div>
            {!file && <label className="field">广告文案<textarea rows={5} maxLength={50000} value={text} onChange={e => {setText(e.target.value); setConsent(false);}} placeholder="在此粘贴待审核的广告原文…"/></label>}
            <input type="file" ref={upload} aria-label="上传审核材料" hidden accept=".txt,.md,.png,.jpg,.jpeg,.webp,.pdf"
              onChange={e => {selectMaterial(e.target.files?.[0]); e.target.value = '';}}/>
            {file && <div className="file"><FileText size={20}/><span>{file.name}</span><button type="button" className="icon" aria-label="移除文件" onClick={() => {invalidateReview(); setFile(undefined); setMode('text'); setConsent(false); setFullOcr(false);}}><X size={18}/></button></div>}
            <button type="button" className="upload" onDragOver={e => e.preventDefault()}
              onDrop={e => {e.preventDefault(); if (!loading) selectMaterial(e.dataTransfer.files[0]);}} onClick={() => upload.current?.click()}>
              <Upload size={20}/><span>{file ? '替换文件' : '选择或拖入广告文件'}</span><small>TXT、MD、图片或 PDF · 12 MB 以内</small>
            </button>
          </section>
          <section className="panel settings">
            <div className="panel-head"><h2>产品事实与证明材料</h2><span>选填</span></div>
            <div className="attachment-actions">{(Object.keys(roles) as Role[]).map(role =>
              <label key={role} className="button subtle attachment-picker"><Upload size={17}/>{roles[role]}
                <input type="file" multiple accept=".txt,.md,.csv,.json,.pdf" aria-label={'选择'+roles[role]} onChange={event => {
                  const files = Array.from(event.target.files ?? []);
                  setAttachments(items => [...items,...files.map(file => ({role,file}))]);
                  event.target.value = '';
                }}/>
              </label>)}</div>
            <p className="hint">可添加配置表、测试报告或活动规则。支持文字、CSV、JSON 和文字版 PDF，最多 6 份，每份 4 MiB。</p>
            {attachments.map(({file,role},index) => {
              const group = role === 'product_fact_files' ? 'product_facts' : 'evidence';
              const position = attachments.slice(0,index).filter(item => item.role === role).length;
              const parsed = result?.report.attachments.filter(doc => doc.role === group)[position];
              return <div className="file" key={index}><span>{file.name} · {roles[role]}<br/>
                {parsed ? parseStatus[parsed.status] + ' · ' + parsed.extracted_fact_count + ' 条事实' : loading ? '正在提交与解析' : '待提交'}</span>
                <label className="attachment-picker text-action">替换<input type="file" accept=".txt,.md,.csv,.json,.pdf" aria-label={'替换 '+file.name} onChange={event => {
                  const next = event.target.files?.[0];
                  if (next) setAttachments(rows => rows.map((item,i) => i === index ? {role,file:next} : item));
                  event.target.value = '';
                }}/></label>
                <button className="icon" type="button" aria-label={'删除 ' + file.name} onClick={() => {setAttachments(rows => rows.filter((_,i) => i !== index)); invalidateReview();}}><X size={18}/></button>
              </div>;
            })}
            <details className="settings-block"><summary>审核设置</summary>
            <div className="metadata">
              <label className="field">材料编号<input value={materialId} maxLength={150} onChange={e => setMaterialId(e.target.value)} placeholder="如 AD-001"/></label>
              <label className="field">车型<input value={model} maxLength={150} onChange={e => setModel(e.target.value)} placeholder="如 示例车型 Pro"/></label>
              <label className="field">配置<input value={configuration} maxLength={150} onChange={e => setConfiguration(e.target.value)} placeholder="如 远行版"/></label>
              <SelectMenu className="channel-menu" label="投放渠道" value={channel}
                options={channels.map(c => ({value:c,label:c}))}
                onChange={value => { setChannel(value); invalidateReview(); }}/>
            </div>
              <div className="checks">
                <label><input type="checkbox" disabled={!cloudAvailable} checked={semantic} onChange={e => {setSemantic(e.target.checked); setConsent(false);}}/>千问主张抽取</label>
                {mode === 'visual' && <>
                  <label><input type="checkbox" disabled={!cloudAvailable} checked={ocr} onChange={e => {setOcr(e.target.checked); setConsent(false);}}/>图片 / 扫描页 OCR</label>
                  {file?.name.toLowerCase().endsWith('.pdf') && <label><input type="checkbox" disabled={!cloudAvailable} checked={fullOcr} onChange={e => {setFullOcr(e.target.checked); setConsent(false);}}/>整份 PDF 补充 OCR（最多 3 页）</label>}
                  <label><input type="checkbox" disabled={!cloudAvailable} checked={vision} onChange={e => {setVision(e.target.checked); setConsent(false);}}/>标题与免责声明视觉关系</label>
                </>}
                {!cloudAvailable && <p className="hint">云端模型未连接</p>}
                {showOptions && <label className="consent"><input type="checkbox" checked={consent} onChange={e => setConsent(e.target.checked)}/>我授权将本次相关图片或文字发往阿里云百炼，并了解可能计费。</label>}
              </div>
            </details>
            <button className="button primary" type="submit" disabled={(!file && (mode === 'visual' || !text.trim())) || (showOptions && (!cloudAvailable || !consent))}>
              {loading ? <LoaderCircle size={19} className="spin"/> : <ScanLine size={19}/>}
              {loading ? '正在处理…' : '开始审核'}
            </button>
          </section>
        </fieldset>
      </form>
      {error && <div className="notice warning" role="alert"><AlertTriangle size={20}/>{error}</div>}


      {result && <section id="results" aria-labelledby="results-title">
        <div className="result-head clear-result-head">
          <div>
            <span className="result-overline">审核完成</span>
            <h2 id="results-title" tabIndex={-1} ref={resultsHeading}>审核结果</h2>
            <p>{[result.report.report_id, result.report.material_id, result.report.material_filename].filter(Boolean).join(' / ') || '本次宣传材料'}</p>
          </div>
          <div className="exports">
            <button className="button subtle" onClick={() => download(exportName + (legal ? '_legal.html' : '_business.html'), new Blob([legal ? result.reports.legal_detailed : result.reports.business_brief], {type:'text/html;charset=utf-8'}))}><Download size={17}/>{legal ? '法务 HTML' : '业务 HTML'}</button>
            <button className="button subtle" onClick={() => download(exportName + '_review.json', new Blob([JSON.stringify(result.report, null, 2)], {type:'application/json'}))}><Download size={17}/>JSON</button>
          </div>
        </div>
        <div className="segments" aria-label="报告视图">
          <button aria-pressed={!legal} onClick={() => setLegal(false)}>业务审核意见</button>
          <button aria-pressed={legal} onClick={() => setLegal(true)}>法务详细报告</button>
        </div>
        <div className="clear-result-summary" role="status">
          <div>
            <h3>{riskCount ? '发现 ' + riskCount + ' 项待处理风险' : '未发现规则覆盖的明显问题'}</h3>
            <p>{riskCount ? '请先处理高优先级问题，再补齐其余主张所需材料。' : '可继续核对其他材料或调整审核设置。'}</p>
          </div>
          {riskCount > 0 && <div className="clear-result-tags">
            <span>{highFindings.length} 处优先处理</span>
            {conflictCount > 0 && <span>{conflictCount} 处数值不一致</span>}
          </div>}
        </div>
        {!!result.report.warnings.length && <details className="review-warnings">
          <summary><AlertTriangle size={18}/> 查看 {result.report.warnings.length} 项识别提示</summary>
          <ul>{result.report.warnings.map((warning, index) => <li key={index}>{warning}</li>)}</ul>
        </details>}
        <div className={'review-grid clear-review-grid ' + (page ? 'with-preview' : 'text-review')}>
          {page && <section className="panel preview" id="source-preview" aria-label="原图对照">
            <div className="panel-head">
              <h3>原图对照</h3>
              <SelectMenu label="查看页码" className="compact-select" value={String(pageIndex)}
                options={result.pages.map((p,index) => ({value:String(index),label:'第 ' + p.page + ' 页'}))}
                onChange={value => setPageIndex(Number(value))}/>
            </div>
            <div className="segments">
              <button aria-pressed={marked} onClick={() => setMarked(true)}>风险标注</button>
              <button aria-pressed={!marked} onClick={() => setMarked(false)}>原图</button>
            </div>
            <div className="image-stage">
              <img alt={'第 ' + page.page + ' 页' + (marked ? '风险标注' : '原图')}
                src={'data:image/png;base64,' + (marked ? page.marked_png : page.original_png)}
                width={page.width} height={page.height}/>
              {marked && selectedBoxes.length > 0 && <svg className="image-focus" aria-hidden="true"
                viewBox={'0 0 ' + page.width + ' ' + page.height}>
                {selectedBoxes.map(({rect:[left, top, right, bottom]}, index) =>
                  <rect key={index} x={left} y={top} width={right-left} height={bottom-top}
                    rx="3" className="focus-box" vectorEffect="non-scaling-stroke"/>)}
              </svg>}
            </div>
            <a className="button subtle preview-download"
              download={exportName + '_p' + page.page + '.png'}
              href={'data:image/png;base64,' + page.marked_png}><Download size={17}/>下载标注图</a>
            {legal && visual && <details className="audit-trace">
              <summary>原文识别记录</summary>
              <p>第 {page.page} 页 · {sourceLabels[visual.page_sources[pageIndex]] || '来源待核对'}</p>
              <ul className="lines">
                {visual.regions.filter(r => r.page === page.page).map((r,i) =>
                  <li key={i}>{r.text}<small>{sourceLabels[r.source] || '来源待核对'}{!r.rect && ' · 未定位'}</small></li>)}
              </ul>
            </details>}
          </section>}
          <section className="clear-recommendations" aria-label="修改建议">
            <div className="clear-list-heading">
              <h3>风险与处理意见</h3>
              <SelectMenu label="风险筛选" className="compact-select" value={filter}
                options={[{value:'',label:'全部等级'},...Object.entries(riskLabels).map(([value,label]) => ({value,label}))]}
                onChange={value => {setFilter(value);setSelected('');}}/>
            </div>
            {!findings.some(f => !filter || f.risk === filter) && <p className="empty-findings">当前筛选没有建议</p>}
            <div className="clear-recommendation-list">
              {findings.filter(f => !filter || f.risk === filter).map((f,index) =>
                <article className={'clear-recommendation' + (selected === f.id ? ' is-selected' : '')} key={f.id}>
                  <div className="clear-source-line">
                    <span className="clear-number">{String(index + 1).padStart(2,'0')}</span>
                    <div><span className="clear-original-label">原宣传语 · {f.id}{page && f.finding_id && ' · 图标 '+f.finding_id}</span><h4>{f.quote}</h4></div>
                    <span className={'risk ' + f.risk}>{outcomes[f.outcome]}</span>
                  </div>
                  <p className="risk-reason">{f.issues.map(issue => issue.reason).join(" ") || f.reason}</p>
                  {f.issues.length > 0 && <div className="clear-suggestion">
                    <span className="clear-suggestion-label">业务处理意见</span>
                    <p>{businessAction(f)}</p>
                  </div>}
                  <div className="clear-card-actions">
                    {f.issues.length > 0 && <button className="clear-action" type="button"
                      aria-label={'复制 ' + f.id + ' 修改建议'}
                      onClick={() => copySuggestion(f.id,businessAction(f))}>
                      <Copy size={17}/>{copied === f.id ? '已复制' : '复制建议'}
                    </button>}
                    {visual?.claim_locations[f.id]?.length ? <a className="clear-action" href="#source-preview"
                      onClick={event => {
                        event.preventDefault();
                        const box = visual.claim_locations[f.id][0];
                        const index = result.pages.findIndex(p => p.page === box.page);
                        if (index >= 0) setPageIndex(index);
                        setSelected(f.id);
                        setMarked(true);
                        // After React paints the newly selected annotation, scroll to
                        // the REAL measured OCR/PDF rectangle rather than the panel top.
                        window.requestAnimationFrame(() => {
                          const target = document.querySelector('#source-preview .focus-box') as SVGRectElement | null;
                          (target || document.querySelector('#source-preview'))?.scrollIntoView({
                            behavior: 'auto', block: 'center', inline: 'nearest'
                          });
                        });
                      }}>定位原文</a> : sourceText && Array.from(sourceText).slice(f.span.start,f.span.end).join('') === f.quote ? <details className="text-location"><summary>定位原文</summary><p>{Array.from(sourceText).slice(Math.max(0,f.span.start-48),f.span.start).join('')}<mark>{f.quote}</mark>{Array.from(sourceText).slice(f.span.end,f.span.end+48).join('')}</p></details> : null}
                    {legal && <section className="legal-details">
                      <div className="clear-details-content">
                        <div>
                          <strong>原文位置</strong><p>字符区间 [{f.span.start}, {f.span.end})</p>
                          {visual?.claim_locations[f.id]?.map((box,i) => <p key={i}>第 {box.page} 页 · 坐标 {box.rect.join('，')}</p>)}
                          {visual && !visual.claim_locations[f.id]?.length && <p>未取得页面坐标</p>}
                        </div>
                        <div>
                          <strong>事实与证据</strong>
                          {f.evidence_relations.map((r,i) => {
                            const fact = result.report.extracted_facts.find(item => item.id === r.fact_id);
                            const loc = r.source_location;
                            return <p key={i}>{r.filename || r.source_id} · {[fact?.product_model,fact?.configuration,fact?.standard,r.value,r.unit].filter(v => v !== undefined && v !== '').join(' ')} · {factLabels[r.status] || r.status}
                              {loc?.page && ' · 第 '+loc.page+' 页'}{loc?.line && ' · 第 '+loc.line+' 行'}{loc?.row && ' · 记录 '+loc.row}</p>;
                          })}
                          {!f.evidence_relations.length && <p>暂无关联资料</p>}
                          {f.requested_evidence.length > 0 && <p>待补材料：{f.requested_evidence.join('、')}</p>}
                        </div>
                        <div>
                          <strong>法规线索</strong>
                          <ul className="laws">{f.legal_bases.map(law =>
                            <li key={law.id}><a href={law.url} target="_blank" rel="noreferrer">{law.title} · {law.provision} <ArrowUpRight size={15}/></a></li>)}</ul>
                        </div>
                        <small>来源：{f.source === 'qwen_candidate' ? '千问候选' : '本地规则'} · 字符 {f.span.start}–{f.span.end}</small>
                      </div>
                    </section>}
                  </div>
                </article>)}
            </div>
            {copied === 'copy-error' && <p className="copy-error" role="alert">浏览器无法复制，请检查剪贴板权限。</p>}
            {legal && (visual?.reading_conflicts.length || visual?.visual_relationships?.length) ? <details className="clear-extra">
              <summary>文字差异与视觉线索</summary>
              {visual?.reading_conflicts.map((c,i) =>
                <p key={'conflict'+i}>第 {c.page} 页 · 文字层「{c.native.text}」 / OCR「{c.ocr.text}」</p>)}
              {visual?.visual_relationships?.map((c,i) =>
                <p key={'visual'+i}>第 {c.page} 页 · 「{c.headline}」 / 「{c.disclaimer}」</p>)}
            </details> : null}
          </section>
        </div>
        <p className="clear-review-note">审核建议用于内部修改，具体宣传内容应以经确认的产品事实及有效材料为准。</p>
      </section>}

    </main>
  </>;
}

createRoot(document.getElementById('root')!).render(<App/>);
