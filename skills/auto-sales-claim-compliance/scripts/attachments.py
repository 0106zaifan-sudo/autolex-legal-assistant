"""Local extraction of product facts from optional supporting documents."""
from __future__ import annotations

import csv
import hashlib
import io
import json
import math
import re
from pathlib import Path, PureWindowsPath

from claim_context import (
    ASSIST, CHARGE_POWER, PRICE_PREFIX, RANGE_VALUE, charging_spans,
    details, normalize,
)
from review import assertion_negated
from vehicle_scope import Scope

MAX_ATTACHMENT_BYTES = 4 * 1024 * 1024
MAX_ATTACHMENTS = 6
MAX_PAGES = 25
MAX_DOCUMENT_CHARS = 100_000
MAX_AUTO_FACTS = 100
FACT_KINDS = {'range_km', 'price_yuan', 'charge_minutes', 'charge_power_kw', 'driving_level'}
SCOPE_FIELDS = ('product_model', 'configuration', 'standard', 'range_type',
                'price_kind', 'power_kind', 'conditions', 'soc_start', 'soc_end', 'charge_range_km')
FIELDS = {
    '车型': 'product_model', '适用车型': 'product_model', '产品型号': 'product_model', '产品车型': 'product_model',
    '配置': 'configuration', '车型配置': 'configuration',
    '工况': 'standard', '测试工况': 'standard', '测试标准': 'standard',
    '适用条件': 'conditions', '测试条件': 'conditions', '优惠条件': 'conditions',
}
FIELD_PATTERN = re.compile(r'^\s*(?:[|*#>-]+\s*)?(' + '|'.join(FIELDS) + r')\s*[:：]\s*([^；;|，,。]+)')
UNRELIABLE_LINE = re.compile(r'待验证|待核实|试验目标|测试目标|目标值|预计|未实测|示例值|宣传语|对标车型|竞品车型|不能保证')
LEVEL = re.compile(r"(?<![A-Za-z0-9])L([0-5])(?![\d.])", re.I)
LEVEL_RECORD = re.compile(r"^\s*(?:驾驶自动化等级|自动化等级|驾驶辅助等级)\s*[:：]\s*(L[0-5])(?!\d)", re.I)


def canonical_filename(filename: str) -> str:
    return PureWindowsPath(filename).name


def _pages(content: bytes, suffix: str) -> list[tuple[int | None, str]]:
    if suffix in ('.txt', '.md', '.csv', '.json'):
        return [(None, content.decode('utf-8-sig'))]
    if suffix == '.pdf':
        import pymupdf
        with pymupdf.open(stream=content, filetype='pdf') as document:
            if document.needs_pass:
                raise ValueError('加密 PDF 需先解除密码。')
            if len(document) > MAX_PAGES:
                raise ValueError(f'PDF 最多支持 {MAX_PAGES} 页，请分拆后重试。')
            extracted = []
            chars = 0
            for page in document:
                source = page.get_text(sort=True)
                chars += len(source)
                if chars > MAX_DOCUMENT_CHARS:
                    raise ValueError('附件文字超出处理上限，请分拆后重试。')
                extracted.append((page.number + 1, source))
            return extracted
    raise ValueError('支持 UTF-8 TXT、Markdown、CSV、JSON 和带文字层的 PDF。图片、扫描件和其他格式请提供可复制的文字。')


def _record(row: dict, location: dict) -> dict | None:
    kind, value = row.get('kind'), row.get('value')
    if not isinstance(kind, str) or kind not in FACT_KINDS or type(value) not in (int, float, str):
        return None
    try:
        number = float(value)
    except (ValueError, OverflowError):
        return None
    if not math.isfinite(number) or not (0 <= number <= 10**12):
        return None
    if (kind == 'driving_level' and number not in range(6)) or (kind != 'driving_level' and number == 0):
        return None
    result = {'kind': kind, 'value': number, 'source_location': location}
    for key in SCOPE_FIELDS:
        entry = row.get(key)
        if entry is None or entry == '':
            continue
        if key in ('soc_start', 'soc_end', 'charge_range_km'):
            try:
                if type(entry) not in (int, float, str):
                    return None
                entry = float(entry)
            except (ValueError, OverflowError):
                return None
            if not math.isfinite(entry) or (key.startswith('soc_') and
                                             (not entry.is_integer() or not 0 <= entry <= 100)):
                return None
            if key == 'charge_range_km' and not 0 < entry <= 10**12:
                return None
        elif not isinstance(entry, str) or len(entry) > 150:
            return None
        result[key] = entry
    if ('soc_start' in result and 'soc_end' in result
            and result['soc_start'] >= result['soc_end']):
        return None
    return result


def _table(text: str, suffix: str):
    if suffix == '.json':
        entries = json.loads(text)
        if isinstance(entries, dict):
            entries = entries.get('product_facts')
        if not isinstance(entries, list):
            raise ValueError('JSON 需为事实数组或含 product_facts 数组的对象。')
        for index, row in enumerate(entries, 1):
            yield row, {'row': index}
    else:
        try:
            reader = csv.DictReader(io.StringIO(text, newline=''), strict=True)
            if not reader.fieldnames or not {'kind', 'value'}.issubset(reader.fieldnames):
                raise ValueError('CSV 需包含 kind、value 两列。')
            if len(reader.fieldnames) != len(set(reader.fieldnames)):
                raise ValueError('CSV 列名应唯一。')
            for row in reader:
                yield row if None not in row else None, {'line': reader.line_num}
        except csv.Error as exc:
            raise ValueError('CSV 列分隔或引号格式有误。') from exc


def _prose(page: int | None, text: str, previous_scope: dict):
    scope = previous_scope.copy()
    previous_scope.clear()
    if not text.strip():
        return
    section = Scope()
    if scope.get('product_model'):
        section = section.advance('车型：' + scope['product_model'])
    if scope.get('configuration'):
        section = section.advance('配置：' + scope['configuration'])
    location = {'page': page} if page else {}
    raw_lines = text.splitlines()
    for index, line in enumerate(raw_lines, 1):
        current = section.advance(line.strip())
        if current.models != section.models or current.brand != section.brand:
            scope.clear()
        elif current.trim != section.trim:
            scope = {key: scope[key] for key in ('product_model',) if key in scope}
            scope['configuration'] = current.trim
        section = current
        compact = normalize(line)
        joined_quote = None
        # Native PDF tables may put a mileage label and its value in
        # adjacent text blocks/lines. Join only a numeric distance line,
        # without crossing into a different category or configuration.
        if "续航" in compact and not RANGE_VALUE.search(compact) and re.search(r"续航\s*$", compact):
            for following in raw_lines[index:index+3]:
                if not following.strip():
                    continue
                if re.fullmatch(r"\s*\d{2,4}\s*(?:公里|km)\s*", following, re.I):
                    joined_quote = line.strip() + "\n" + following.strip()
                    line = line.rstrip() + " " + following.strip()
                    compact = normalize(line)
                break
        if match := FIELD_PATTERN.search(compact):
            key = FIELDS[match[1]]
            if key == 'product_model':
                scope.clear()
            elif key == 'configuration':
                scope = {key: scope[key] for key in ('product_model',) if key in scope}
            if key != 'product_model' or len(section.models) == 1:
                scope[key] = line[match.start(2):match.end(2)].strip().strip('* ').strip()
        if not compact.strip() or UNRELIABLE_LINE.search(compact):
            continue
        spans = [(category, m.start(), m.end()) for category, pattern in (
            ('range_and_performance', RANGE_VALUE), ('pricing_and_promotion', PRICE_PREFIX),
            ('charging_performance', CHARGE_POWER)
        ) for m in pattern.finditer(compact)]
        spans.extend(('charging_performance', start, end) for start, end in charging_spans(compact))
        # Mixed press material often repeats a range as charge gain. Only
        # retain explicit test claims; do not turn that gain into a full range.
        accepted = []
        for category, start, end in sorted(set(spans), key=lambda item: (item[0], item[1], -item[2])):
            if any(kind == category and lo <= start < end <= hi for kind, lo, hi in accepted):
                continue
            quote = line[start:end]
            if assertion_negated(compact, compact[start:end], start):
                continue
            if category == 'range_and_performance' and any(
                kind == 'charging_performance' and a <= start < b for kind, a, b in spans
            ):
                continue
            metric, qualifiers = details(line, {'span': {'start': start, 'end': end}, 'category': category, 'quote': quote})
            if metric.get('numeric_form'):
                continue
            scoped = dict(scope)
            if category != 'range_and_performance':
                scoped.pop('standard', None)
            conditions = [item['quote'] for item in qualifiers if item['type'] in
                          ('payment', 'trade_in', 'fees', 'period', 'eligibility', 'charging_conditions')]
            if conditions:
                scoped['conditions'] = '、'.join(conditions)
            accepted.append((category, start, end))
            yield scoped | {key: val for key, val in metric.items() if val is not None}, {
                **location, 'line': index, 'span': {'start': start, 'end': end},
                'quote': joined_quote or quote}
        level = LEVEL_RECORD.search(compact) or (LEVEL.search(compact) if ASSIST.search(compact) else None)
        if level and not assertion_negated(compact, level[0], level.start()):
            yield scope | {'kind': 'driving_level', 'value': level[1].upper().removeprefix('L')}, {
                **location, 'line': index, 'span': {'start': 0, 'end': min(len(line), 150)}, 'quote': line[:150]
            }

    previous_scope.update(scope)


def _attachment(content: bytes, filename: str, role: str, source_id: str, remaining: int) -> tuple[dict, list[dict]]:
    attachment = {'id': source_id, 'filename': canonical_filename(filename), 'role': role,
                  'content_sha256': hashlib.sha256(content).hexdigest(),
                  'unread_pages': [], 'warnings': []}
    suffix = Path(filename).suffix.lower()
    warnings = attachment['warnings']
    extracted = []
    try:
        pages = _pages(content, suffix)
        if sum(len(text) for _, text in pages) > MAX_DOCUMENT_CHARS:
            raise ValueError('附件文字超出处理上限，请分拆后重试。')
        attachment['unread_pages'] = [page for page, text in pages if page and not text.strip()]
        if attachment['unread_pages']:
            listed = '、'.join(map(str, attachment['unread_pages']))
            warnings.append(f'第 {listed} 页没有可提取文字。扫描页及页内图片未执行 OCR。')
        if suffix == '.pdf' and any(text.strip() for _, text in pages):
            warnings.append('仅处理 PDF 文字层。请核对图像、复杂表格和跨页配置。')
        scope = {}
        for page, text in pages:
            rows = _table(text, suffix) if suffix in ('.json', '.csv') else _prose(page, text, scope)
            seen = set()
            invalid = 0
            for row, location in rows:
                fact = _record(row, location) if isinstance(row, dict) else None
                if fact is None:
                    invalid += 1
                    continue
                key = tuple(fact.get(field) for field in ('kind', 'value', *SCOPE_FIELDS))
                if key in seen:
                    continue
                seen.add(key)
                if len(extracted) >= remaining:
                    warnings.append('本次提取事实已达上限，后续记录需人工核验。')
                    break
                extracted.append(fact)
            if invalid:
                warnings.append(f'有 {invalid} 条记录缺少有效的类型、数值或范围，需人工核验。')
        has_text = any(text.strip() for _, text in pages)
        if not extracted and has_text:
            warnings.append('未识别到支持的事实字段，请核对附件或人工登记。')
        if not has_text and not warnings:
            warnings.append('附件没有可提取文字。')
        status = ('partial' if attachment['unread_pages'] else 'extracted') if extracted else (
            'no_facts_extracted' if has_text else 'no_text')
    except UnicodeError:
        status = 'unreadable'
        warnings.append('需要 UTF-8 编码。')
    except (ValueError, RecursionError, RuntimeError) as exc:
        status = 'unreadable'
        detail = str(exc) if isinstance(exc, ValueError) and not isinstance(exc, json.JSONDecodeError) else '文件无法解析。'
        warnings.append(detail)
    if status == 'unreadable':
        extracted.clear()
    attachment.update(status=status, extracted_fact_count=len(extracted))
    return attachment, extracted


def ingest_attachments(files: list[tuple[str, str, bytes]], payload: dict) -> dict:
    """Keep manual records intact and assign collision-free request-local IDs."""
    if len(files) > MAX_ATTACHMENTS:
        raise ValueError(f'事实和证明附件合计最多 {MAX_ATTACHMENTS} 份。')
    manual_facts = payload.get('product_facts', [])
    evidence = payload.get('evidence', [])
    reserved = {row['id'] for row in [*manual_facts, *evidence]}
    reserved.update(row['source_id'] for row in manual_facts if isinstance(row.get('source_id'), str))
    documents, extracted = [], []
    next_id = {'DOC': 0, 'FACT': 0}

    def new_id(kind: str) -> str:
        while True:
            next_id[kind] += 1
            key = f'AUTO-{kind}-{next_id[kind]:03d}'
            if key not in reserved:
                reserved.add(key)
                return key

    for role, filename, content in files:
        if not filename or len(filename) > 255 or not content or len(content) > MAX_ATTACHMENT_BYTES:
            raise ValueError('每份事实或证明附件须有文件名，大小为 1 字节至 4 MiB。')
        if role not in ('product_facts', 'evidence'):
            raise ValueError('附件用途无效。')
        document, rows = _attachment(content, filename, role, new_id('DOC'), MAX_AUTO_FACTS - len(extracted))
        documents.append(document)
        for row in rows:
            extracted.append(dict(row, id=new_id('FACT'), source_id=document['id'],
                                  source='attachment_unverified', attachment_role=role))
    return {'attachments': documents, 'extracted_facts': extracted}
