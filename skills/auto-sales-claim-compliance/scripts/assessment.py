"""Compare scoped facts and build one auditable assessment for all report views."""
from __future__ import annotations

import math
import re

from claim_context import ASSIST, DRIVING_DUTY, details, excerpt, normalize
from review import SOURCES, assertion_negated, clause_bounds
from vehicle_scope import Scope, model_ids

SCHEMA_VERSION = '1.0'
MAX_FACTS = 100
MATCH = 'numeric_match_unverified'
BOUND = 'numeric_bound_consistent_unverified'
CONFLICT = 'numeric_conflict_pending_human_review'
MODEL = 'product_scope_mismatch_pending_review'
STANDARD = 'test_standard_mismatch_pending_review'
CONDITIONS = 'condition_scope_mismatch_pending_review'
PRIORITY = (CONFLICT, MATCH, BOUND, CONDITIONS, STANDARD, MODEL)
OUTCOMES = ('fact_conflict', 'reference_discrepancy', 'wording_risk', 'evidence_insufficient', 'no_issue_found')
DEFAULT_ACTION = '核对原文与适用材料，补充对应证明后提交复核。'

WORDING = {
    'absolute_term': ('核对绝对化表达适用例外。确认无法适用时，移除该表达并保留可核实的指标。', ('AD-9-3',)),
    'driving_automation': ('明确获准的功能名称、使用边界和驾驶员义务。', ('MIIT-2025', 'AD-4', 'AD-8')),
    'range_and_performance': ('标明适用工况及车型配置，核对测试报告。', ('AD-8',)),
    'pricing_and_promotion': ('在价格旁列出可核实的适用范围、有效期和影响成交价的附加条件。', ('AD-8', 'AD-4')),
    'charging_performance': ('明确验证过的起止 SOC、温度和充电设施。', ('AD-8',)),
    'safety_guarantee': ('移除绝对安全保证，使用与测试证据一致的指标和适用条件。', ('AD-4', 'AD-28', 'AUCL-9')),
}
UNITS = {'km': '公里', 'CNY': '元', 'min': '分钟', 'level': '级', 'kW': 'kW'}


def validate_facts(payload: dict) -> None:
    entries = payload.get('product_facts', [])
    if not isinstance(entries, list) or len(entries) > MAX_FACTS:
        raise ValueError(f'product_facts 必须是最多 {MAX_FACTS} 条的数组')
    if any(not isinstance(fact, dict) or not isinstance(fact.get('id'), str) for fact in entries):
        raise ValueError('product_facts 每项必须包含字符串 id')


def _scope(value) -> str:
    return re.sub(r'\s+', '', normalize(value)).casefold() if isinstance(value, str) else ''


def _conditions(value) -> set[str]:
    entries = [value] if isinstance(value, str) else value if isinstance(value, list) else []
    if not all(isinstance(entry, str) for entry in entries):
        return set()
    return {normalized for entry in entries for part in re.split(r'[、，,；;]', entry)
            if (normalized := re.sub(r'^(?:该价格|该优惠)?(?:仅限|仅适用(?:于)?|适用于|限于)', '', _scope(part)))}


def _number(value, *, zero=False) -> bool:
    return type(value) in (int, float) and (0 if zero else 1e-9) <= value <= 10**12 and math.isfinite(value)


def _comparison_state(fact: dict, target: dict, expected_model: str | None, qualifiers: list[dict],
                      heading: dict | None = None) -> str:
    attached = fact.get('source') == 'attachment_unverified'
    model = _scope(expected_model)
    if attached and not model:
        # Only the series can be corroborated from an unlabelled cover heading.
        # Never promote this clue to an established same-trim numeric conflict.
        family = (heading or {}).get('document_model')
        fact_model = fact.get('product_model')
        if not family or not isinstance(fact_model, str) or model_ids(fact_model) != frozenset({family}):
            return MODEL
        identity = Scope().advance('车型：' + fact_model)
        brand = (heading or {}).get('document_brand')
        trim = (heading or {}).get('document_trim')
        if brand and identity.brand and brand != identity.brand:
            return MODEL
        if trim and identity.trim and trim != identity.trim:
            return MODEL
        return CONDITIONS
    if _scope(fact.get('product_model')) != model:
        return MODEL
    if target['kind'] == 'range_km' and _scope(fact.get('standard')) != _scope(target.get('standard')):
        return STANDARD
    if any(_scope(fact.get(key)) != _scope(target.get(key)) for key in ('configuration', 'range_type')):
        return CONDITIONS

    kind = target['kind']
    if kind == 'price_yuan':
        expected_price_kind, fact_price_kind = target.get('price_kind'), fact.get('price_kind')
        if expected_price_kind != fact_price_kind:
            # Older manual records store generic price_yuan. A matching number
            # is still a lead for review, but differing price bases cannot establish a conflict.
            if (fact_price_kind or expected_price_kind in ('monthly_payment', 'down_payment')
                    or abs(fact['value'] - target['value']) > 1e-5):
                return CONDITIONS
    if kind == 'charge_minutes':
        for key in ('soc_start', 'soc_end', 'charge_range_km'):
            if fact.get(key) != target.get(key):
                return CONDITIONS
        if not (target.get('soc_start') is not None and target.get('soc_end') is not None
                or target.get('charge_range_km')):
            return CONDITIONS

    if kind == 'charge_power_kw' and _scope(fact.get('power_kind')) != _scope(target.get('power_kind')):
        return CONDITIONS
    claim_conditions = _conditions([q['quote'] for q in qualifiers if q['type'] in (
        'payment', 'trade_in', 'fees', 'period', 'eligibility', 'charging_conditions')])
    # Eligibility often contains a more precise marker such as 贷款 or 置换.
    # Keep the precise marker in the comparison instead of requiring duplicate wording.
    claim_conditions = {item for item in claim_conditions
                        if not any(other != item and other in item for other in claim_conditions)}
    fact_conditions = _conditions(fact.get('conditions'))
    fact_conditions = {item for item in fact_conditions
                       if not any(other != item and other in item for other in fact_conditions)}
    if fact_conditions != claim_conditions:
        return CONDITIONS
    form = target.get('numeric_form')
    if form in ('approximate', 'peak', 'interval'):
        return CONDITIONS
    value, claimed = fact['value'], target['value']
    agrees = {
        'at_least': value >= claimed, 'at_most': value <= claimed,
        'greater_than': value > claimed, 'less_than': value < claimed,
        None: abs(value - claimed) <= 1e-5,
    }[form]
    if not agrees:
        return CONFLICT
    return BOUND if form else MATCH


def check_facts(findings: list[dict], payload: dict, extracted: list[dict] = ()) -> None:
    validate_facts(payload)
    facts = [*payload.get('product_facts', []), *extracted]
    for finding in findings:
        qualifiers = finding.get('qualifiers', [])
        target = finding.get('metric')
        if target is None:
            target, qualifiers = details(payload.get('text', finding['quote']), finding)
        if not target.get('kind') or finding.get('source') == 'qwen_candidate':
            finding['fact_check'] = {'status': 'human_context_review_required', 'fact_ids': []}
            continue
        comparisons = []
        for fact in facts:
            kind = target['kind']
            if fact.get('kind') != kind or not _number(fact.get('value'), zero=kind == 'driving_level'):
                continue
            if kind == 'driving_level' and fact['value'] not in range(6):
                continue
            row = {'id': fact['id'], 'source_id': fact.get('source_id'), 'value': fact['value'],
                   'status': _comparison_state(
                       fact, target, finding.get('scope', payload).get('product_model'),
                       qualifiers, finding.get('scope', {}))}
            if 'source_location' in fact:
                row['source_location'] = fact['source_location']
            comparisons.append(row)
        status = next((state for state in PRIORITY if any(row['status'] == state for row in comparisons)),
                      'no_comparable_fact')
        finding['fact_check'] = {
            'status': status, 'fact_ids': [row['id'] for row in comparisons if row['status'] == status],
            'comparisons': comparisons, 'claimed_value': target['value'], 'unit': target['unit'],
            'warning': '上传或录入的事实未经独立验证；数值匹配仍需核验真实性、条件和证明力。',
        }


def _issue(outcome: str, reason: str, action: str, laws: list[str] | tuple[str, ...]) -> dict:
    return {'type': outcome, 'reason': reason, 'action': action, 'legal_basis_ids': list(laws)}


def _wording_reason(finding: dict) -> str | None:
    category, metric = finding['category'], finding['metric']
    qualifiers = {q['type'] for q in finding['qualifiers']}
    if category in ('absolute_term', 'safety_guarantee'):
        return finding['reason']
    if category == 'driving_automation' and finding['risk'] == 'high':
        return ('同一宣传语境出现驾驶辅助限定与可能使消费者误解功能边界的表述。'
                if 'driving_assistance' in qualifiers else finding['reason'])
    if category == 'range_and_performance' and not metric.get('standard'):
        return '续航数值未关联清楚的测试工况，消费者难以比较。'
    if category == 'pricing_and_promotion' and (
        metric.get('price_kind') in (
            'starting_price', 'net_price', 'promotion_price', 'monthly_payment', 'down_payment'
        ) or re.search(r'仅需|只要|低至', finding['quote'])
    ):
        # The price parser may leave 'price_kind' unset for "仅需 19.9 万元".
        # A clear acquisition price still needs its payment/eligibility basis.
        if not qualifiers.intersection({'payment', 'trade_in', 'period', 'eligibility', 'fees'}):
            return '宣传价款未关联可定位的适用条件，最终应付金额或取得优惠的门槛待核对。'
    if (category == 'charging_performance' and metric.get('kind') == 'charge_minutes'
            and (metric.get('soc_start') is None or metric.get('soc_end') is None)):
        # "5 minutes gives 200 km" is a charge gain, not a SOC interval.
        # Do not silently treat distance as proof of a comparable SOC test.
        return '充电时间未关联完整的起止 SOC 区间；即使标出补能里程，也须核对测试工况。'
    return None


def assess(finding: dict, payload: dict, attachments: dict) -> None:
    """Attach issues, source-by-source relationships, and an actionable outcome."""
    fact = finding['fact_check']
    category = finding['category']
    manual = payload.get('evidence', [])
    docs = {doc['id']: doc for doc in [*manual, *attachments['attachments']]}
    matched_manual = [
        record for record in manual
        if isinstance(record.get('claim_quote'), str) and record['claim_quote'].strip() == finding['quote']
        and (not record.get('product_model') or _scope(record['product_model']) == _scope(finding.get('scope', payload).get('product_model')))
    ]
    relations = [
        {'source_id': record['id'], 'status': 'submitted_unverified', 'basis': 'registered_quote'}
        for record in matched_manual
    ]
    for row in fact.get('comparisons', []):
        source = docs.get(row['source_id']) if isinstance(row['source_id'], str) else None
        relation = {'fact_id': row['id'], 'source_id': row['source_id'], 'status': row['status'],
                    'value': row['value'], 'unit': fact['unit'], 'basis': 'fact_comparison'}
        if 'source_location' in row:
            relation['source_location'] = row['source_location']
        if source and 'filename' in source:
            relation['filename'] = source['filename']
        relations.append(relation)
    finding['submitted_evidence'] = [
        {'id': record['id'], 'type': record.get('type', 'unspecified'), 'status': 'submitted_unverified'}
        for record in matched_manual
    ]

    ids = [law['id'] for law in finding['legal_bases']]
    if (category not in ('market_ranking', 'comparative_performance')
            and not any(q['type'] == 'citation' for q in finding['qualifiers'])):
        ids = [law for law in ids if law != 'AD-11']
    issues = []
    if fact['status'] == CONFLICT:
        values = '、'.join(dict.fromkeys(f'{row["value"]:g}' for row in fact['comparisons'] if row['status'] == CONFLICT))
        unit = UNITS[fact['unit']]
        reason = f'宣传数值 {fact["claimed_value"]:g} {unit}与登记或提取的可比数值 {values} {unit}存在差异。'
        laws = ('AD-8', 'AD-28', 'AUCL-9')
        ids.extend(laws)
        issues.append(_issue('fact_conflict', reason, '核对原始记录及适用范围，确认后修正宣传或更正登记事实。', laws))
    wording = None if finding['source'] == 'qwen_candidate' else _wording_reason(finding)
    if wording:
        action, laws = WORDING[category]
        issues.append(_issue('wording_risk', wording, action, laws))
        ids.extend(laws)
    if not wording or category != 'absolute_term':
        if fact['status'] == MATCH:
            reason = '识别到数值一致的材料，仍需人工核对出处、有效性及证明范围。'
        elif fact['status'] == BOUND:
            reason = '识别到可满足宣传数值门槛的材料，仍需核对出处、有效性及证明范围。'
        elif matched_manual:
            reason = '已登记与原文匹配的证据，内容和证明力还需核验。'
        elif attachments['attachments'] or payload.get('product_facts') or manual:
            reason = '已有提交材料，仍需核对是否存在适用范围一致且可验证的证明。'
        else:
            reason = '尚未提交可核验的事实或证明材料。'
        if finding['source'] == 'qwen_candidate':
            reason = finding['reason'] + reason
        issues.append(_issue('evidence_insufficient', reason, DEFAULT_ACTION, list(dict.fromkeys(ids))))
    finding.update(
        outcome=issues[0]['type'], issues=issues, evidence_relations=relations,
        legal_bases=[dict(id=law, **SOURCES[law]) for law in dict.fromkeys(ids)],
    )


def make_claims(text: str, findings: list[dict]) -> tuple[list[dict], dict]:
    # Older clients projected additional kilometres during charging as a range
    # finding. In the structured view that field belongs to the charging claim.
    charging = [finding for finding in findings if finding['category'] == 'charging_performance']
    covered = {}
    claims = []
    for finding in findings:
        start, end = finding['span']['start'], finding['span']['end']
        parent = next((item for item in charging if item['span']['start'] <= start < end <= item['span']['end']), None)
        if parent and finding['category'] == 'range_and_performance' and re.search(r'(?:增加|新增|补充|补能)', parent['quote']):
            covered[finding['id']] = parent
            continue
        claims.append({**finding, 'finding_id': finding['id']})
    for match in ASSIST.finditer(normalize(text)):
        start, end = match.span()
        left, right = clause_bounds(text, start, end)
        if assertion_negated(text[left:right], text[start:end], start - left):
            continue
        if not re.match(r'(?:提供|搭载|支持|具备|配备|属于|仅为|仅支持|只支持|L\s*[012])', match[0], re.I):
            continue
        duty = DRIVING_DUTY.search(normalize(text), end, right)
        if not duty or any(item['category'] == 'driving_automation'
                           and any(q['type'] == 'driving_assistance' and q['span']['start'] == start for q in item['qualifiers'])
                           for item in findings):
            continue
        claims.append({
            'finding_id': None, 'category': 'driving_automation', 'quote': text[start:end], 'span': {'start': start, 'end': end},
            'source': 'rule', 'outcome': 'no_issue_found', 'risk': 'no_rule_hit', 'issues': [],
            'metric': {}, 'qualifiers': [excerpt(text, duty.start(), duty.end(), 'driver_duty')],
            'reason': '已定位辅助驾驶名称与驾驶员义务，当前适用规则未发现表述问题。',
            'legal_bases': [], 'evidence_relations': [], 'submitted_evidence': [], 'requested_evidence': [],
            'fact_check': {'status': 'human_context_review_required', 'fact_ids': []},
        })
    claims.sort(key=lambda item: (item['span']['start'], item['span']['end'], item['category']))
    finding_ids = {}
    counts = dict.fromkeys(OUTCOMES, 0)
    for offset, claim in enumerate(claims, 1):
        claim['id'] = f'C-{offset:03d}'
        finding_ids[claim['finding_id']] = claim['id']
        counts[claim['outcome']] += 1
    for finding in findings:
        finding['claim_id'] = finding_ids[covered.get(finding['id'], finding)['id']]
    return claims, {'claim_count': len(claims), 'outcome_counts': counts,
                    'outcome': next((outcome for outcome in OUTCOMES if counts[outcome]), 'no_issue_found')}
