"""Conservative vehicle and trim identity carried by document sections."""
import re
from bisect import bisect_right
from dataclasses import dataclass, replace

# Model identifiers must match on BOTH the advertisement and the attachment.
# Generic words such as CLTC and L2 are not vehicle identities.
_MODEL = re.compile(r"(?<![A-Za-z0-9])([A-Za-z]{1,4}[\s-]?\d{1,4}[A-Za-z]?)(?![A-Za-z0-9])", re.I)
_MODEL_EXCLUDE = re.compile(r"^(?:L[0-5]|V\d+|G\d{3,}|(?:CLTC|WLTC|NEDC|SOC|GB|KW|KWH|KM|WLTP|EPA)\d+)$", re.I)
_TRIM = re.compile(r"(?:标准|远行|长续航|旗舰|性能|豪华|尊享|入门|基础|四驱|两驱|专业|运动|舒适|高配|低配|Pro|Max|Plus)版", re.I)
_EDITION = re.compile(r"^\s*(?:[-（(]\s*)?((?:标准|远行|长续航|旗舰|性能|豪华|尊享|入门|基础|四驱|两驱|专业|运动|舒适|高配|低配|Pro|Max|Plus)版|Pro(?:\s+Max)?|Max|Plus|Ultra)(?![a-zA-Z])", re.I)
_UNKNOWN = re.compile(r"待确认|未知|待定|未指定|不详|另见|待补")
_MODEL_FIELD = re.compile(r"^\s*(?:适用车型|车型|产品型号|产品车型)\s*[:：]\s*(.+)")
_CONFIG_FIELD = re.compile(r"^\s*(?:车型配置|配置)\s*[:：]\s*(.+)")


def model_ids(text):
    codes = {re.sub(r"[ -]", "", code).upper() for code in _MODEL.findall(text)}
    return frozenset(code for code in codes if not _MODEL_EXCLUDE.fullmatch(code))


@dataclass(frozen=True)
class Scope:
    models: frozenset[str] = frozenset()
    trim: str = ""
    configuration: str = ""
    brand: str = ""
    eligible_trims: frozenset[str] = frozenset()

    def advance(self, line):
        models = model_ids(line)
        model_field = _MODEL_FIELD.match(line)
        if model_field and _UNKNOWN.search(model_field[1]):
            return Scope()
        if re.search(r"对标车型|竞品车型|不适用(?:于)?", line) and models:
            return Scope()
        if model_field and not models:
            models = frozenset([model_field[1].strip()])
        scope = Scope(models) if models and models != self.models else self
        # Distinguish two manufacturers using the same alphanumeric series code.
        heading = model_field[1] if model_field else line
        name = re.match(r"^([\u4e00-\u9fff]{2,8})\s*(?=[a-zA-Z])", heading)
        if name and len(models) == 1 and _MODEL.match(heading, name.end()):
            brand = name[1]
            scope = (replace(scope, brand=brand) if not scope.brand or scope.brand == brand
                     else Scope(models, brand=brand))
        trims = {value.casefold() for value in _TRIM.findall(line)}
        for code in _MODEL.finditer(line):
            if model_ids(code[0]) and (edition := _EDITION.match(line[code.end():])):
                trims.add(edition[1].casefold())
        if len(trims) > 1:
            # "适用车型：S7 标准版及远行版" states a shared vehicle
            # identity and a *set* of eligible trims. Do not discard S7,
            # and do not accidentally treat one trim as all trims.
            if model_field or re.search(r"(?:适用版本|适用配置|适用范围)\s*[:：]", line):
                return replace(scope, trim="", configuration="",
                               eligible_trims=frozenset(trims))
            return Scope()  # Comparison table with no single applicability scope.
        if trims:
            # A one-line price, footnote or entitlement ("标准版官方指导价")
            # must not change the section scope of subsequent paragraphs.
            # Only a model/trim heading or explicit configuration field does.
            section_label = re.fullmatch(
                r"\s*(?:(?:标准|远行|长续航|旗舰|性能|豪华|尊享|入门|基础|四驱|两驱|专业|运动|舒适|高配|低配|Pro|Max|Plus)版|Pro(?:\s+Max)?|Max|Plus|Ultra)\s*[:：]?\s*",
                line, re.I,
            )
            if models or model_field or section_label or _CONFIG_FIELD.match(line):
                trim = next(iter(trims))
                if trim != scope.trim or scope.eligible_trims:
                    scope = replace(scope, trim=trim, configuration="",
                                    eligible_trims=frozenset())
        if config := _CONFIG_FIELD.match(line):
            scope = replace(scope, configuration=config[1].strip().casefold())
        return scope

    def comparable(self, other):
        return (len(self.models) == 1 and self.models == other.models
                and not (self.brand and other.brand and self.brand != other.brand)
                and not (self.trim and other.trim and self.trim != other.trim)
                and not (self.trim and other.eligible_trims
                         and self.trim not in other.eligible_trims)
                and not (other.trim and self.eligible_trims
                         and other.trim not in self.eligible_trims)
                and not (self.eligible_trims and other.eligible_trims
                         and self.eligible_trims.isdisjoint(other.eligible_trims))
                and not (self.configuration and other.configuration
                         and self.configuration != other.configuration))


def primary_scopes(text, findings):
    """Bind each claim to the section containing its character offset."""
    starts, scopes = [], []
    offset, scope = 0, Scope()
    for line in text.splitlines(keepends=True):
        scope = scope.advance(line.strip())
        starts.append(offset)
        scopes.append(scope)
        offset += len(line)
    return {item["id"]: scopes[bisect_right(starts, item["span"]["start"]) - 1]
            for item in findings}
