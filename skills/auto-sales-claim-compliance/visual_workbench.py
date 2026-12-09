"""Streamlit visual-review screen. No remote calls until the operator opts in."""
from __future__ import annotations

import hashlib
import io
import json
import os
import zipfile

from assessment import SCHEMA_VERSION
from scripts.visual import (
    MAX_OCR_PAGES, OCR_ENDPOINT, analyze_visual_with_fallback, ocr_page, merge_native_and_ocr, read_visual, text_and_spans, qwen_visual_relations,
)


def render_visual(st, *, use_ai: bool, model: str, api_available: bool) -> None:
    st.subheader('01 · 上传图文宣传材料')
    st.caption('图片 / PDF → 有来源坐标的文字识别 → 法律风险初筛 → 原图逐行框选。当前只定位文字，不自动判断画面暗示、脚注醒目程度。')
    file = st.file_uploader('上传 JPEG、PNG、WebP 或 PDF（PDF 最多 6 页，文件 ≤12MB）',
                            type=['png', 'jpg', 'jpeg', 'webp', 'pdf'], key='v04_asset')
    if file is None:
        st.session_state.pop('v04_result', None)
        st.session_state.pop('v04_last_file', None)
        st.info('先上传一张海报或图文 PDF；如需 OCR，请在上传后勾选云端图片识别授权。')
        return
    content = file.getvalue()
    digest = hashlib.sha256(content).hexdigest()
    file_key = (file.name, digest)
    if st.session_state.get('v04_last_file') != file_key:
        st.session_state['v04_last_file'] = file_key
        st.session_state.pop('v04_result', None)
        st.session_state['v04_permission'] = False
        st.session_state['v04_do_ocr'] = False
        st.session_state['v04_force_full_ocr'] = False
        st.session_state['v04_visual_check'] = False
    try:
        pages = read_visual(content, file.name)
    except ValueError as exc:
        st.error(str(exc))
        return

    extracted, _ = text_and_spans(pages)
    pending = [p for p in pages if not p.lines]
    is_pdf = file.name.lower().endswith('.pdf')
    if is_pdf and any(p.lines for p in pages):
        st.info('PDF 已提取文字层，但嵌入的海报图片或扫描区域可能仍有漏字。可选择 OCR 补充识别整页图文。')
    st.caption(f'读取 {len(pages)} 页 · 本地已提取 {sum(len(p.lines) for p in pages)} 行 · 需要 OCR 的页面 {len(pending)} 页')
    a, b = st.columns(2)
    with a:
        material_id = st.text_input('审核编号', value='VISUAL-001', key='v04_material_id')
    with b:
        product_model = st.text_input('车型 / 版本', value='示例车型', key='v04_product')
    channel = st.selectbox('渠道', ['海报 / 物料', '官网 / 电商', '社交媒体', '其他'], key='v04_channel')
    facts_raw = st.text_area('产品事实 JSON（可选）', value='[]', height=80,
                             help='仅本地对照，不上传给 OCR；只支持 V0.3 既有的产品事实结构。', key='v04_facts')

    st.subheader('02 · 模型与隐私设置')
    do_ocr = st.checkbox('使用千问 OCR 识别图片/扫描页（可能产生费用）', value=False,
                         disabled=not pending, key='v04_do_ocr')
    force_ocr = bool(st.checkbox(
        '图文 PDF 增强：对整份 PDF 进行 OCR，包括有文字层的页面（按整页计费）',
        value=False, disabled=not is_pdf, key='v04_force_full_ocr'
    ) and is_pdf)
    ocr_enabled = do_ocr or force_ocr
    ocr_targets = pages if force_ocr else pending
    if ocr_enabled and len(ocr_targets) > MAX_OCR_PAGES:
        st.error(f'本次申请 OCR {len(ocr_targets)} 页，最多允许 {MAX_OCR_PAGES} 页；请拆分 PDF 后再处理。')
    visual_check = st.checkbox('额外分析主标题与免责声明的视觉关系（千问视觉模型，按需计费）', value=False, key='v04_visual_check')
    permission = st.checkbox('我确认该材料允许发送至阿里云百炼，且已删除不必要的个人信息和商业秘密',
                             value=False, key='v04_permission')
    if ocr_enabled or use_ai or visual_check:
        st.warning('OCR 会上传图片；千问语义增强会上传识别得到的宣传文字。两者分别计费。不会把产品事实 JSON 自动发送给模型。')
    else:
        st.caption('本地 PDF 数字文字可以完全离线核验。对纯图片如未启用 OCR，无法抽取文字，不会假装成功。')

    config_key = hashlib.sha256(json.dumps([SCHEMA_VERSION, file_key, material_id, product_model, channel, facts_raw,
                                          use_ai, model, do_ocr, force_ocr, visual_check, permission], ensure_ascii=False).encode()).hexdigest()
    if st.session_state.get('v04_result', {}).get('config_key') != config_key:
        st.session_state.pop('v04_result', None)
    if st.button('开始图文合规核验', type='primary', use_container_width=True):
        st.session_state.pop('v04_result', None)
        if (ocr_enabled or use_ai or visual_check) and (not api_available or not permission):
            st.error('请先配置 DASHSCOPE_API_KEY，并明确勾选云端处理授权；否则请关闭云端模式。')
        elif pending and not ocr_enabled:
            st.error('文件中存在图片/扫描页，必须明确开启 OCR 才能完成图文核验。')
        elif ocr_enabled and len(ocr_targets) > MAX_OCR_PAGES:
            st.error('OCR 页数超过当前上限。')
        else:
            try:
                facts = json.loads(facts_raw.strip() or '[]')
                run_pages = list(pages)
                if ocr_enabled:
                    with st.spinner('调用千问 OCR 提取文字及位置…'):
                        for i, page in enumerate(run_pages):
                            if not page.lines or force_ocr:
                                recognized = ocr_page(page, os.getenv('DASHSCOPE_API_KEY', ''),
                                                       model=os.getenv('QWEN_OCR_MODEL', 'qwen3.5-ocr'),
                                                       endpoint=os.getenv('QWEN_OCR_URL') or OCR_ENDPOINT)
                                run_pages[i] = merge_native_and_ocr(page, recognized) if page.lines else recognized
                with st.spinner('执行主张筛查与证据比对…'):
                    result = analyze_visual_with_fallback(
                        {'material_id': material_id, 'product_model': product_model,
                         'channel': channel, 'product_facts': facts}, run_pages,
                        use_qwen=use_ai, api_key=os.getenv('DASHSCOPE_API_KEY', '') if use_ai else None,
                        model=model, endpoint=os.getenv('QWEN_API_URL') or None)
                if visual_check:
                    observations = []
                    for page in run_pages[:3]:
                        try:
                            observations.extend(qwen_visual_relations(
                                page, os.getenv('DASHSCOPE_API_KEY', ''),
                                model=os.getenv('QWEN_VISUAL_MODEL', 'qwen3-vl-plus'),
                                endpoint=os.getenv('QWEN_API_URL') or 'https://dashscope.aliyuncs.com/compatible-mode/v1/chat/completions'))
                        except (ValueError, RuntimeError) as exc:
                            st.warning(f'第 {page.number} 页视觉关系分析未完成：{exc}；保留已完成的文字核验。')
                    result['report']['visual_review']['visual_relationships'] = observations
                    result['report']['visual_review']['visual_model_assessment'] = 'candidate_only_not_legal_conclusion'
                st.session_state['v04_result'] = {'file_hash': digest, 'config_key': config_key, 'data': result}
            except (ValueError, RuntimeError) as exc:
                st.error(f'图文审核中止：{exc}')

    persisted = st.session_state.get('v04_result')
    if not persisted or persisted.get('file_hash') != digest or persisted.get('config_key') != config_key:
        return
    result = persisted['data']
    report = result['report']
    if report['visual_review'].get('semantic_fallback'):
        st.warning('千问语义审核未完成，已保留 OCR 结果并降级到本地规则。原因：'
                   + report['visual_review'].get('semantic_fallback_reason', '未知错误')
                   + '。请检查 qwen-plus 的模型调用权限。')
    st.divider()
    st.subheader('03 · 原图风险标记')
    c1, c2, c3 = st.columns(3)
    c1.metric('待审核主张', report['finding_count'])
    c2.metric('可定位主张', report['visual_review']['located_findings'])
    c3.metric('未定位主张', len(report['visual_review']['unlocated_findings']))
    st.caption('标注单位为文字行，部分风险可能覆盖同一文字行。红=高优先级，橙=中优先级，蓝=待复核；不表示已经认定违法。')
    tab_view, tab_details, tab_observe, tab_json = st.tabs(['原图对照', '逐项法务审查', '视觉关系复核', '审核数据'])
    with tab_view:
        for i, marked in enumerate(result['annotated_pages']):
            st.markdown(f'**第 {i + 1} 页**')
            st.image(marked, use_container_width=True)
            st.download_button(f'下载第 {i + 1} 页标注 PNG', marked,
                               file_name=f'{material_id}_p{i+1}_annotated.png', mime='image/png', key=f'v04_dl_{i}')
    with tab_details:
        if not report['findings']:
            st.info('目前规则未命中。仍需人工复核整张海报的文图语境、免责声明和真实性。')
        for f in report['findings']:
            with st.expander(f"{f['id']} · {f['quote']} · {f['risk']}", expanded=f['risk'] == 'high'):
                boxes = result['mapped'].get(f['id'], [])
                st.write('**定位**：', '、'.join('第'+str(x['page'])+'页' for x in boxes) if boxes else '未定位，需人工核对')
                st.write('**风险原因**：', f['reason'])
                st.write('**证据状态**：', f.get('fact_check', {}).get('status', '未核验'))
                st.write('**待补证据**：', '、'.join(f['requested_evidence']))
                st.write('**建议修改**：', f['revision_suggestion'])
                for ref in f['legal_bases']:
                    st.markdown(f"[{ref['title']}·{ref['provision']}]({ref['url']})")
                st.caption('不自动认定违法或批准发布。')
    with tab_observe:
        observations = report['visual_review'].get('visual_relationships', [])
        if not observations:
            st.info('未启用视觉关系分析，或视觉模型未找到可靠的标题—限定语组合；这不等于广告不存在视觉误导风险。')
        for ob in observations:
            st.markdown(f"**第 {ob['page']} 页 · {ob['type']}**")
            st.write('主文案：', ob['headline'])
            st.write('可能相关的限定语：', ob['disclaimer'])
            st.caption('仅为人工复核线索；OCR原文与坐标已校验，不自动认定违法。')
    with tab_json:
        st.json(report, expanded=False)
        st.download_button('导出审核 JSON', json.dumps(report, ensure_ascii=False, indent=2),
                           file_name=f'{material_id}_v04.json', mime='application/json')
    if len(result['annotated_pages']) > 1:
        output = io.BytesIO()
        with zipfile.ZipFile(output, mode='w', compression=zipfile.ZIP_DEFLATED) as bundle:
            for i, marked in enumerate(result['annotated_pages']):
                bundle.writestr(f'page_{i+1:02d}_review.png', marked)
        st.download_button('下载所有已标注图片 ZIP', output.getvalue(),
                           file_name=f'{material_id}_annotated_pages.zip', mime='application/zip')
    st.caption('限制：文字坐标只覆盖可识别文字，尚不包含图片暗示、免责声明字号/视觉显著性的自动判定。')
