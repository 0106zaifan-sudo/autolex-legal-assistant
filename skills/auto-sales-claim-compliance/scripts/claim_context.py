"""Source-grounded claim metrics and qualifications for the shared review pipeline."""
from __future__ import annotations

import re
from decimal import Decimal

from review import clause_bounds

# Character-for-character normalization keeps offsets anchored to the input.
_WIDE = str.maketrans({chr(code): chr(code - 0xFEE0) for code in range(0xFF01, 0xFF5F)})
NUMBER = r"(?:\d{1,3}(?:,\d{3}){1,4}|\d{1,15})(?:\.\d{1,6})?"
KM = rf"(?P<distance>{NUMBER}|[零〇一二两三四五六七八九十百千]+)\s*(?:公里|千米|km)"
RANGE_STANDARD = r"(?<![A-Z])(?:CLTC|WLTC|NEDC|WLTP|EPA)(?![A-Z])"
AMOUNT = rf"(?P<amount>{NUMBER})[ \t]*(?P<currency>万元|万(?![千百])|元)"
PRICE_LABEL = r"整车价|车价|起售价|厂家指导价|厂商指导价|建议零售价|指导价|售价|到手价|裸车价|落地价|购车价|优惠价|限时价|活动价|特惠价|低至|首付|月供|只要|仅需"
PRICE_PREFIX = re.compile(rf"(?:{PRICE_LABEL})[ ：:=　]*(?:(?:低至|最低|仅需|只要|为)\s*)?{AMOUNT}", re.I)
PRICE_SUFFIX = re.compile(rf"(?<![\d.,]){AMOUNT}[ \t]*(?:起售|起价|起(?!步))", re.I)
RANGE_VALUE = re.compile(
    rf"(?:(?:{RANGE_STANDARD}\s*)?(?:综合|纯电|实际|实测|满电)\s*|{RANGE_STANDARD}\s*)?续航"
    rf"(?:里程)?[ \t]*(?:[：:]\s*|(?:最高|可达|高达|长达|大约|约|为|达|可跑|突破|超过|不少于|至少|低于|不超过)[ \t]*)*"
    rf"(?:{NUMBER}[ \t]*(?:至|到|[-–—~～])[ \t]*)?{KM}",
    re.I,
)
# SOC prefixes/suffixes may occur beside the endpoints. A bare percentage interval
# needs charging vocabulary or a direct charging construction to be comparable.
SOC = re.compile(
    r"(?<![\d.])(?:从|由)?[ \t]*(?P<start>\d{1,3})\s*%\s*(?:(?:充电)?(?:到|至|升至|充至|充到|补至|补到)|[-–—~～])\s*(?P<end>\d{1,3})\s*%",
    re.I,
)
SOC_END = re.compile(r"(?:充至|充到|充电至|充电到|补到|补至)\s*(\d{1,3})\s*%")
TIME_NUMBER = r"(?<![\d.])(?:\d{1,3}(?:\.\d{1,3})?|半|[零〇一二两三四五六七八九十百]+)"
TIME_UNIT = r"分钟|小时|min\b|[分h](?![钟期优惠档次贝割a-z])"
DURATION = rf"(?P<duration>{TIME_NUMBER})\s*(?P<time_unit>{TIME_UNIT})"
TIME_VALUE = rf"{TIME_NUMBER}\s*(?:{TIME_UNIT})"
TIME = re.compile(DURATION, re.I)
CHARGE_WORD = re.compile(r"充电|快充|闪充|充[至到]|补[至到电]|补能|SOC|电量", re.I)
CHARGE_TIME = re.compile(
    rf"(?:充电|快充|闪充|补电|补能)(?:[ ：:]|仅需|只需|耗时|用时|最快|约|可|需)*{TIME_VALUE}"
    rf"|{TIME_VALUE}\s*(?:即可|就能|可)?\s*(?:充至|充到|充好|充饱|补至|补到|充电|快充|闪充|补电|补能)",
    re.I,
)
CHARGE_POWER = re.compile(
    rf"(?:快充|充电|补能)(?:功率|峰值功率)[ \t：:]*(?:(?:峰值|约|最高|可达|达到|为|达)\s*)*"
    rf"(?P<power>{NUMBER})[ \t]*kW(?!h)", re.I,
)
ASSIST = re.compile(
    r"(?:(?:仅为|仅支持|只支持|属于|提供|搭载|支持|具备|配备)[ \t]*)?"
    r"(?:L\s*[012]\s*(?:级)?\s*)?(?:组\s*合\s*)?(?:辅\s*助\s*驾\s*驶|驾\s*驶\s*辅\s*助|(?:高速|城区|城市)?领航辅助(?:驾驶)?)",
    re.I,
)
DRIVING_DUTY = re.compile(r"驾驶[员人](?:必须|仍须|仍需|须|需|应)[^。！？；;\n，,]{2,36}")
IMPLICIT_DRIVING = re.compile(
    r"(?:全程)?无人值守|(?:可(?:以)?|能够|放心)?闭眼(?:休息|开车|行驶)?|"
    r"(?:可(?:以)?|能够|放心)睡觉|无需[全程持续 ]{0,4}监(?!测)|不用[再一直 ]{0,4}盯(?:着)?路|"
    r"(?:把|将)?方向盘(?:完全|全权|都)?交给(?:车辆|汽车|系统|车机)",
)
PRICE_TERMS = {
    'payment': re.compile(r"(?:贷款|按揭|分期|指定金融方案|全款|现金)(?:购车|支付|客户|方案|办理)?"),
    'trade_in': re.compile(r"(?:置换|报废|以旧换新)(?:旧车|补贴|客户|购车)?"),
    'fees': re.compile(r"(?:另(?:需|收|付|计)|需另付|未含|不含|含)[^。！？；;\n，,]{0,12}(?:服务费|手续费|保险|税|上牌费)"),
    'period': re.compile(r"(?:截至|截止|有效期至|活动日期|仅限)[ ：:]*(?:(?:\d{4}年)?\d{1,2}月\d{1,2}(?:日|号)?|\d{4}[-/]\d{1,2}[-/]\d{1,2})"),
    'eligibility': re.compile(r"(?:仅限|仅适用|适用于|仅对|必须|须|限)[^。！？；;\n，,]{1,28}"),
}
PRICE_CONTINUATION = re.compile(
    r"^[ \t\n。；;，,（(*＊]*"
    r"(?:该(?:价格|售价|优惠)|此(?:价|优惠)|以上价格|活动(?:规则|期限)|"
    r"(?:仅限|限|须|需)(?:[\d]|置换|贷款|按揭|分期|全款|报废|以旧换新|当地|指定|首批)|"
    r"截至|截止|有效期|另(?:需|收|付|计)|未含|不含|(?:仅适用|适用于)|"
    r"(?:[^。！？；;\n，,]{0,14})(?:客户|用户)适用)"
)
CITATION = re.compile(r"(?:据|援引|来源[：:]|数据来自|根据).{0,25}(?:统计|报告|研究|调查|公布|监测|测试)")
SCOPE_LABEL = re.compile(r"^[ \t]*(?:[|*#>-]+[ \t]*)?(车型配置|适用车型|产品型号|产品车型|车型|配置)\s*[:：]\s*([^；;|，,。\n]{1,150})", re.M)
CHARGING_CONDITIONS = re.compile(
    r"(?:环境温度[：:为]?\s*|在\s*)?-?\d{1,2}\s*(?:℃|°C|摄氏度)(?:环境(?:下)?)?"
    r"|(?:充电桩功率[：:为]?\s*)?\d{1,4}\s*kw(?:\s*(?:直流)?(?:充电)?桩)?",
    re.I,
)

_DIGITS = dict(zip("零一二三四五六七八九", range(10))) | {'〇': 0, '两': 2}
_MAGNITUDES = {'十': 10, '百': 100, '千': 1000}


def normalize(text: str) -> str:
    return text.translate(_WIDE)


def number(text: str) -> float:
    if text == '半':
        return 0.5
    if text[0].isdecimal():
        return float(Decimal(text.replace(',', '')))
    total, digit = 0, None
    for symbol in text:
        if symbol in _MAGNITUDES:
            total += (1 if digit is None else digit) * _MAGNITUDES[symbol]
            digit = None
        else:
            digit = _DIGITS[symbol]
    return float(total + (digit or 0))


def excerpt(text: str, start: int, end: int, kind: str) -> dict:
    return {'type': kind, 'quote': text[start:end], 'span': {'start': start, 'end': end}}


def nearby_text(text: str, start: int, end: int) -> tuple[int, int]:
    # Blank lines and page boundaries separate independent advertising blocks.
    left = max(text.rfind('\n\n', 0, start), text.rfind('\f', 0, start))
    right = min((index for sep in ('\n\n', '\f') if (index := text.find(sep, end)) >= 0), default=len(text))
    return max(start - 110, left + 1, 0), min(end + 110, right)


def valid_interval(match: re.Match) -> bool:
    return 0 <= int(match['start']) < int(match['end']) <= 100


def charging_spans(text: str):
    for soc in SOC.finditer(text):
        if not valid_interval(soc):
            continue
        start, end = soc.span()
        left, right = clause_bounds(text, start, end)
        # At most one adjacent clause via an explicit charging/SOC reference,
        # or a tightly adjacent duration after a line break.
        following = re.match(
            rf"[ \t]*(?:的?SOC)?[ \t,;]*"
            rf"(?:(?:[。;\n][ \t]*)?(?:在(?:这(?:一|个)|该)(?:充电|SOC)区间|该(?:过程|区间)|充电)[, \t]*)?"
            rf"(?:\n[ \t]*)?(?P<marker>最快(?:仅需|只需)?|仅需|只需|用时|耗时|约|需)?\s*{DURATION}",
            text[end:end+70], re.I,
        )
        if following:
            prefix = text[max(left, start - 26):start]
            core = text[start:end+following.end()]
            has_charge_cue = CHARGE_WORD.search(prefix + core)
            standalone = (not prefix.strip(' \t:(（') and following['marker'] in
                          ('仅需', '只需', '用时', '耗时', '最快'))
            if has_charge_cue or standalone:
                prefix_cue = next(iter(CHARGE_WORD.finditer(prefix)), None)
                if prefix_cue:
                    start = max(left, soc.start() - 26) + prefix_cue.start()
                yield start, end + following.end()
        elif CHARGE_WORD.search(text[left:right]):
            before = re.search(rf"{TIME_VALUE}[ \t]*(?:即可|可|从|由|把(?:电量)?|充电)*[ \t]*$", text[left:start], re.I)
            if before:
                yield left + before.start(), end

    for match in CHARGE_TIME.finditer(text):
        start, end = match.span()
        _, right = clause_bounds(text, start, end)
        after = re.match(rf"\s*(?:[，,]\s*)?(?:(?:新增|增加|补充|增加了|可增加)?续航(?:达|为)?|可跑|能跑|可行驶|跑|补能)\s*{KM}",
                         text[end:min(right, end + 30)], re.I)
        endpoint = re.match(r"\s*(?:(?:充至|充到|至|到))?\s*(\d{1,3})\s*%", text[end:min(right, end + 26)])
        if endpoint and int(endpoint[1]) > 100:
            continue
        if after:
            end += after.end()
        elif endpoint:
            end += endpoint.end()
        # Leave subspans inside a valid SOC interval to merge precedence.
        if not SOC.search(text[start:end]) or any(valid_interval(m) for m in SOC.finditer(text[start:end])):
            yield start, end


def metric(category: str, quote: str) -> dict:
    text = normalize(quote)
    if category == 'range_and_performance':
        matched = re.search(KM, text, re.I)
        if matched:
            prefix = text[:matched.start()]
            interval = re.search(rf"({NUMBER})[ \t]*(?:至|到|[-–—~～])[ \t]*$", prefix)
            comparison = next((mode for cue, mode in (
                ('不超过|最多', 'at_most'), ('不少于|至少', 'at_least'), ('超过|突破', 'greater_than'),
                ('低于', 'less_than'), ('大约|约', 'approximate'), ('最高|可达|高达|长达', 'peak'),
            ) if re.search(cue, prefix)), None)
            value = number(matched['distance'])
            result = {'kind': 'range_km', 'value': value, 'unit': 'km'}
            if interval:
                result.update(numeric_form='interval', value=number(interval[1]), upper_value=value)
            elif comparison:
                result['numeric_form'] = comparison
            return result
    if category == 'pricing_and_promotion':
        matched = re.search(AMOUNT, text, re.I)
        if matched:
            price_kind = next((kind for pattern, kind in (
                ('首付', 'down_payment'), ('月供', 'monthly_payment'), ('指导价|建议零售价', 'list_price'),
                ('落地价', 'on_road'), ('到手价', 'net_price'), ('裸车价', 'vehicle_price'),
                ('起售|起价|低至|起$', 'starting_price'), ('优惠价|活动价|限时价|特惠价', 'promotion_price'),
            ) if re.search(pattern, text)), None)
            amount = Decimal(matched['amount'].replace(',', ''))
            value = amount if matched['currency'] == '元' else amount * 10000
            return {'kind': 'price_yuan', 'value': float(value), 'unit': 'CNY', 'price_kind': price_kind}
    if category == 'charging_performance':
        elapsed = TIME.search(text)
        if elapsed:
            value = number(elapsed['duration'])
            if elapsed['time_unit'].lower() in ('小时', 'h'):
                value *= 60
            interval = next((item for item in SOC.finditer(text) if valid_interval(item)), None)
            end_soc = SOC_END.search(text)
            trailing_soc = re.match(r"\s*(?:充电)?(?:至|到)\s*(\d{1,3})\s*%", text[elapsed.end():])
            if not end_soc and trailing_soc and int(trailing_soc[1]) <= 100:
                end_soc = trailing_soc
            distance = re.search(KM, text, re.I)
            return {'kind': 'charge_minutes', 'value': float(value), 'unit': 'min',
                    'soc_start': int(interval['start']) if interval else None,
                    'soc_end': int(interval['end']) if interval else int(end_soc[1]) if end_soc else None,
                    'charge_range_km': number(distance['distance']) if distance else None}
        power = CHARGE_POWER.search(text)
        if power:
            return {'kind': 'charge_power_kw', 'value': number(power['power']), 'unit': 'kW',
                    'power_kind': 'peak' if '峰值' in power[0] or '最高' in power[0] else None}
    return {}


def details(text: str, finding: dict) -> tuple[dict, list[dict]]:
    """Read scope only from the claim and bounded, explicitly related text."""
    start, end = finding['span']['start'], finding['span']['end']
    category = finding['category']
    source = normalize(text)
    left, right = clause_bounds(source, start, end)
    near_left, near_right = nearby_text(source, start, end)
    start_local = max((source.rfind(mark, left, start) for mark in '，,'), default=-1)
    start_local = max(left, start_local + 1)
    data = metric(category, finding['quote'])
    qualifiers = []
    if category == 'range_and_performance':
        standard = re.search(RANGE_STANDARD, source[start:end], re.I)
        if standard:
            qualifiers.append(excerpt(text, start + standard.start(), start + standard.end(), 'test_standard'))
        else:
            # A prefix/suffix may carry the work cycle. Exclude another claim's
            # cycle when it introduces its own range/charging/price quantity.
            for search_start, search_end, pattern in (
                (start_local, start, rf"({RANGE_STANDARD})[ \t]*(?:工况|标准|测试)?[ :：\t]*$"),
                (end, near_right, rf"^[ \t]*(?:[（(，,。\n][ \t]*){{0,3}}(?:按|在|基于|采用|依照|测试工况[：:]|工况[：:])?\s*({RANGE_STANDARD})(?:工况|标准|测试|下|[）)])"),
            ):
                match = re.search(pattern, source[search_start:search_end], re.I)
                if match:
                    qualifiers.append(excerpt(text, search_start + match.start(1), search_start + match.end(1), 'test_standard'))
                    break
        data['standard'] = normalize(qualifiers[0]['quote']).upper() if qualifiers else None
        data['range_type'] = next((value for cue, value in (('纯电', 'electric'), ('综合', 'combined'), ('实际|实测', 'real_world'))
                                   if re.search(cue, finding['quote'])), None)
    elif category == 'pricing_and_promotion':
        tail = source[end:near_right]
        offset = end
        for part in re.split(r"(?<=[。；;\n，])|(?<=,)(?!\d)", tail, maxsplit=5):
            if not part.strip('。；;\n，, \t'):
                offset += len(part)
                continue
            if (not PRICE_CONTINUATION.search(part) or PRICE_PREFIX.search(part) or PRICE_SUFFIX.search(part)
                    or RANGE_VALUE.search(part) or CHARGE_TIME.search(part)):
                break
            for kind, pattern in PRICE_TERMS.items():
                for term in pattern.finditer(part):
                    qualifiers.append(excerpt(text, offset + term.start(), offset + term.end(), kind))
            offset += len(part)
    elif category == 'driving_automation':
        level = re.search(r"(?<![A-Za-z0-9])L([0-5])\s*(?:级)?\s*(?:组合)?\s*$", source[start_local:start], re.I)
        if level:
            data = {'kind': 'driving_level', 'value': int(level[1]), 'unit': 'level'}
            qualifiers.append(excerpt(text, start_local + level.start(), start_local + level.end(), 'automation_level'))
        for match in ASSIST.finditer(source[near_left:near_right]):
            i, j = near_left + match.start(), near_left + match.end()
            if i < right and j > left:
                between = source[min(j, end):max(i, start)]
                if re.search(r"[，,]\s*(?:但是?|却|然而|不过)|(?:另有|另一)(?:配置|车型)|[\w]{1,10}版(?:支持|宣称|搭载)", between):
                    continue
            elif not re.search(r"(?:本|该|此)功能|仅为|仅支持|只支持|仅提供|开启后",
                               source[max(near_left, i-7):min(near_right, max(j, end) + 5)]):
                continue
            qualifiers.append(excerpt(text, i, j, 'driving_assistance'))
        for match in DRIVING_DUTY.finditer(source[near_left:near_right]):
            qualifiers.append(excerpt(text, near_left + match.start(), near_left + match.end(), 'driver_duty'))
    elif category == 'charging_performance':
        for match in SOC.finditer(source[start:end]):
            if valid_interval(match):
                qualifiers.append(excerpt(text, start + match.start(), start + match.end(), 'soc_interval'))
        for match in CHARGING_CONDITIONS.finditer(source[start_local:right]):
            i, j = start_local + match.start(), start_local + match.end()
            if not re.search(r"续航|售价|月供", source[min(end, j):max(start, i)]):
                qualifiers.append(excerpt(text, i, j, 'charging_conditions'))
    citation = CITATION.search(source[max(left, start - 70):min(right, end + 70)])
    if citation:
        origin = max(left, start - 70)
        qualifiers.append(excerpt(text, origin + citation.start(), origin + citation.end(), 'citation'))
    return data, sorted(qualifiers, key=lambda item: (item['span']['start'], item['type']))



def product_scope(finding: dict, payload: dict, labels: list[re.Match]) -> dict:
    """Explicit headings follow their own block when a document lists multiple trims."""
    position = finding['span']['start']
    prior = [label for label in labels if label.end() <= position]
    model = payload.get('product_model')
    configuration = payload.get('product_configuration')
    model_labels = [label for label in labels if label[1] not in ('配置', '车型配置')]
    model_prior = [label for label in prior if label in model_labels]
    boundary = 0
    if model_prior:
        label = model_prior[-1]
        model = label[2].strip()
        boundary = label.end()
    elif model_labels and any(label[2].strip() != model for label in model_labels):
        model = None
    config_labels = [label for label in prior if label[1] in ('配置', '车型配置') and label.start() >= boundary]
    if config_labels:
        configuration = config_labels[-1][2].strip()
    elif boundary and model != payload.get('product_model'):
        configuration = None
    return {'product_model': model, 'configuration': configuration}
