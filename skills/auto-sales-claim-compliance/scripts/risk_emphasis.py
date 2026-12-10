"""Presentation-only, escaped emphasis for grounded legal risk explanations.

Never reinterpret a finding or trust model-supplied HTML. This is a small
fixed vocabulary of decision-relevant phrases, metrics and qualifiers.
"""
from __future__ import annotations

import re
from markupsafe import Markup, escape

KEYWORDS = (
    "无需驾驶员接管", "驾驶员仍承担动态驾驶任务", "持续关注道路", "及时接管",
    "同一配置", "适用范围", "适用条件", "特定金融方案", "指定金融分期方案",
    "不得叠加", "不可叠加", "首任非营运车主", "年度额度", "终身免费",
    "绝对安全", "零事故", "明显误导风险", "起止 SOC 区间", "测试工况",
    "核对", "待核对", "存在差异",
)
QUANTITY = r"(?<![\w.])\d+(?:[.,]\d+)*(?:\s*(?:公里|万元|分钟|元|年|度|km|%))(?!\w)"
SIGNAL = re.compile(
    r"(?:%s)|%s" % ("|".join(re.escape(x) for x in sorted(KEYWORDS, key=len, reverse=True)), QUANTITY),
    re.IGNORECASE,
)


def emphasize_risk(text: str | None) -> Markup:
    """Escape first, wrap only matched text in <strong>; preserve raw content."""
    value = text if isinstance(text, str) else ""
    pieces: list[str] = []
    pos = 0
    for match in SIGNAL.finditer(value):
        pieces.append(str(escape(value[pos:match.start()])))
        pieces.append('<strong class="risk-keyword">%s</strong>' % escape(match.group()))
        pos = match.end()
    pieces.append(str(escape(value[pos:])))
    return Markup("".join(pieces))
