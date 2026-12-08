"""AutoClaim Review V0.4 — private, stateless legal-review demonstration workbench.

Run: streamlit run workbench.py --server.address 0.0.0.0 --server.port 8502
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / 'scripts'))

import streamlit as st  # noqa: E402
from visual_workbench import render_visual  # noqa: E402
from v03 import SCHEMA_VERSION, run_pipeline  # noqa: E402
from evidence_matrix import markdown as matrix_markdown  # noqa: E402

DEMO = (
    "示例电动车 Pro 搭载 L2 辅助驾驶，驾驶位可全程无人值守。\n"
    "CLTC续航800公里，充电5分钟可跑200公里。\n"
    "限时价低至19.9万元，销量稳居前三，终身免费升级！"
)
DEMO_FACTS = [
    {"id": "FACT-01", "kind": "range_km", "value": 750, "standard": "CLTC",
     "product_model": "示例电动车 Pro", "source_id": "DOC-01"},
    {"id": "FACT-02", "kind": "price_yuan", "value": 199000,
     "product_model": "示例电动车 Pro", "source_id": "DOC-02"},
]


def read_uploaded(uploaded) -> str:
    content = uploaded.getvalue()
    if len(content) > 15 * 1024 * 1024:
        raise ValueError('文件超过 15MB，请缩小后重试')
    suffix = uploaded.name.lower().rsplit('.', 1)[-1]
    if suffix in ('txt', 'md'):
        return content.decode('utf-8-sig')
    if suffix == 'pdf':
        try:
            import fitz
        except ImportError as exc:
            raise ValueError('尚未安装 PyMuPDF，请安装 requirements-workbench.txt') from exc
        with fitz.open(stream=content, filetype='pdf') as doc:
            if len(doc) > 60:
                raise ValueError('最多支持 60 页 PDF')
            result = '\n'.join(page.get_text(sort=True) for page in doc)
        if not result.strip():
            raise ValueError('该 PDF 没有可提取文字。扫描件暂不支持 OCR，请先复制文字。')
        return result
    raise ValueError('仅支持 .txt、.md、.pdf 文件')


def evidence_rows(report: dict) -> dict:
    rows = []
    for f in report['findings']:
        linked = f['submitted_evidence']
        fact = f.get('fact_check', {})
        rows.append({
            'finding_id': f['id'], 'category': f['category'], 'quote': f['quote'],
            'span': f['span'], 'risk': f['risk'],
            'legal_basis_ids': [b['id'] for b in f['legal_bases']],
            'evidence_status': fact.get('status', 'human_context_review_required'),
            'submitted_evidence': linked, 'requested_evidence': f['requested_evidence'],
            'revision_suggestion': f['revision_suggestion'], 'human_decision': 'pending',
        })
    return {'material_id': report['material_id'], 'finding_count': len(rows),
            'human_review_required': True, 'rows': rows}


def show_findings(report: dict) -> None:
    if not report['findings']:
        st.info('当前规则及选用模型未发现待核验主张，仍需人工检查完整广告语境。')
        return
    for f in report['findings']:
        summary = f"{f['id']} · {f['quote']} · {f['risk']} · {f.get('source', 'rule')}"
        with st.expander(summary, expanded=f['risk'] == 'high'):
            st.write('**原文定位**：字符', f['span']['start'], '—', f['span']['end'])
            st.write('**核验原因**：', f['reason'])
            fact = f.get('fact_check', {})
            st.write('**产品事实对照**：', fact.get('status', '待人工核验'))
            if fact.get('fact_ids'):
                st.caption('关联产品事实编号：' + ', '.join(fact['fact_ids']))
            st.write('**已提交证据**：', ', '.join(x['id'] + '（待核验）' for x in f['submitted_evidence']) or '暂未绑定')
            st.write('**建议补充材料**：', '、'.join(f['requested_evidence']))
            st.write('**建议修改方向**：', f['revision_suggestion'])
            st.write('**法规线索（须核对现行效力和具体适用）**：')
            for law in f['legal_bases']:
                st.markdown(f"- [{law['title']} · {law['provision']}]({law['url']})")
            st.caption('法律结论：待人工复核。模型输出和证据登记均不构成发布许可。')


def review_input_signature(payload: dict, *, use_ai: bool, model: str) -> str:
    """Tie each cached Streamlit report to the EXACT input and review configuration."""
    content = json.dumps({'payload': payload, 'use_ai': use_ai, 'model': model, 'schema': SCHEMA_VERSION},
                         sort_keys=True, ensure_ascii=False, separators=(',', ':'))
    return hashlib.sha256(content.encode('utf-8')).hexdigest()


def main() -> None:
    st.set_page_config(page_title='AutoClaim Review · 法务审核工作台', page_icon='⚖️', layout='wide')
    st.title('AutoClaim Review')
    st.caption('汽车销售宣传合规核验 Skill · V0.3 内部演示｜规则初筛 + 可选千问语义抽取 + 产品事实对照')
    with st.sidebar:
        st.subheader('运行配置')
        api_available = bool(os.getenv('DASHSCOPE_API_KEY'))
        mode = st.radio('审核模式', ['本地规则（无需 API）', '千问增强（需 API Key）'], index=0)
        use_ai = mode.startswith('千问')
        model = st.text_input('千问模型', value=os.getenv('QWEN_MODEL', 'qwen-plus'))
        if use_ai and not api_available:
            st.error('尚未配置 DASHSCOPE_API_KEY，不能使用千问模式。')
        if use_ai:
            st.warning('开启后，本次输入的宣传文案会发送给阿里云百炼。请勿上传未经授权的商业秘密或客户个人信息。每次点击审核都会调用一次模型，可能产生费用。')
        else:
            st.caption('不进行任何外部 AI 请求；全部文本在工作台本地处理。')
        st.divider()
        st.caption('无账号、无数据库、无自动发布。Codespaces 端口必须保持 Private。')

    def clear_review_cache():
        for key in ('report', 'report_input_signature', 'v04_result'):
            st.session_state.pop(key, None)

    material_type = st.radio('材料类型', ['文字材料', '图片 / 图文 PDF'], horizontal=True,
                             on_change=clear_review_cache)
    if material_type == '图片 / 图文 PDF':
        render_visual(st, use_ai=use_ai, model=model, api_available=api_available)
        return

    if 'material_text' not in st.session_state:
        st.session_state['material_text'] = DEMO
    if 'facts_text' not in st.session_state:
        st.session_state['facts_text'] = json.dumps(DEMO_FACTS, ensure_ascii=False, indent=2)

    a, b = st.columns([2, 1], vertical_alignment='bottom')
    with a:
        st.subheader('01 · 待审宣传材料')
    with b:
        if st.button('载入演示案例', use_container_width=True):
            st.session_state['material_text'] = DEMO
            st.session_state['facts_text'] = json.dumps(DEMO_FACTS, ensure_ascii=False, indent=2)
            st.session_state.pop('report', None)
            st.session_state.pop('report_input_signature', None)
            st.rerun()
    uploaded = st.file_uploader('上传 .txt、.md 或可提取文字的 PDF（可选）', type=['txt', 'md', 'pdf'])
    if uploaded is not None:
        if st.button('导入文件文字'):
            try:
                st.session_state['material_text'] = read_uploaded(uploaded)
                st.session_state.pop('report', None)
                st.session_state.pop('report_input_signature', None)
                st.rerun()
            except ValueError as exc:
                st.error(str(exc))
    st.text_area('完整宣传文案', key='material_text', height=170, max_chars=50000)
    c1, c2, c3 = st.columns(3)
    material_id = c1.text_input('审核编号', value='DEMO-001')
    product_model = c2.text_input('车型 / 版本', value='示例电动车 Pro')
    channel = c3.selectbox('宣传渠道', ['海报 / 物料', '官网 / 电商', '销售话术', '短视频 / 社交媒体', '其他'])

    with st.expander('02 · 产品事实及证明材料（可选）', expanded=True):
        st.caption('下方是人工登记的演示事实，不能自动证明产品真实性。值冲突会提示人工核验；一致也不会放行。')
        st.text_area('产品事实 JSON（range_km / price_yuan）', key='facts_text', height=165)
        st.caption('格式：[{"id":"FACT-01","kind":"range_km","value":750,"standard":"CLTC","product_model":"示例电动车 Pro","source_id":"DOC-01"}]')

    current_input = {'text': st.session_state['material_text'], 'material_id': material_id,
                     'product_model': product_model, 'channel': channel,
                     'facts_text': st.session_state['facts_text']}
    current_signature = review_input_signature(current_input, use_ai=use_ai, model=model)
    if st.button('执行合规核验', type='primary', use_container_width=True):
        if use_ai and not api_available:
            st.error('请先在 Codespaces Secrets 配置 DASHSCOPE_API_KEY，或切回本地规则模式。')
        else:
            try:
                facts = json.loads(st.session_state['facts_text'] or '[]')
                payload = {'text': st.session_state['material_text'], 'material_id': material_id,
                           'product_model': product_model, 'channel': channel, 'product_facts': facts}
                with st.spinner('正在核验主张及产品事实…'):
                    st.session_state['report'] = run_pipeline(
                        payload, use_qwen=use_ai, model=model,
                        endpoint=os.getenv('QWEN_API_URL', 'https://dashscope.aliyuncs.com/compatible-mode/v1/chat/completions'))
                    st.session_state['report_input_signature'] = current_signature
            except (ValueError, RuntimeError) as exc:
                st.error(f'审核未完成：{exc}')
                st.session_state.pop('report', None)
                st.session_state.pop('report_input_signature', None)

    if st.session_state.get('report') and st.session_state.get('report_input_signature') != current_signature:
        st.session_state.pop('report', None)
        st.session_state.pop('report_input_signature', None)
        st.info('材料或设置已修改，请重新核验。')
    report = st.session_state.get('report')
    if not report:
        st.info('点击「执行合规核验」查看分项审核结果。演示案例使用虚构车型和数据。')
        return
    st.divider()
    st.subheader('03 · 审核结果')
    metrics = st.columns(4)
    high = sum(f['risk'] == 'high' for f in report['findings'])
    mids = sum(f['risk'] == 'medium' for f in report['findings'])
    conflict = sum(f.get('fact_check', {}).get('status') == 'numeric_conflict_pending_human_review' for f in report['findings'])
    metrics[0].metric('待核验主张', report['finding_count'])
    metrics[1].metric('高优先级', high)
    metrics[2].metric('需补证 / 核对', mids)
    metrics[3].metric('数值冲突线索', conflict)
    st.caption('审核建议：' + report['publication_recommendation'] + '｜AI：' + report['ai_status'] + '｜始终需要人工法务复核')
    tab1, tab2, tab3 = st.tabs(['逐项审核', '主张—证据矩阵', 'JSON 结果'])
    with tab1:
        show_findings(report)
    with tab2:
        matrix = evidence_rows(report)
        st.dataframe([{'编号': r['finding_id'], '主张': r['quote'], '等级': r['risk'],
                       '核验状态': r['evidence_status'], '来源': report['semantic_mode']}
                      for r in matrix['rows']], use_container_width=True, hide_index=True)
        st.download_button('导出证据矩阵 Markdown', data=matrix_markdown(matrix),
                           file_name=f"{report['material_id']}_evidence_matrix.md", mime='text/markdown')
    with tab3:
        result = json.dumps(report, ensure_ascii=False, indent=2)
        st.json(report, expanded=False)
        st.download_button('导出审核结果 JSON', data=result, file_name=f"{report['material_id']}_review.json", mime='application/json')
    st.caption('声明：此工具是内部辅助审查工作流，不提供法规实时更新、证据真实性鉴定、法律最终意见或广告自动放行。')


if __name__ == '__main__':
    main()
