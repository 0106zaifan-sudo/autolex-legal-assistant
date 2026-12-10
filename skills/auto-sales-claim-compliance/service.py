"""Private, stateless HTTP workbench for the existing AutoClaim engine."""
from __future__ import annotations

import base64
import hashlib
import json
import os
import sys
from pathlib import Path
from secrets import token_bytes
from uuid import uuid4

from flask import Flask, Response, render_template, request, send_from_directory
from werkzeug.exceptions import BadRequest, RequestEntityTooLarge

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / 'scripts'))

import autoclaim_chat as chat
import v03
from assessment import SCHEMA_VERSION
from attachments import MAX_ATTACHMENT_BYTES, MAX_ATTACHMENTS
import visual
from risk_emphasis import emphasize_risk

VERSION = '0.6.3-review.1'
DIST = ROOT / 'frontend' / 'dist'
app = Flask(__name__)
app.add_template_filter(emphasize_risk, 'emphasize_risk')
app.config.update(MAX_CONTENT_LENGTH=13 * 1024 * 1024, MAX_FORM_MEMORY_SIZE=768 * 1024,
                  MAX_FORM_PARTS=MAX_ATTACHMENTS + 4)
context_secret = os.getenv('AUTOCLAIM_CHAT_CONTEXT_SECRET', '').encode('utf-8')
if context_secret and len(context_secret) < 32:
    raise ValueError('AUTOCLAIM_CHAT_CONTEXT_SECRET must be at least 32 bytes')
app.config['CHAT_CONTEXT_KEY'] = context_secret or token_bytes(32)

DEMO_TEXT = (
    '真正的全自动驾驶\nCLTC续航800公里\n'
    '限时价低至19.9万元，终身免费升级\n'
    '本功能仅为 L2 级\n辅助驾驶，驾驶员须随时接管。'
)
DEMO_MODEL = '示例电动车 Pro'
DEMO_FACTS = [{'id': 'FACT-01', 'kind': 'range_km', 'value': 750, 'standard': 'CLTC',
               'product_model': DEMO_MODEL, 'source_id': 'DOC-01'}]


def demo_pdf() -> bytes:
    import pymupdf as fitz

    with fitz.open() as doc:
        page = doc.new_page(width=740, height=540)
        navy = (0.05, 0.13, 0.25)
        page.draw_rect(page.rect, color=None, fill=(0.94, 0.97, 1))
        page.draw_rect(fitz.Rect(0, 0, 740, 300), color=None, fill=navy)
        page.insert_text((54, 58), 'AUTOCLAIM / SYNTHETIC MATERIAL', fontsize=13, color=(0.59, 0.75, 1))
        page.insert_text((54, 143), '真正的全自动驾驶', fontname='china-s', fontsize=43, color=(1, 1, 1))
        page.insert_text((54, 217), 'CLTC续航800公里', fontname='china-s', fontsize=30, color=(0.71, 0.83, 1))
        page.insert_text((54, 366), '限时价低至19.9万元，终身免费升级', fontname='china-s', fontsize=25, color=navy)
        page.insert_text((54, 441), '本功能仅为 L2 级', fontname='china-s', fontsize=15, color=navy)
        page.insert_text((54, 470), '辅助驾驶，驾驶员须随时接管。', fontname='china-s', fontsize=15, color=navy)
        return doc.tobytes()


def read_settings() -> dict:
    try:
        settings = json.loads(request.form.get('settings', '{}'))
    except ValueError as exc:
        raise ValueError('提交的设置或证据 JSON 格式有误。') from exc
    if not isinstance(settings, dict):
        raise ValueError('设置必须为 JSON 对象。')
    for name in ('semantic', 'ocr', 'full_ocr', 'vision', 'consent', 'prompt_ocr'):
        if name in settings and type(settings[name]) is not bool:
            raise ValueError('模型开关必须为布尔值。')
    for name in ('material_id', 'product_model', 'product_configuration', 'channel'):
        value = settings.get(name, '')
        if not isinstance(value, str) or len(value) > 150:
            raise ValueError('材料编号、车型、配置和渠道最多 150 字。')
    for name in ('product_facts', 'evidence'):
        value = settings.get(name, [])
        if (not isinstance(value, list) or len(value) > 100
                or any(not isinstance(item, dict) or not isinstance(item.get('id'), str)
                       or not item['id'].strip() for item in value)):
            raise ValueError('事实和证据各最多 100 条，每条须有非空字符串 id。')
        if len({item['id'] for item in value}) != len(value):
            raise ValueError('同一登记列表内的编号必须唯一。')
    return settings


def read_attachments() -> list[tuple[str, str, bytes]]:
    uploads = [(role, upload) for field, role in (
        ('product_fact_files', 'product_facts'), ('evidence_files', 'evidence'),
    ) for upload in request.files.getlist(field) if upload.filename]
    if len(uploads) > MAX_ATTACHMENTS:
        raise ValueError(f'事实和证明附件合计最多 {MAX_ATTACHMENTS} 份。')
    files = []
    for role, upload in uploads:
        content = upload.read(MAX_ATTACHMENT_BYTES + 1)
        if len(content) > MAX_ATTACHMENT_BYTES:
            raise ValueError('每份事实或证明附件须为 1 字节至 4 MiB。')
        if not content or len(upload.filename) > 255:
            raise ValueError('事实或证明附件不能为空，文件名最多 255 字。')
        files.append((role, upload.filename, content))
    return files


def input_snapshot(settings, filename, content, text, attachment_files, semantic_options) -> str:
    descriptor = {
        'assessment_version': SCHEMA_VERSION, 'workbench_version': VERSION,
        'settings': settings, 'material_filename': filename,
        'material_sha256': hashlib.sha256(content if filename else text.encode('utf-8')).hexdigest(),
        'attachments': [(role, name, hashlib.sha256(data).hexdigest()) for role, name, data in attachment_files],
        'semantic_configuration': {key: semantic_options[key] for key in ('use_qwen', 'model', 'endpoint')},
        'visual_configuration': {key: os.getenv(key) for key in ('QWEN_OCR_MODEL', 'QWEN_OCR_URL', 'QWEN_VISUAL_MODEL')},
    }
    canonical = json.dumps(descriptor, ensure_ascii=True, sort_keys=True, separators=(',', ':'), allow_nan=False)
    return hashlib.sha256(canonical.encode('ascii')).hexdigest()


def text_review(payload, semantic_options, attachment_files):
    try:
        return v03.run_pipeline(payload, **semantic_options, attachment_files=attachment_files)
    except RuntimeError as exc:
        if not semantic_options['use_qwen'] or not visual.is_semantic_provider_error(exc):
            raise
        report = v03.run_pipeline(payload, attachment_files=attachment_files)
        report.update(semantic_mode='rules_only_after_semantic_provider_failure',
                      ai_status='semantic_provider_failed_rules_fallback',
                      semantic_fallback_reason=str(exc))
        return report


def visual_review(payload, settings, content, filename, key, semantic_options, attachment_files):
    pages = visual.read_visual(content, filename)
    missing = [page.number for page in pages if not page.lines]
    if settings.get('prompt_ocr') and missing and not settings.get('ocr'):
        numbers = '、'.join(map(str, missing))
        if len(missing) > visual.MAX_OCR_PAGES:
            raise ValueError('每次最多 OCR 3 页，请拆分材料。')
        raise chat.InputError('ocr_consent_required',
                              f'第 {numbers} 页未提取到文字。是否仅将这些页面发送到云端进行本次 OCR？', 409)
    targets = [i for i, page in enumerate(pages) if settings.get('full_ocr') or
               (settings.get('ocr') and not page.lines)]
    if len(targets) > visual.MAX_OCR_PAGES:
        raise ValueError('每次最多 OCR 3 页，请拆分材料。')
    warnings = []
    for index in targets:
        page = pages[index]
        try:
            recognized = visual.ocr_page(
                page, key, model=os.getenv('QWEN_OCR_MODEL') or 'qwen3.5-ocr',
                endpoint=os.getenv('QWEN_OCR_URL') or visual.OCR_ENDPOINT)
        except RuntimeError as exc:
            warnings.append(f'第 {page.number} 页 OCR 未完成：{exc}')
            continue
        pages[index] = visual.merge_native_and_ocr(page, recognized) if page.lines else recognized
    unread = [p.number for p in pages if not p.lines]
    if unread and settings.get('prompt_ocr') and settings.get('ocr'):
        raise chat.InputError('ocr_incomplete', '云端 OCR 未完成。材料已保留，可以重试。', 502)
    if len(unread) == len(pages):
        raise ValueError('没有可审核文字。' + (' '.join(warnings) or '请授权启用 OCR。'))
    if unread:
        warnings.append('以下页面未提取到文字，未纳入审核：' + '、'.join(map(str, unread)))
    if filename.lower().endswith('.pdf') and any(p.origin == 'pdf_text' for p in pages):
        warnings.append('部分 PDF 页面仅审核了文字层，嵌入图片里的文案可能未识别。')
    result = visual.analyze_visual_with_fallback(payload, pages, **semantic_options, attachment_files=attachment_files)
    report = result['report']
    details = report['visual_review']
    claim_locations, _ = visual.match_findings(report['claims'], result['regions'])
    details.update(unread_pages=unread, regions=result['regions'], finding_locations=result['mapped'],
                   claim_locations=claim_locations)
    conflicts = []
    for page in pages:
        native = [line for line in page.lines if line['source'] == 'pdf_native']
        ocr = [line for line in page.lines if line['source'] == 'qwen_ocr']
        for a in native:
            for b in ocr:
                if visual.boxes_overlap(a['rect'], b['rect']) and visual.normalized_line(a['text']) != visual.normalized_line(b['text']):
                    conflicts.append({'page': page.number, 'native': a, 'ocr': b})
    details['reading_conflicts'] = conflicts
    if conflicts:
        warnings.append('PDF 文字层和 OCR 对同一位置存在不同读数，已保留两份原文供复核。')
    if settings.get('vision'):
        observations = []
        if len(pages) > visual.MAX_OCR_PAGES:
            warnings.append('视觉关系分析仅覆盖前 3 页。')
        for page in pages[:visual.MAX_OCR_PAGES]:
            try:
                observations.extend(visual.qwen_visual_relations(
                    page, key, model=os.getenv('QWEN_VISUAL_MODEL') or 'qwen3-vl-plus',
                    endpoint=semantic_options['endpoint']))
            except (ValueError, RuntimeError) as exc:
                warnings.append(f'第 {page.number} 页视觉关系未完成：{exc}')
        details['visual_relationships'] = observations
    return report, warnings, [
        {'page': page.number, 'width': page.width, 'height': page.height,
         'original_png': base64.b64encode(page.png).decode('ascii'),
         'marked_png': base64.b64encode(marked).decode('ascii')}
        for page, marked in zip(pages, result['annotated_pages'])
    ]


@app.after_request
def private_headers(response):
    response.headers['Cache-Control'] = 'no-store'
    response.headers['X-Content-Type-Options'] = 'nosniff'
    response.headers['Content-Security-Policy'] = (
        "default-src 'self'; img-src 'self' data: blob:; style-src 'self'; "
        "object-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
    return response


@app.get('/api/settings')
def settings():
    return {'cloud_available': bool(os.getenv('DASHSCOPE_API_KEY')), 'version': VERSION,
            'assessment_version': SCHEMA_VERSION}


@app.get('/api/demo.pdf')
def demo():
    return Response(demo_pdf(), mimetype='application/pdf')


def read_material():
    file = request.files.get('material')
    if not file:
        return '', b'', request.form.get('text', '')
    content = file.read(visual.MAX_FILE_BYTES + 1)
    if len(content) > visual.MAX_FILE_BYTES:
        raise ValueError('上传文件最大 12 MB。')
    return file.filename, content, request.form.get('text', '')


def run_review(settings, material, attachment_files):
    """Shared review operation for both HTTP entry points."""
    key = os.getenv('DASHSCOPE_API_KEY', '')
    if any(settings.get(name) for name in ('semantic', 'ocr', 'full_ocr', 'vision')):
        if not settings.get('consent') or not key:
            raise ValueError('云端审核需要服务端百炼密钥与本次材料的明确授权。')
    semantic_options = {
        'use_qwen': settings.get('semantic', False), 'api_key': key,
        'endpoint': os.getenv('QWEN_API_URL') or v03.DEFAULT_QWEN_URL,
        'model': os.getenv('QWEN_MODEL') or 'qwen3.5-plus',
    }
    payload = {name: settings.get(name, '') for name in ('material_id', 'product_model', 'product_configuration', 'channel')}
    payload.update({name: settings.get(name, []) for name in ('product_facts', 'evidence')})
    filename, content, submitted_text = material
    suffix = Path(filename).suffix.lower()
    snapshot = input_snapshot(settings, filename, content, submitted_text, attachment_files, semantic_options)
    if filename and suffix not in ('.txt', '.md'):
        report, warnings, pages = visual_review(payload, settings, content, filename, key, semantic_options, attachment_files)
    else:
        if any(settings.get(name) for name in ('ocr', 'full_ocr', 'vision')):
            raise ValueError('OCR 和视觉分析仅适用于图片或 PDF。')
        try:
            payload['text'] = content.decode('utf-8-sig') if filename else submitted_text
        except UnicodeError as exc:
            raise ValueError('请上传 UTF-8 编码的文字文件。') from exc
        report, warnings, pages = text_review(payload, semantic_options, attachment_files), [], []
    report.update(
        workbench_version=VERSION,
        report_id='AC-' + uuid4().hex[:16].upper(),
        input_fingerprint=snapshot,
        material_filename=filename or None,
        product_facts=payload['product_facts'],
        evidence=payload['evidence'],
    )
    report['warnings'] = warnings
    legal_fallback = report.get('semantic_fallback_reason') or report.get('visual_review', {}).get('semantic_fallback_reason')
    if legal_fallback:
        warnings.append('千问语义处理未完成，已保留本地规则及可用定位。' + legal_fallback)
    for document in report['attachments']:
        warnings.extend(f"{document['filename']}：{warning}" for warning in document['warnings'])
    # Single lawyer-facing report. Retain the older HTML keys as API aliases
    # for existing consumers, never produce two different reports.
    detailed = render_template('report.html', report=report,
                               source_text=payload.get('text', ''))
    return {'report': report, 'pages': pages, 'readable_report': detailed,
            'reports': {'business_brief': detailed, 'legal_detailed': detailed}}


@app.post('/api/review')
def review_request():
    if request.headers.get('X-AutoClaim-Review') != '1':
        return {'error': '请求来源无效。'}, 403
    try:
        settings = read_settings()
        attachments = read_attachments()
        return run_review(settings, read_material(), attachments)
    except (ValueError, RecursionError) as exc:
        return {'error': str(exc)}, 400


@app.get('/api/chat/settings')
def chat_settings():
    return chat.capabilities()


@app.post('/api/chat')
def chat_request():
    if request.headers.get('X-AutoClaim-Chat') != '1':
        return chat.error_response('invalid_request_source', '请求来源无效。', 403)
    try:
        settings, material, attachments = {}, ('', b'', ''), []
        if request.is_json:
            request.max_content_length = chat.MAX_METADATA_BYTES
            turn = chat.parse_turn(request.get_data())
        elif request.mimetype == 'multipart/form-data':
            if (set(request.form) - {'chat', 'text', 'settings'}
                    or set(request.files) - {'material', 'product_fact_files', 'evidence_files'}
                    or any(len(request.form.getlist(field)) != 1 for field in request.form)
                    or len(request.files.getlist('material')) > 1):
                raise chat.InputError('invalid_request', '表单含未知字段、重复值或多份广告主材料。')
            turn = chat.parse_turn(request.form.get('chat', '').encode('utf-8'))
            try:
                settings, material, attachments = read_settings(), read_material(), read_attachments()
            except ValueError as exc:
                raise chat.InputError('invalid_review_input', str(exc)) from None
        else:
            return chat.error_response('unsupported_media_type', '请提交 JSON 或 multipart/form-data。', 415)
        return chat.handle(turn, settings, material, attachments, app.config['CHAT_CONTEXT_KEY'], run_review)
    except chat.InputError as exc:
        return chat.error_response(exc.code, exc.message, exc.status)
    except (BadRequest, RecursionError, UnicodeError):
        return chat.error_response('invalid_request', '请求格式无效。', 400)


@app.errorhandler(RequestEntityTooLarge)
def too_large(_error):
    if request.endpoint == 'chat_request':
        return chat.error_response('request_too_large', '请求超过聊天或工作台上传限制。', 413)
    return {'error': '请求超过工作台上传限制。'}, 413


@app.get('/')
def index():
    if not (DIST / 'index.html').is_file():
        return '请先在 frontend 安装依赖并执行 npm run build。', 503
    return send_from_directory(DIST, 'index.html')


@app.get('/assets/<path:filename>')
def assets(filename):
    return send_from_directory(DIST / 'assets', filename)
