"""Stateless orchestration of conversation and the existing review Skill."""
from __future__ import annotations

import hashlib
import json
import os
import re
import unicodedata
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from itsdangerous import BadData, URLSafeTimedSerializer

import chat_model
from assessment import SCHEMA_VERSION
from review import LEGAL_SNAPSHOT, MAX_TEXT_LENGTH, SOURCES

VERSION = '1.0'
MAX_METADATA_BYTES = 64 * 1024
MAX_MESSAGE_CHARS = 4_000
MAX_HISTORY_MESSAGES = 12
MAX_HISTORY_CHARS = 12_000
MAX_HISTORY_MESSAGE_CHARS = 2_000
MAX_TOKEN_CHARS = 24_000
TOKEN_MAX_AGE = 12 * 60 * 60
MAX_CONTEXT_CLAIMS = 20
CASE_ID = re.compile(r'[A-Za-z0-9_-]{1,64}')
CLAIM_ID = re.compile(r'\bC-[0-9]{3,}\b', re.I)
INLINE = re.compile(
    r'^\s*(?:(?:请|麻烦)\s*)?(?:帮我\s*)?'
    r'(?:审核|审查|核验|复核)(?:以下|这段|这份)?(?:汽车)?(?:广告|宣传文案|文案|材料)?'
    r'\s*[：:]\s*(?P<text>\S[\s\S]*)$', re.I,
)
# Natural language review requests commonly omit a colon or use conversational
# wording.  Keep this deliberately narrow so ordinary legal questions still go
# through the consultation path.
NATURAL_REVIEW = re.compile(
    r'(?=[\s\S]{0,80}(?:广告|宣传|文案|海报|材料|附件|这段|这句|风险|合规|能不能发|能否发布))'
    r'(?=[\s\S]{0,80}(?:审核|审查|初审|复核|核验|检查|看看|评估|判断|把关|扫描|排查|审一下|发布|能不能发))',
    re.I | re.S,
)
NATURAL_VERIFY = re.compile(
    r'(?:核对|对照|比对|核验).{0,30}(?:产品|事实|证据|证明|数据|续航|价格|配置)', re.I | re.S
)
COURTESY = r'(?:(?:请你|请|麻烦|我想|我需要|我希望|能否|能不能|可以|能|帮我|帮忙)\s*)*'
SUBJECT = r'(?:一下|一遍)?(?:这份|这段|这个|该|当前|上述|附件(?:里|中的)?|刚(?:刚)?上传的|以下)?'
OBJECT = r'(?:广告(?:文案|材料)?|宣传(?:文案|材料)?|文案|海报|材料|附件|文件)?'
END = r'\s*(?:一下|一遍|看看)?\s*(?:吧|吗)?[。！!？?\s]*'
DIRECT_REQUESTS = {
    'rereview': re.compile(
        COURTESY + r'(?:根据|基于|结合|用|按)?\s*(?:这份|这些|刚补充的)?'
        r'(?:新增(?:的)?(?:证明|产品|证据)?材料|(?:新增(?:的)?|新的?|补充(?:的)?)(?:证据|材料|附件|检测报告|证明文件))?[，,\s]*'
        r'(?:重新(?:审核|审查|核验|比对|检查)|重审|再(?:审核|审查|核验|比对))(?:所有|全部)?' + SUBJECT + OBJECT + END),
    'verify': re.compile(
        COURTESY + r'(?:(?:做一次|做个|做|进行|开始)?(?:产品事实与证据核验|证据核验|事实核验)'
        r'|(?:核验|对照|比对|核对)' + SUBJECT + OBJECT + r'(?:的)?(?:产品事实|事实|证据|数值|续航|价格|和证据)?'
        r'|(?:用|根据|结合|对照)(?:附件|证据|证明材料)(?:核验|核对|比对)' + SUBJECT + OBJECT + r')' + END),
    'review': re.compile(
        COURTESY + r'(?:(?:做一次|做个|做|进行|开始)?(?:全面|合规|重点)?(?:审核|审查|初审|复核|检查|审)' +
        SUBJECT + OBJECT + r'(?:的)?(?:合规风险|宣传风险|是否合规)?|(?:看看|检查)' + SUBJECT + OBJECT +
        r'(?:有没有|是否有|有无)(?:合规|宣传|法律)?风险)' + END),
}
FOCUS_COMMAND = re.compile(
    COURTESY + r'(?:重点(?:审核|审查|核验|看看|看)|(?:审核|审查|核验)' + SUBJECT + OBJECT +
    r'[、，,：:\s]+(?:重点(?:审核|审查|核验|看看|看)?)?)\s*'
    + SUBJECT + OBJECT + r'(?:的)?(?P<topics>[^？?。！!\n]{1,45})[。！!\s]*'
)
FOCUS_TOPICS = {
    'driving_automation': r'辅助驾驶|智驾|自动驾驶',
    'range_and_performance': r'续航|CLTC|WLTC',
    'charging_performance': r'充电|补能|SOC',
    'pricing_and_promotion': r'价格|售价|促销|优惠',
    'market_ranking': r'销量|排名|第一',
    'absolute_term': r'绝对化|最佳|最高级',
    'service_commitment': r'权益|免费|质保',
    'safety_guarantee': r'安全|事故',
}
UPLOAD_NOTE = re.compile(
    r'(?:这是|这里是|附件是|文件已上传|已上传|上传了|发给你了|见附件|请查收|请看附件|材料在附件)'
    r'(?:(?!审核|核验|审查|检查|比对|风险|是否|合规|请问)[^？?。！!\n]){0,44}[。！!\s]*'
)
NEW_REVIEW = re.compile(COURTESY + r'(?:开始|开启|新建)(?:一个|一次)?新(?:的)?(?:广告|宣传|材料)(?:合规)?审核' + END)
REPORT_REF = re.compile(
    r'(?:为什么|为何).{0,20}(?:这[一条项句]|判定).{0,15}风险|这(?:条|项)(?:法律)?依据|'
    r'(?:当前|刚才|上[一份个次]|上面|这份|这个|该|前面|刚出的)(?:的)?(?:审核)?(?:报告|主张|结论|风险)|'
    r'(?:报告|结论)(?:里|中|上|显示|为什么|为何)|(?:解释|解读)(?:一下)?(?:审核)?(?:报告|主张|结论)|'
    r'^(?:为什么|为何|怎么改|如何改|什么依据|哪条|该补什么|需要补什么|那这句)[？?。\s]*$'
)
LEGAL_BOUNDARY = '以上为中国大陆汽车宣传合规的初步分析。正式使用前须核对法源现行效力、事实和适用范围，并由专业人员复核。'
EVIDENCE_BOUNDARY = '证据真实性及证明力待人工核验。'
OUTCOME_LABELS = {'fact_conflict': '事实冲突', 'wording_risk': '表述风险', 'evidence_insufficient': '证据不足'}
MODEL_MESSAGES = {
    'not_configured': '模型服务尚未配置。',
    'consent_required': '自由咨询需要本轮发送问题及所选聊天记录的授权。',
    'case_consent_required': '解释报告需要本轮发送其有限摘要的授权。',
    'timeout': '模型调用超时。',
    'access_denied': '模型服务拒绝访问。',
    'provider_error': '模型服务连接或处理失败。',
    'invalid_response': '模型未返回可采用的结果。',
}


class InputError(ValueError):
    def __init__(self, code, message, status=400):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status


@dataclass(frozen=True)
class Turn:
    message: str
    history: list[dict]
    case_id: str | None
    report_token: str | None
    service_hint: str | None
    chat_consent: bool
    case_consent: bool


def capabilities():
    chat_config = chat_model.configuration()
    return {
        'api_version': VERSION, 'assessment_version': SCHEMA_VERSION,
        'review_available': True, 'legal_chat_configured': chat_config is not None,
        'chat_model_name': chat_config.model if chat_config else None,
        'semantic_review_model_name': os.getenv('QWEN_MODEL') or 'qwen3.5-plus',
        'cloud_review_available': bool(os.getenv('DASHSCOPE_API_KEY')),
        'limits': {
            'metadata_bytes': MAX_METADATA_BYTES, 'message_chars': MAX_MESSAGE_CHARS,
            'history_messages': MAX_HISTORY_MESSAGES, 'history_chars': MAX_HISTORY_CHARS,
            'history_message_chars': MAX_HISTORY_MESSAGE_CHARS, 'report_context_claims': MAX_CONTEXT_CLAIMS,
        },
    }


def error_response(code, message, status):
    return {'api_version': VERSION, 'error': {'code': code, 'message': message}}, status


def valid_text(value, limit):
    return isinstance(value, str) and len(value) <= limit and all(
        char in '\t\n\r' or unicodedata.category(char) not in {'Cc', 'Cs'} for char in value
    )


def parse_turn(raw: bytes) -> Turn:
    if len(raw) > MAX_METADATA_BYTES:
        raise InputError('request_too_large', '聊天元数据最多 64 KiB。', 413)
    try:
        data = json.loads(raw.decode('utf-8'))
    except (ValueError, RecursionError):
        raise InputError('invalid_request', '聊天元数据须为 UTF-8 JSON 对象。') from None
    if not isinstance(data, dict) or set(data) - {
        'message', 'history', 'case_id', 'report_token', 'service_hint', 'consent',
    }:
        raise InputError('invalid_request', '聊天请求包含无效字段。')
    message = data.get('message', '')
    if not valid_text(message, MAX_MESSAGE_CHARS):
        raise InputError('invalid_message', f'消息须为文字，且最多 {MAX_MESSAGE_CHARS} 字。')
    history = data.get('history', [])
    if (not isinstance(history, list) or len(history) > MAX_HISTORY_MESSAGES
            or any(not isinstance(item, dict) or set(item) != {'role', 'content'}
                   or item['role'] not in ('user', 'assistant')
                   or not valid_text(item['content'], MAX_HISTORY_MESSAGE_CHARS) for item in history)
            or sum(len(item['content']) for item in history) > MAX_HISTORY_CHARS):
        raise InputError('invalid_history', '历史消息角色、条数或长度不符合限制。')
    case_id = data.get('case_id')
    token = data.get('report_token')
    if case_id is not None and (not isinstance(case_id, str) or not CASE_ID.fullmatch(case_id)):
        raise InputError('invalid_case', '案件 ID 须为 1 至 64 位字母、数字、下划线或连字符。')
    if token is not None and (not case_id or not isinstance(token, str) or not 1 <= len(token) <= MAX_TOKEN_CHARS):
        raise InputError('invalid_report_token', '报告上下文须与当前案件 ID 一同提交。')
    service = data.get('service_hint')
    if service not in (None, 'review', 'verify', 'consultation'):
        raise InputError('invalid_service_hint', '服务偏好无效。')
    consent = data.get('consent', {})
    if (not isinstance(consent, dict) or set(consent) - {'chat', 'case_context'}
            or any(type(value) is not bool for value in consent.values())):
        raise InputError('invalid_consent', '授权字段须为布尔值。')
    return Turn(message.strip(), history, case_id, token, service,
                consent.get('chat', False), consent.get('case_context', False))


def response(turn, kind, intent, source, reply, model_status='not_used', **details):
    return {'api_version': VERSION, 'type': kind, 'intent': intent, 'source': source,
            'model_status': model_status, 'case_id': turn.case_id, 'reply': reply, **details}


def unavailable(turn, code, intent=None, diagnostic=None):
    details = {'diagnostic': diagnostic} if code == 'invalid_response' and diagnostic in (
        'incomplete_output', 'answer_content_guard', 'answer_validation', 'response_structure',
        'analysis_too_long', 'question_too_long', 'observation_too_long',
        'empty_answer', 'too_many_sources') else {}
    return response(turn, 'unavailable', intent, 'system',
                    '自由法律咨询暂不可用。' + MODEL_MESSAGES[code] + '仍可明确要求执行离线规则审核。',
                    code, **details)


def material_fingerprint(material):
    filename, content, text = material
    descriptor = ('file', filename, hashlib.sha256(content).hexdigest()) if filename else ('text', text)
    return hashlib.sha256(json.dumps(descriptor, ensure_ascii=True).encode('ascii')).hexdigest()


def attachment_keys(files):
    return [(role, filename, hashlib.sha256(content).hexdigest()) for role, filename, content in files]


def report_serializer(key):
    return URLSafeTimedSerializer(key, salt='autoclaim-chat-report-v1', signer_kwargs={'digest_method': hashlib.sha256})


def restore_report(turn, serializer):
    if not turn.report_token:
        return None
    try:
        previous = serializer.loads(turn.report_token, max_age=TOKEN_MAX_AGE)
    except BadData:
        raise InputError('invalid_report_token', '报告上下文已失效。请提交当前材料重新审核。', 409) from None
    if previous['case_id'] != turn.case_id:
        raise InputError('case_mismatch', '报告属于其他案件，请切换到对应案件。', 409)
    return previous


def model_case(report):
    claims = []
    for item in report['claims'][:MAX_CONTEXT_CLAIMS]:
        check = item['fact_check']
        comparisons = check.get('comparisons', [])
        # Show examples of the selected comparison outcome first.
        relevant = [row for row in comparisons if row['status'] == check['status']]
        examples = (relevant or comparisons)[:3]
        claims.append({
            'id': item['id'], 'quote': item['quote'][:160], 'category': item['category'],
            'outcome': item['outcome'], 'risk': item['risk'], 'fact_status': check['status'],
            'source': item['source'],
            'qualifiers': [{'type': entry['type'], 'quote': entry['quote'][:100]} for entry in item['qualifiers'][:3]],
            'claim_value': check.get('claimed_value'), 'unit': check.get('unit'),
            'scope': {key: value[:120] for key, value in item.get('scope', {}).items()
                      if key in ('product_model', 'configuration') and isinstance(value, str)},
            'comparisons': [{'value': row['value'], 'status': row['status']} for row in examples],
            'issues': [{'type': issue['type'], 'reason': issue['reason'][:170], 'action': issue['action'][:170]}
                       for issue in item['issues'][:3]],
            'basis_ids': [entry['id'] for entry in item['legal_bases']],
        })
    return {
        'report_id': report['report_id'], 'assessment': report['assessment'],
        'ai_status': report['ai_status'], 'claims': claims,
        'omitted_claim_count': len(report['claims']) - len(claims),
        'attachment_statuses': [item['status'] for item in report['attachments']],
        'unread_pages': report.get('visual_review', {}).get('unread_pages', []),
    }


def review_reply(turn, intent, settings, material, files, previous, serializer, review, model_status, focus=()):
    if not (material[0] or material[2].strip()):
        text = '请提交当前广告的原文或文件，以及需要一并比对的材料。'
        return response(turn, 'clarification', intent, 'system', text, model_status)
    if intent == 'rereview' and not previous:
        raise InputError('report_context_required', '重审须提交当前案件的上一份报告上下文。', 409)
    keys = attachment_keys(files)
    if previous and Counter(map(tuple, previous['attachments'])) - Counter(keys):
        raise InputError('case_attachments_missing', '追加重审须一并提交报告中的已有附件。', 409)
    if previous:
        intent = 'rereview'
    try:
        review_payload = review(settings, material, files)
    except InputError:
        raise
    except (ValueError, RecursionError) as exc:
        # Existing validation errors carry useful user-facing instructions, such as the OCR requirement.
        if isinstance(exc, (UnicodeError, RecursionError)):
            raise InputError('invalid_review_input', '无法读取审核材料或设置。') from None
        raise InputError('invalid_review_input', str(exc)[:300]) from None
    except (OSError, RuntimeError):
        raise InputError('review_failed', '审核暂未完成。请检查材料后重试。', 503) from None
    report = review_payload['report']
    assessment = report['assessment']
    counts = assessment['outcome_counts']
    risk_count = assessment['claim_count'] - counts['no_issue_found']
    levels = dict.fromkeys(('high', 'medium', 'needs_review'), 0)
    for item in report['claims']:
        if item['outcome'] != 'no_issue_found' and item['risk'] in levels:
            levels[item['risk']] += 1
    if levels['high']:
        priority, action = 'high', '优先暂停这部分宣传并提交法务复核。'
    elif counts['fact_conflict']:
        priority, action = 'fact_conflict', '优先核对同范围冲突数据、原始证明与适用条件。'
    elif counts.get('reference_discrepancy'):
        priority, action = 'reference_discrepancy', '请核对宣传与附件的适用配置、承诺范围和其他限定条件。'
    elif risk_count:
        priority, action = 'needs_review', '补齐对应证据和适用条件，并复核表述。'
    else:
        priority, action = 'manual_review', '当前规则未发现问题，投放前仍需人工复核。'
    snapshot = model_case(report)
    receipt = {'case_id': turn.case_id, 'material_fingerprint': material_fingerprint(material),
               'attachments': keys, 'snapshot': snapshot}
    token = serializer.dumps(receipt)
    while len(token) > MAX_TOKEN_CHARS and snapshot['claims']:
        snapshot['claims'].pop()
        snapshot['omitted_claim_count'] += 1
        token = serializer.dumps(receipt)
    focused_claims = [item for item in report['claims'] if item['category'] in focus]
    focus_summary = {
        'categories': list(focus), 'claim_count': len(focused_claims),
        'risk_count': sum(item['outcome'] != 'no_issue_found' for item in focused_claims),
    } if focus else None
    card = {
        'report_id': report['report_id'],
        'supersedes_report_id': previous['snapshot']['report_id'] if previous else None,
        'claim_count': assessment['claim_count'], 'risk_count': risk_count,
        'outcome_counts': counts, 'risk_counts': levels, 'priority': priority, 'priority_text': action,
        'assessment_outcome': assessment['outcome'], 'ai_status': report['ai_status'], 'focus': focus_summary,
    }
    # UI summary is a decision, not a recital of every evidence-only state.
    urgent_wording = sum(
        item['risk'] == 'high'
        and any(issue.get('type') == 'wording_risk' for issue in item['issues'])
        for item in report['claims']
    )
    if urgent_wording:
        reply = f'审核完成，{urgent_wording} 处高风险表述需优先处理。点击报告查看审核意见。'
    else:
        reply = '审核完成，未发现高优先级的表述修改项。'
    if counts['fact_conflict']:
        reply += f' 另有 {counts["fact_conflict"]} 处同范围数值差异需核对。'
    if counts.get('reference_discrepancy'):
        reply += f' 另外发现 {counts["reference_discrepancy"]} 处与补充材料相关的适用条件或表述差异，详见报告。'
    return response(turn, 'review', intent, 'review_skill', reply, model_status,
                    review=review_payload, report_card=card, report_token=token)


def answer_reply(turn, result, case):
    laws = [{'id': key, **SOURCES[key], 'snapshot_date': LEGAL_SNAPSHOT, 'current_effect_verified': False}
            for key in result['basis_ids']]
    basis_notice = ('下方法源链接仅来自静态目录，现行效力未实时核验；'
                    '模型正文中的法律解释不代表核验结论，其他法律、条号或网址仍需人工核实。' if laws
                    else '本轮未匹配到目录内法源；正文提及的法律及条款均需人工核实。')
    answer = {'observations': result['observations'], 'analysis': result['analysis'],
              'question': result['question'], 'sources': laws, 'legal_boundary': basis_notice + LEGAL_BOUNDARY,
              'report_id': case['report_id'] if case else None}
    reply = '\n'.join(part for part in (result['analysis'], result['question'], answer['legal_boundary']) if part)
    return response(turn, 'answer', result['intent'], 'cloud_model', reply, 'used', answer=answer)


def handle(turn, settings, material, files, key, review):
    serializer = report_serializer(key)
    previous = restore_report(turn, serializer)
    message = turn.message
    if match := INLINE.fullmatch(message):
        if material[0] or material[2].strip():
            raise InputError('invalid_review_input', '请只提交一份广告主材料。')
        material = '', b'', match['text']
        message = message[:match.start('text')].rstrip(' ：:')
    filename, content, text = material
    if filename and text.strip():
        raise InputError('invalid_review_input', '请在正文和文件中选择一份广告主材料。')
    has_material = bool(filename or text.strip())
    if filename and (not valid_text(filename, 255) or not content or Path(filename).suffix.lower() not in
                     ('.txt', '.md', '.pdf', '.jpg', '.jpeg', '.png', '.webp')):
        raise InputError('invalid_review_input', '请选择有效的 TXT、Markdown、PDF、JPEG、PNG 或 WebP 主材料。')
    if not valid_text(text, MAX_TEXT_LENGTH):
        raise InputError('invalid_review_input', '广告文字格式无效或超过 50,000 字。')
    if (has_material or files) and not turn.case_id:
        raise InputError('invalid_case', '请为本轮材料指定当前案件 ID。')
    if NEW_REVIEW.fullmatch(message):
        if previous or not has_material:
            return response(turn, 'clarification', 'new_review', 'system', '请在新对话提交新广告的原文或文件。')
        message = '请审核'
    if previous and has_material and material_fingerprint(material) != previous['material_fingerprint']:
        raise InputError('case_material_mismatch', '主材料已变化。请创建新案件，再提交新广告。', 409)

    if not message or ((has_material or files) and UPLOAD_NOTE.fullmatch(message)):
        if not (has_material or files):
            raise InputError('empty_turn', '请发送问题、审核指令或上传材料。')
        return response(turn, 'clarification', 'clarify', 'system',
                        '已收到材料。希望我做全面审核、重点审查，还是核验产品事实与证据？',
                        received={'material': has_material, 'product_fact_files': sum(role == 'product_facts' for role, _, _ in files),
                                  'evidence_files': sum(role == 'evidence' for role, _, _ in files)})
    for intent, pattern in DIRECT_REQUESTS.items():
        if pattern.fullmatch(message):
            return review_reply(turn, intent, settings, material, files, previous, serializer, review, 'not_used')
    referring_to_report = previous and (REPORT_REF.search(message) or CLAIM_ID.search(message))
    if not referring_to_report:
        if match := FOCUS_COMMAND.fullmatch(message):
            topics = [category for category, pattern in FOCUS_TOPICS.items() if re.search(pattern, match['topics'], re.I)]
            if topics:
                return review_reply(turn, 'review', settings, material, files, previous, serializer, review,
                                    'not_used', topics[:3])
        # A supplied main material is a strong signal. Accept conversational
        # requests such as “帮我看看这段有没有风险” without requiring a fixed
        # prefix, while leaving pure legal questions to the model consultation
        # route. Repeated submissions with an existing report remain re-reviews.
        if has_material and NATURAL_VERIFY.search(message):
            return review_reply(turn, 'verify', settings, material, files, previous, serializer, review, 'not_used')
        if has_material and NATURAL_REVIEW.search(message):
            return review_reply(turn, 'rereview' if previous else 'review', settings, material, files, previous, serializer, review, 'not_used')

    intent = 'report_followup' if referring_to_report else None
    config = chat_model.configuration()
    if not config:
        return unavailable(turn, 'not_configured', intent)
    if not turn.chat_consent:
        return unavailable(turn, 'consent_required', intent)
    if referring_to_report and not turn.case_consent:
        return unavailable(turn, 'case_consent_required', intent)
    case = previous['snapshot'] if turn.case_consent and previous else None
    context = {
        'message': message, 'history': turn.history, 'service_hint': turn.service_hint,
        'main_material_received': has_material, 'supporting_file_count': len(files),
        'has_current_report': previous is not None,
    }
    if case:
        context['case'] = case
    try:
        result = chat_model.infer(config, context)
    except chat_model.ModelFailure as exc:
        return unavailable(turn, str(exc), intent, diagnostic=exc.diagnostic)
    intent = result['intent']
    if referring_to_report and intent in chat_model.ANSWER_INTENTS:
        result = dict(result, intent='report_followup')
        intent = 'report_followup'
    if referring_to_report and intent in chat_model.REVIEW_INTENTS:
        return unavailable(turn, 'invalid_response', 'report_followup')
    if intent in chat_model.REVIEW_INTENTS:
        return review_reply(turn, intent, settings, material, files, previous, serializer, review,
                            'used', result['focus_categories'])
    if intent == 'report_followup' and case is None:
        if previous:
            return unavailable(turn, 'case_consent_required', intent)
        return response(turn, 'clarification', intent, 'system', '请先在本会话选择当前案件的审核报告。', 'used')
    if intent in chat_model.ANSWER_INTENTS:
        return answer_reply(turn, result, case if intent == 'report_followup' else None)
    if intent == 'out_of_scope':
        return response(turn, 'out_of_scope', intent, 'system', '本服务处理中国大陆汽车销售宣传及相关证据问题。', 'used')
    return response(turn, 'clarification', intent, 'system',
                    '请说明要审核或核验哪份材料，或者想咨询哪一个汽车宣传法律问题。', 'used')
