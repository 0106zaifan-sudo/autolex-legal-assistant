import { useEffect, useRef, useState, type FormEvent } from 'react';
import { createRoot } from 'react-dom/client';
import { ArrowUpRight, Copy, FileText, Image, ScanLine, ShieldCheck, Upload, Download, AlertTriangle, LoaderCircle, X } from 'lucide-react';
import { EvidenceEditor, reviewRecords, type FactDraft, type EvidenceDraft } from './evidence';
import { SelectMenu } from './SelectMenu';
import carSketch from './car-sketch.svg';
import './style.css';
import './design-glass.css';
import './design-review.css';
import './design-clarity.css';

const demoText = '真正的全自动驾驶\nCLTC续航800公里\n限时价低至19.9万元，终身免费升级\n本功能仅为 L2 级\n辅助驾驶，驾驶员须随时接管。';
const demoModel = '示例电动车 Pro';
const demoFacts: FactDraft[] = [{key:'demo-fact', id:'FACT-01', kind:'range_km', value:'750', standard:'CLTC', product_model:demoModel, source_id:'DOC-01'}];
const riskLabels: Record<string, string> = {high:'高优先级', medium:'需核验证据', needs_review:'待复核'};
const factLabels: Record<string, string> = {
  numeric_conflict_pending_human_review:'数值冲突 · 待人工复核',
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
  id: string; quote: string; risk: string; source: string;
  span: {start: number; end: number}; reason: string; revision_suggestion: string;
  requested_evidence: string[]; submitted_evidence: {id:string}[];
  fact_check: {status: string; claimed_value?: number; unit?: 'km' | 'CNY'; comparisons?: {id:string; status:string; value:number; source_id?:string}[]};
  legal_bases: {id:string; title:string; provision:string; url:string}[];
};
type Visual = {
  page_sources: string[]; finding_locations: Record<string, Box[]>; unlocated_findings: string[];
  located_findings: number; regions: (Line & {page: number})[];
  reading_conflicts: {page:number; native:Line; ocr:Line}[];
  visual_relationships?: {page:number; headline:string; disclaimer:string}[];
};
type Result = {
  report: {report_id:string; material_id:string; material_filename:string | null; ai_status:string; findings: Finding[]; warnings: string[]; visual_review?:Visual};
  pages: {page:number; width:number; height:number; original_png:string; marked_png:string}[];
  readable_report: string;
};

function download(name: string, data: Blob) {
  const url = URL.createObjectURL(data);
  const link = Object.assign(document.createElement('a'), {href:url, download:name});
  link.click();
  window.setTimeout(() => URL.revokeObjectURL(url), 60000);
}

function App() {
  const [mode, setMode] = useState<'text' | 'visual'>('text');
  const [text, setText] = useState('');
  const [file, setFile] = useState<File>();
  const [materialId, setMaterialId] = useState('');
  const [model, setModel] = useState('');
  const [channel, setChannel] = useState(channels[0]);
  const [facts, setFacts] = useState<FactDraft[]>([]);
  const [evidence, setEvidence] = useState<EvidenceDraft[]>([]);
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
  const recordsPanel = useRef<HTMLDetailsElement>(null);
  const upload = useRef<HTMLInputElement>(null);
  const resultsHeading = useRef<HTMLHeadingElement>(null);
  const findings = result?.report.findings ?? [];
  const visual = result?.report.visual_review;
  const page = result?.pages[pageIndex];
  const selectedBoxes = page ? visual?.finding_locations[selected]?.filter(box => box.page === page.page) ?? [] : [];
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

  function changeMode(next: typeof mode) {
    if (next === mode) return;
    invalidateReview();
    setMode(next);
    setFullOcr(false);
    setFile(undefined);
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
      setModel(demoModel);
      setFacts(demoFacts);
      setEvidence([{key:'demo-evidence', id:'DOC-01', type:'合成续航测试记录', claim_quote:'CLTC续航800公里', product_model:demoModel}]);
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
      let records: ReturnType<typeof reviewRecords>;
      try {
        records = reviewRecords(facts, evidence);
      } catch (e) {
        if (recordsPanel.current) recordsPanel.current.open = true;
        throw e;
      }
      const body = new FormData();
      body.append('settings', JSON.stringify({
        material_id:materialId.trim(), product_model:model.trim(), channel, ...records, semantic, ocr:mode === 'visual' && ocr,
        full_ocr:mode === 'visual' && fullOcr, vision:mode === 'visual' && vision, consent,
      }));
      if (file) body.append('material', file);
      else body.append('text', text);
      const response = await fetch('/api/review', {method:'POST', body, headers:{'X-AutoClaim-Review':'1'}});
      if (!response.headers.get('content-type')?.includes('application/json')) throw new Error('审核服务暂时不可用。');
      const data = await response.json();
      if (!response.ok) throw new Error(data.error || '审核失败。');
      if (submittedRevision !== revision.current) return;
      // Once the review is ready, return visual attention to its findings.
      // The records remain editable and can be reopened at any time.
      if (recordsPanel.current) recordsPanel.current.open = false;
      setPageIndex(0); setMarked(true); setFilter(''); setSelected(data.report.findings[0]?.id ?? '');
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
        <span className="edition">AutoClaim · 明晰版</span>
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
            <div className="segments" aria-label="材料类型">
              <button type="button" aria-pressed={mode === 'text'} onClick={() => changeMode('text')}><FileText size={17}/>文字材料</button>
              <button type="button" aria-pressed={mode === 'visual'} onClick={() => changeMode('visual')}><Image size={17}/>图片 / 图文 PDF</button>
            </div>
            {mode === 'text' && <label className="field">宣传文案<textarea rows={7} maxLength={50000} value={text} onChange={e => {setText(e.target.value); setConsent(false);}} placeholder="粘贴宣传文案…" disabled={!!file}/></label>}
            <input type="file" ref={upload} aria-label="上传审核材料" hidden key={mode}
              accept={mode === 'text' ? '.txt,.md' : '.png,.jpg,.jpeg,.webp,.pdf'}
              onChange={e => {setFile(e.target.files?.[0]); setFullOcr(false); setConsent(false); e.target.value = '';}}/>
            {file ? <div className="file"><FileText size={20}/><span>{file.name}</span><button type="button" className="icon" aria-label="移除文件" onClick={() => {setFile(undefined); setFullOcr(false); setConsent(false); invalidateReview();}}><X size={18}/></button></div>
              : <button type="button" className={'upload ' + (mode === 'visual' ? 'large' : '')} onClick={() => upload.current?.click()}>
                <Upload size={mode === 'visual' ? 25 : 17}/><span>选择{mode === 'visual' ? '图片或 PDF' : '文字文件'}</span><small>{mode === 'visual' ? 'PNG / JPG / WebP / PDF' : 'TXT / MD'}</small>
              </button>}
          </section>
          <section className="panel settings">
            <h2>审核设置</h2>
            <div className="metadata">
              <label className="field">材料编号<input value={materialId} maxLength={150} onChange={e => setMaterialId(e.target.value)} placeholder="如 AD-001"/></label>
              <label className="field">车型 / 配置<input value={model} maxLength={150} onChange={e => setModel(e.target.value)} placeholder="如 示例车型 Pro"/></label>
              <SelectMenu className="channel-menu" label="投放渠道" value={channel}
                options={channels.map(c => ({value:c,label:c}))}
                onChange={value => { setChannel(value); invalidateReview(); }}/>
            </div>
            <details className="settings-block" ref={recordsPanel}>
              <summary>产品事实与证明材料 <span className="connection">{facts.length} 项事实 · {evidence.length} 份材料</span></summary>
              <EvidenceEditor facts={facts} evidence={evidence} model={model.trim()}
                onFacts={rows => {setFacts(rows); invalidateReview();}}
                onEvidence={rows => {setEvidence(rows); invalidateReview();}}/>
            </details>
            <details className="settings-block" open={showOptions || undefined}>
              <summary>百炼模型与授权 <span className="connection">{cloudAvailable ? '密钥已配置' : '本地模式'}</span></summary>
              <div className="checks">
                <label><input type="checkbox" checked={semantic} onChange={e => {setSemantic(e.target.checked); setConsent(false);}}/>千问主张抽取</label>
                {mode === 'visual' && <>
                  <label><input type="checkbox" checked={ocr} onChange={e => {setOcr(e.target.checked); setConsent(false);}}/>图片 / 扫描页 OCR</label>
                  {file?.name.toLowerCase().endsWith('.pdf') && <label><input type="checkbox" checked={fullOcr} onChange={e => {setFullOcr(e.target.checked); setConsent(false);}}/>整份 PDF 补充 OCR（最多 3 页）</label>}
                  <label><input type="checkbox" checked={vision} onChange={e => {setVision(e.target.checked); setConsent(false);}}/>标题与免责声明视觉关系</label>
                </>}
                {!cloudAvailable && <p className="hint">云端模型未连接</p>}
                {showOptions && <label className="consent"><input type="checkbox" checked={consent} onChange={e => setConsent(e.target.checked)}/>我授权将本次相关图片或文字发往阿里云百炼，并了解可能计费。</label>}
              </div>
            </details>
            <button className="button primary" type="submit" disabled={(!file && (mode === 'visual' || !text.trim())) || (showOptions && (!cloudAvailable || !consent))}>
              {loading ? <LoaderCircle size={19} className="spin"/> : <ScanLine size={19}/>}
              {loading ? '正在处理…' : '开始核验'}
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
            <p>{[result.report.material_id, result.report.material_filename].filter(Boolean).join(' / ') || '本次宣传材料'}</p>
          </div>
          <div className="exports">
            <button className="button subtle" onClick={() => download(exportName + '_review.html', new Blob([result.readable_report], {type:'text/html;charset=utf-8'}))}><Download size={17}/>审核报告</button>
            <button className="button subtle" onClick={() => download(exportName + '_review.json', new Blob([JSON.stringify(result.report, null, 2)], {type:'application/json'}))}><Download size={17}/>JSON</button>
          </div>
        </div>
        <div className="clear-result-summary" role="status">
          <div>
            <h3>{findings.length ? '发现 ' + findings.length + ' 处可以优化的表达' : '未发现规则覆盖的明显问题'}</h3>
            <p>{findings.length ? '下方整理了逐条修改建议，可以直接复制或查看依据。' : '可继续核对其他材料或调整审核设置。'}</p>
          </div>
          {findings.length > 0 && <div className="clear-result-tags">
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
            {visual && <details className="audit-trace">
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
              <h3>修改建议</h3>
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
                    <div><span className="clear-original-label">原宣传语</span><h4>{f.quote}</h4></div>
                    <span className={'risk ' + f.risk}>{riskLabels[f.risk]}</span>
                  </div>
                  <div className="clear-suggestion">
                    <span className="clear-suggestion-label">建议这样调整</span>
                    <p>{f.revision_suggestion || '请补充清晰的功能范围、适用条件及对应材料后再确定表述。'}</p>
                  </div>
                  <div className="clear-card-actions">
                    <button className="clear-action" type="button"
                      aria-label={'复制 ' + f.id + ' 修改建议'}
                      onClick={() => copySuggestion(f.id,f.revision_suggestion || '请补充清晰的功能范围、适用条件及对应材料后再确定表述。')}>
                      <Copy size={17}/>{copied === f.id ? '已复制' : '复制建议'}
                    </button>
                    {visual?.finding_locations[f.id]?.length ? <a className="clear-action" href="#source-preview"
                      onClick={event => {
                        event.preventDefault();
                        const box = visual.finding_locations[f.id][0];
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
                      }}>定位原文</a> : null}
                    <details className="clear-evidence-details">
                      <summary>查看依据</summary>
                      <div className="clear-details-content">
                        <div>
                          <strong>问题说明</strong><p>{f.reason}</p>
                        </div>
                        <div>
                          <strong>事实与证据</strong>
                          <p>{factLabels[f.fact_check.status] || '数据待核对'}</p>
                          {f.fact_check.claimed_value !== undefined &&
                            <p>宣传数据：{f.fact_check.claimed_value} {f.fact_check.unit === 'km' ? '公里' : '元'}</p>}
                          {f.fact_check.comparisons?.map(row =>
                            <p key={row.id}>登记数据：{row.value} {f.fact_check.unit === 'km' ? '公里' : '元'} · {factLabels[row.status] || '待核对'}</p>)}
                          <p>待补材料：{f.requested_evidence.length ? f.requested_evidence.join('、') : '无额外材料要求'}</p>
                          <p>已登记：{f.submitted_evidence.length ? f.submitted_evidence.map(e => e.id).join('、') : '暂无匹配'}</p>
                        </div>
                        <div>
                          <strong>法规线索</strong>
                          <ul className="laws">{f.legal_bases.map(law =>
                            <li key={law.id}><a href={law.url} target="_blank" rel="noreferrer">{law.title} · {law.provision} <ArrowUpRight size={15}/></a></li>)}</ul>
                        </div>
                        <small>来源：{f.source === 'qwen_candidate' ? '千问候选' : '本地规则'} · 字符 {f.span.start}–{f.span.end}。最终表述仍需以已核实的产品事实为准。</small>
                      </div>
                    </details>
                  </div>
                </article>)}
            </div>
            {copied === 'copy-error' && <p className="copy-error" role="alert">浏览器无法复制，请检查剪贴板权限。</p>}
            {(visual?.reading_conflicts.length || visual?.visual_relationships?.length) ? <details className="clear-extra">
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
