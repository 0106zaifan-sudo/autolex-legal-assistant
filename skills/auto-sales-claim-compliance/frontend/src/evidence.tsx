import { Plus, Trash2 } from 'lucide-react';
import { SelectMenu } from './SelectMenu';

export type FactDraft = {
  key: string;
  id: string;
  kind: 'range_km' | 'price_yuan';
  value: string;
  standard: string;
  product_model: string;
  source_id: string;
};

export type EvidenceDraft = {
  key: string;
  id: string;
  type: string;
  claim_quote: string;
  product_model: string;
};

const MAX_ROWS = 100;
const MAX_VALUE = 10 ** 12;

function nextId(prefix: string, rows: {id:string}[]) {
  const taken = new Set(rows.map(row => row.id.trim()));
  let index = 1;
  while (taken.has(prefix + '-' + String(index).padStart(2, '0'))) index += 1;
  return prefix + '-' + String(index).padStart(2, '0');
}

export function reviewRecords(facts: FactDraft[], evidence: EvidenceDraft[]) {
  for (const [label, rows] of [['产品事实', facts], ['证明材料', evidence]] as const) {
    const ids = rows.map(row => row.id.trim());
    if (ids.some(id => !id)) throw new Error(`${label}编号不能为空。`);
    if (new Set(ids).size !== ids.length) throw new Error(`${label}编号不能重复。`);
  }
  return {
    product_facts: facts.map(fact => {
      const value = Number(fact.value);
      if (!Number.isFinite(value) || value <= 0 || value > MAX_VALUE) {
        throw new Error(`产品事实 ${fact.id} 的数值须大于 0，且不超过 1 万亿。`);
      }
      return {
        id: fact.id.trim(), kind: fact.kind, value,
        standard: fact.kind === 'range_km' ? fact.standard : '',
        product_model: fact.product_model.trim(), source_id: fact.source_id.trim(),
      };
    }),
    evidence: evidence.map(item => {
      if (!item.claim_quote.trim()) throw new Error(`请填写证明材料 ${item.id} 对应的完整主张引文。`);
      return {id: item.id.trim(), type: item.type.trim(), claim_quote: item.claim_quote.trim(),
              product_model: item.product_model.trim()};
    }),
  };
}

type Props = {
  facts: FactDraft[];
  evidence: EvidenceDraft[];
  model: string;
  onFacts: (facts: FactDraft[]) => void;
  onEvidence: (evidence: EvidenceDraft[]) => void;
};

export function EvidenceEditor({facts, evidence, model, onFacts, onEvidence}: Props) {
  function editFact(key: string, change: Partial<FactDraft>) {
    onFacts(facts.map(row => row.key === key ? {...row, ...change} : row));
  }

  function editEvidence(key: string, change: Partial<EvidenceDraft>) {
    onEvidence(evidence.map(row => row.key === key ? {...row, ...change} : row));
  }

  return <div className="record-editor">
    <section aria-label="产品事实">
      <div className="record-heading">
        <h4>产品事实</h4>
        <button type="button" className="button text-action" disabled={facts.length >= MAX_ROWS} onClick={() =>
          onFacts([...facts, {key: crypto.randomUUID(), id: nextId('FACT', facts), kind: 'range_km',
            value: '', standard: '', product_model: model, source_id: ''}])
        }><Plus size={16}/>添加事实</button>
      </div>
      {facts.map((row, index) => <fieldset className="record" key={row.key}>
        <legend>事实 {index + 1}</legend>
        <button type="button" className="icon remove" aria-label={`删除事实 ${index + 1}`} onClick={() =>
          onFacts(facts.filter(item => item.key !== row.key))
        }><Trash2 size={16}/></button>
        <div className="record-fields">
          <label className="field">事实编号<input value={row.id} maxLength={150} onChange={e => editFact(row.key, {id:e.target.value})}/></label>
          <SelectMenu label="指标" value={row.kind}
          options={[{value:'range_km',label:'续航'},{value:'price_yuan',label:'价格'}]}
          onChange={value => editFact(row.key,{kind:value as FactDraft['kind']})}/>
          <label className="field">数值（{row.kind === 'range_km' ? '公里' : '元'}）<input type="number" step="any" value={row.value} onChange={e => editFact(row.key, {value:e.target.value})}/></label>
          {row.kind === 'range_km' && <SelectMenu label="测试工况" value={row.standard}
          options={[{value:'',label:'未登记'}, ...['CLTC','WLTC','NEDC'].map(value => ({value,label:value}))]}
          onChange={value => editFact(row.key,{standard:value})}/>}

          <label className="field">适用车型<input value={row.product_model} maxLength={150} onChange={e => editFact(row.key, {product_model:e.target.value})}/></label>
          <label className="field">来源编号<input value={row.source_id} maxLength={150} placeholder="选填" onChange={e => editFact(row.key, {source_id:e.target.value})}/></label>
        </div>
      </fieldset>)}
    </section>
    <section aria-label="证明材料">
      <div className="record-heading">
        <h4>证明材料</h4>
        <button type="button" className="button text-action" disabled={evidence.length >= MAX_ROWS} onClick={() =>
          onEvidence([...evidence, {key: crypto.randomUUID(), id: nextId('DOC', evidence), type: '',
            claim_quote: '', product_model: model}])
        }><Plus size={16}/>添加材料</button>
      </div>
      {evidence.map((row, index) => <fieldset className="record" key={row.key}>
        <legend>材料 {index + 1}</legend>
        <button type="button" className="icon remove" aria-label={`删除材料 ${index + 1}`} onClick={() =>
          onEvidence(evidence.filter(item => item.key !== row.key))
        }><Trash2 size={16}/></button>
        <div className="record-fields">
          <label className="field">材料编号<input value={row.id} maxLength={150} onChange={e => editEvidence(row.key, {id:e.target.value})}/></label>
          <label className="field">材料类型<input value={row.type} maxLength={150} placeholder="如检测报告" onChange={e => editEvidence(row.key, {type:e.target.value})}/></label>
          <label className="field wide">完整主张引文<textarea value={row.claim_quote} rows={2} maxLength={500} onChange={e => editEvidence(row.key, {claim_quote:e.target.value})}/></label>
          <label className="field wide">适用车型<input value={row.product_model} maxLength={150} onChange={e => editEvidence(row.key, {product_model:e.target.value})}/></label>
        </div>
      </fieldset>)}
    </section>
  </div>;
}
