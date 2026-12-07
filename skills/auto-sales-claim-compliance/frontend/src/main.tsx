import { useEffect, useRef, useState, type FormEvent } from 'react';
import { createRoot } from 'react-dom/client';
import { ArrowUpRight, CheckCircle2, ChevronRight, FileText, Image, ScanLine, ShieldCheck, Sparkles, Upload, Download, AlertTriangle, LoaderCircle, X } from 'lucide-react';
import './style.css';

const demoText = '真正的全自动驾驶\nCLTC续航800公里\n限时价低至19.9万元，终身免费升级\n本功能仅为 L2 级\n辅助驾驶，驾驶员须随时接管。';
const demoModel = '示例电动车 Pro';
const demoFacts = [{id:'FACT-01', kind:'range_km', value:750, standard:'CLTC', product_model:demoModel, source_id:'DOC-01'}];
const riskLabels: Record<string, string> = {high:'高优先级', medium:'需核验证据', needs_review:'待复核'};
const factLabels: Record<string, string> = {
  numeric_conflict_pending_human_review:'数值冲突 · 待人工复核',
  numeric_match_unverified:'数值一致 · 证明材料待核验',
  test_standard_mismatch_pending_review:'工况不一致或缺失',
  product_scope_mismatch_pending_review:'车型范围不一致或缺失',
  no_comparable_fact:'缺少可比产品事实',
  human_context_review_required:'请结合证明材料人工复核',
};
const channels = ['海报 / 物料', '官网 / 电商', '销售话术', '短视频 / 社交媒体', '其他'];

type Box = {page: number; rect: number[]; source: string};
type Line = {text: string; rect: number[] | null; source: string};
type Finding = {
  id: string; quote: string; risk: string; source: string;
  span: {start: number; end: number}; reason: string; revision_suggestion: string;
  requested_evidence: string[]; submitted_evidence: {id:string}[];
  fact_check: {status: string; comparisons?: {id:string; status:string; source_id?:string}[]};
  legal_bases: {id:string; title:string; provision:string; url:string}[];
};
type Visual = {
  page_sources: string[]; finding_locations: Record<string, Box[]>; unlocated_findings: string[];
  located_findings: number; regions: (Line & {page: number})[];
  reading_conflicts: {page:number; native:Line; ocr:Line}[];
  visual_relationships?: {page:number; headline:string; disclaimer:string}[];
};
type Result = {
  report: {material_id:string; ai_status:string; findings: Finding[]; warnings: string[]; visual_review?:Visual};
  pages: {page:number; original_png:string; marked_png:string}[];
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
  const [facts, setFacts] = useState('[]');
  const [evidence, setEvidence] = useState('[]');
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
  const [imageSize, setImageSize] = useState({width:0, height:0});
  const [filter, setFilter] = useState('');
  const upload = useRef<HTMLInputElement>(null);
  const resultsHeading = useRef<HTMLHeadingElement>(null);
  const findings = result?.report.findings ?? [];
  const visual = result?.report.visual_review;
  const page = result?.pages[pageIndex];
  const selectedBox = selected && page ? visual?.finding_locations[selected]?.find(b => b.page === page.page) : undefined;
  const showOptions = semantic || (mode === 'visual' && (ocr || fullOcr || vision));

  useEffect(() => {
    fetch('/api/settings').then(r => r.json()).then(s => setCloudAvailable(s.cloud_available)).catch(() => {});
  }, []);
  useEffect(() => {
    if (result) resultsHeading.current?.focus();
  }, [result]);

  function changeMode(next: typeof mode) {
    setMode(next);
    setResult(undefined);
    setFile(undefined);
    setConsent(false);
    setError('');
  }

  async function loadDemo() {
    setResult(undefined);
    setLoading(true);
    setError('');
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
      setFacts(JSON.stringify(demoFacts, null, 2));
      setEvidence(JSON.stringify([{id:'DOC-01', type:'合成续航测试记录', claim_quote:'CLTC续航800公里', product_model:demoModel}], null, 2));
      setSemantic(false); setOcr(false); setFullOcr(false); setVision(false); setConsent(false);
    } catch (e) { setError(e instanceof Error ? e.message : '演示材料加载失败。'); }
    finally { setLoading(false); }
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    setError('');
    setResult(undefined);
    setLoading(true);
    try {
      let productFacts: unknown, evidenceItems: unknown;
      try {
        productFacts = JSON.parse(facts || '[]');
        evidenceItems = JSON.parse(evidence || '[]');
      } catch { throw new Error('产品事实或证明材料的 JSON 格式有误。'); }
      const body = new FormData();
      body.append('settings', JSON.stringify({
        material_id:materialId, product_model:model, channel, product_facts:productFacts,
        evidence:evidenceItems, semantic, ocr:mode === 'visual' && ocr,
        full_ocr:mode === 'visual' && fullOcr, vision:mode === 'visual' && vision, consent,
      }));
      if (file) body.append('material', file);
      else body.append('text', text);
      const response = await fetch('/api/review', {method:'POST', body, headers:{'X-AutoClaim-Review':'1'}});
      if (!response.headers.get('content-type')?.includes('application/json')) throw new Error('审核服务暂时不可用。');
      const data = await response.json();
      if (!response.ok) throw new Error(data.error || '审核失败。');
      setPageIndex(0); setMarked(true); setFilter(''); setSelected(data.report.findings[0]?.id ?? '');
      setResult(data);
    } catch (e) { setError(e instanceof Error ? e.message : '审核失败。'); }
    finally { setLoading(false); }
  }

  const exportName = (result?.report.material_id || 'AutoClaim').replace(/[^\p{L}\p{N}_-]/gu, '_');
  return <>
    <header className="topbar">
      <div className="top-inner">
        <a href="#workspace" className="brand"><span className="logo"><ShieldCheck size={24}/></span>AutoClaim <strong>Review</strong></a>
        <span className="edition">V0.5</span>
      </div>
    </header>
    <main id="workspace">
      <section className="intro">
        <h1>宣传合规核验</h1>
      </section>
      <form onSubmit={submit} onChange={() => setResult(undefined)}>
        <fieldset disabled={loading} className="intake">
          <section className="panel material">
            <div className="panel-head"><div><h2>宣传材料</h2></div>
              <button type="button" className="button subtle" onClick={loadDemo}><Sparkles size={17}/>载入示例</button>
            </div>
            <div className="segments" aria-label="材料类型">
              <button type="button" aria-pressed={mode === 'text'} onClick={() => changeMode('text')}><FileText size={17}/>文字材料</button>
              <button type="button" aria-pressed={mode === 'visual'} onClick={() => changeMode('visual')}><Image size={17}/>图片 / 图文 PDF</button>
            </div>
            {mode === 'text' && <label className="field">宣传文案<textarea rows={7} maxLength={50000} value={text} onChange={e => {setText(e.target.value); setConsent(false);}} placeholder="粘贴宣传文案…" disabled={!!file}/></label>}
            <input type="file" ref={upload} aria-label="上传审核材料" hidden key={mode}
              accept={mode === 'text' ? '.txt,.md' : '.png,.jpg,.jpeg,.webp,.pdf'}
              onChange={e => {setFile(e.target.files?.[0]); setFullOcr(false); setConsent(false); setResult(undefined); e.target.value = '';}}/>
            {file ? <div className="file"><FileText size={20}/><span>{file.name}</span><button type="button" className="icon" aria-label="移除文件" onClick={() => {setFile(undefined); setFullOcr(false); setConsent(false); setResult(undefined);}}><X size={18}/></button></div>
              : <button type="button" className={'upload ' + (mode === 'visual' ? 'large' : '')} onClick={() => upload.current?.click()}>
                <Upload size={mode === 'visual' ? 25 : 17}/><span>选择{mode === 'visual' ? '图片或 PDF' : '文字文件'}</span><small>{mode === 'visual' ? 'PNG / JPG / PDF' : 'TXT / MD'}</small>
              </button>}
          </section>
          <section className="panel settings">
            <h2>审核设置</h2>
            <div className="metadata">
              <label className="field">材料编号<input value={materialId} maxLength={150} onChange={e => setMaterialId(e.target.value)} placeholder="如 AD-001"/></label>
              <label className="field">车型 / 配置<input value={model} maxLength={150} onChange={e => setModel(e.target.value)} placeholder="如 示例车型 Pro"/></label>
              <label className="field">投放渠道<select value={channel} onChange={e => setChannel(e.target.value)}>{channels.map(c => <option key={c}>{c}</option>)}</select></label>
            </div>
            <details className="settings-block">
              <summary>产品事实与证明材料</summary>
              <label className="field">产品事实 JSON<textarea rows={4} value={facts} onChange={e => setFacts(e.target.value)}/></label>
              <label className="field">证明材料 JSON<textarea rows={4} value={evidence} onChange={e => setEvidence(e.target.value)}/></label>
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
        <div className="result-head"><div><h2 id="results-title" tabIndex={-1} ref={resultsHeading}>审核结果</h2><p>{result.report.material_id || '未编号材料'} · 待法务人工复核</p></div>
          <div className="exports">
            <button className="button subtle" onClick={() => download(exportName + '_review.html', new Blob([result.readable_report], {type:'text/html;charset=utf-8'}))}><Download size={16}/>审核报告</button>
            <button className="button subtle" onClick={() => download(exportName + '_review.json', new Blob([JSON.stringify(result.report, null, 2)], {type:'application/json'}))}><Download size={16}/>JSON</button>
          </div>
        </div>
        <div className="metrics">
          <div><span>待核验主张</span><strong>{findings.length}</strong></div>
          <div><span>高优先级</span><strong className="red">{findings.filter(f => f.risk === 'high').length}</strong></div>
          <div><span>{visual ? '可定位主张' : '事实数值冲突'}</span><strong>{visual ? visual.located_findings : findings.filter(f => f.fact_check.status === 'numeric_conflict_pending_human_review').length}</strong></div>
        </div>
        {result.report.warnings.map((warning, i) => <div className="notice warning" key={i}><AlertTriangle size={18}/>{warning}</div>)}
        <div className="notice"><CheckCircle2 size={18}/>{result.report.ai_status === 'candidate_extraction_only' ? '已启用千问主张候选抽取' : '本次审核采用本地规则'} · 法源效力与证据真实性待人工核验</div>
        <div className={'review-grid ' + (page ? 'with-preview' : '')}>
          {page && <section className="panel preview">
            <div className="panel-head"><h3>原图对照</h3><select aria-label="查看页码" value={pageIndex} onChange={e => {setImageSize({width:0,height:0}); setPageIndex(Number(e.target.value));}}>{result.pages.map((p, i) => <option value={i} key={p.page}>第 {p.page} 页</option>)}</select></div>
            <div className="segments"><button aria-pressed={marked} onClick={() => setMarked(true)}>风险标注</button><button aria-pressed={!marked} onClick={() => setMarked(false)}>原图</button></div>
            <div className="image-stage">
              <img alt={`第 ${page.page} 页${marked ? '风险标注' : '原图'}`} src={'data:image/png;base64,' + (marked ? page.marked_png : page.original_png)}
                onLoad={e => setImageSize({width:e.currentTarget.naturalWidth,height:e.currentTarget.naturalHeight})}/>
              {marked && selectedBox && imageSize.width > 0 && imageSize.height > 0 && <span
                className="focus-box" aria-hidden="true"
                style={{left:100*selectedBox.rect[0]/imageSize.width+'%', top:100*selectedBox.rect[1]/imageSize.height+'%',
                        width:100*(selectedBox.rect[2]-selectedBox.rect[0])/imageSize.width+'%',
                        height:100*(selectedBox.rect[3]-selectedBox.rect[1])/imageSize.height+'%'}}/>}
            </div>
            <a className="button subtle" download={exportName + `_p${page.page}.png`} href={'data:image/png;base64,' + page.marked_png}><Download size={16}/>下载本页标注</a>
            {visual && <details className="settings-block"><summary>识别原文与来源</summary>
              <p className="hint">第 {page.page} 页 · {visual.page_sources[pageIndex]}</p>
              <ul className="lines">{visual.regions.filter(r => r.page === page.page).map((r, i) => <li key={i}>{r.text}<small>{r.source}{!r.rect && ' · 未定位'}</small></li>)}</ul>
            </details>}
          </section>}
          <section className="panel findings">
            <div className="panel-head"><h3>逐项复核</h3><select aria-label="风险筛选" value={filter} onChange={e => {setFilter(e.target.value);setSelected('');}}><option value="">全部等级</option>{Object.entries(riskLabels).map(([k,v]) => <option key={k} value={k}>{v}</option>)}</select></div>
            {!findings.some(f => !filter || f.risk === filter) && <p className="hint">当前筛选无主张。完整材料仍需人工复核。</p>}
            {findings.filter(f => !filter || f.risk === filter).map(f => <article className="finding" key={f.id}>
              <button className="finding-toggle" type="button" aria-expanded={selected === f.id} onClick={() => {
                setSelected(selected === f.id ? '' : f.id);
                const box = visual?.finding_locations[f.id]?.[0];
                if (box) {setImageSize({width:0,height:0});setPageIndex(result.pages.findIndex(p => p.page === box.page));}
              }}><div><small>{f.id}</small><strong>{f.quote}</strong></div><span className={'risk ' + f.risk}>{riskLabels[f.risk]}</span><ChevronRight size={17}/></button>
              {selected === f.id && <div className="finding-body">
                <p className="hint">字符 {f.span.start}–{f.span.end} · {f.source === 'qwen_candidate' ? '千问候选' : '本地规则'}{visual && (visual.finding_locations[f.id]?.length ? ' · 第 ' + [...new Set(visual.finding_locations[f.id].map(x => x.page))].join('、') + ' 页' : ' · 未定位')}</p>
                <p>{f.reason}</p>
                <h4>产品事实与证据</h4><p title={f.fact_check.status}>{factLabels[f.fact_check.status] || '需人工核验'}</p>
                {f.fact_check.comparisons?.map(row => <p className="hint" key={row.id}>{row.id}{row.source_id && ' / ' + row.source_id} · {factLabels[row.status] || '需人工核验'}</p>)}
                <p className="hint">登记证据：{f.submitted_evidence.map(e => e.id).join('、') || '暂无匹配'}。<br/>待补材料：{f.requested_evidence.join('、')}。</p>
                <h4>修改方向</h4><p>{f.revision_suggestion}</p>
                <h4>法源线索 · 待核对现行效力</h4><ul className="laws">{f.legal_bases.map(law => <li key={law.id}><a href={law.url} target="_blank" rel="noreferrer">{law.title} · {law.provision} <ArrowUpRight size={14}/></a></li>)}</ul>
              </div>}
            </article>)}
            {!!visual?.reading_conflicts.length && <details className="settings-block"><summary>文字层 / OCR 读数冲突</summary>{visual.reading_conflicts.map((c, i) => <p key={i}>第 {c.page} 页 · 文字层「{c.native.text}」 / OCR「{c.ocr.text}」</p>)}</details>}
            {!!visual?.visual_relationships?.length && <details className="settings-block"><summary>视觉关系待复核</summary>{visual.visual_relationships.map((c, i) => <p key={i}>第 {c.page} 页 · 「{c.headline}」 / 「{c.disclaimer}」</p>)}</details>}
          </section>
        </div>
      </section>}
    </main>
  </>;
}

createRoot(document.getElementById('root')!).render(<App/>);
