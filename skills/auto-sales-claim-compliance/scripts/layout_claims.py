"""Conservative, source-grounded multi-column poster candidate extraction.

Only explicit, physical OCR bounding boxes on the *same page* may form a
layout relation. No word, test-standard or model variant is invented.
Public facing claim quotes remain contiguous substrings of the OCR text.
"""
from __future__ import annotations

import re

NUMBER_LINE = re.compile(r"^\s*\d{2,4}(?:\.\d+)?\s*(?:km|公里|千米)\s*$", re.I)
STANDARD_CAPTION = re.compile(r"(?<![A-Z])(?:CLTC|WLTC|NEDC|WLTP|EPA)(?![A-Z]).{0,12}续航|续航.{0,12}(?:CLTC|WLTC|NEDC|WLTP|EPA)", re.I)
STANDARD = re.compile(r"CLTC|WLTC|NEDC|WLTP|EPA", re.I)
MODEL = re.compile(r"YU\s*7\s*(?:Pro|Max)?", re.I)


def _overlap_x(a: list[int], b: list[int]) -> float:
    extent = min(a[2], b[2]) - max(a[0], b[0])
    return max(0, extent) / max(1, min(a[2] - a[0], b[2] - b[0]))


def spatial_range_candidates(regions: list[dict]) -> list[dict]:
    """Recognize a large range number with the qualifying line directly below.

    Bound candidates to uniquely matched captions; reject ambiguous overlaps,
    missing boxes, unrelated models and remote fine print.
    """
    found = []
    for digit in regions:
        dbox = digit.get("rect")
        if not dbox or not NUMBER_LINE.fullmatch(digit.get("text", "")):
            continue
        num_height = max(1, dbox[3] - dbox[1])
        options = []
        for caption in regions:
            box = caption.get("rect")
            if not box or caption["page"] != digit["page"] or caption is digit:
                continue
            if not STANDARD_CAPTION.search(caption.get("text", "")):
                continue
            distance = box[1] - dbox[3]
            if distance < -num_height * 0.20 or distance > max(75, num_height * 1.0):
                continue
            if _overlap_x(dbox, box) < 0.65:
                continue
            options.append((abs(distance), caption))
        options.sort(key=lambda item: item[0])
        if not options or (len(options) > 1 and options[1][0] - options[0][0] < 15):
            continue
        caption = options[0][1]
        # Require a unique paired numeral for the caption so a spanning note
        # cannot be silently paired with two vehicles.
        competing = [
            x for x in regions if x is not digit and x.get("rect")
            and x["page"] == digit["page"] and NUMBER_LINE.fullmatch(x.get("text", ""))
            and _overlap_x(x["rect"], caption["rect"]) >= 0.65
            and abs(caption["rect"][1] - x["rect"][3]) <= max(75, num_height)
        ]
        if competing:
            continue
        headings = []
        for heading in regions:
            hbox = heading.get("rect")
            if not hbox or heading["page"] != digit["page"]:
                continue
            if not MODEL.search(heading.get("text", "")):
                continue
            gap = dbox[1] - hbox[3]
            if 0 <= gap <= max(65, num_height * 1.0) and _overlap_x(dbox, hbox) >= 0.55:
                headings.append((gap, heading))
        headings.sort(key=lambda x: x[0])
        heading = headings[0][1] if len(headings) == 1 or (
            len(headings) > 1 and headings[1][0] - headings[0][0] > 15
        ) else None
        standard = STANDARD.search(caption["text"])
        if standard is None:
            continue
        scope = MODEL.search(heading["text"]) if heading else None
        found.append({
            "category": "range_and_performance",
            "risk": "medium",
            "status": "pending_factual_and_legal_verification",
            "quote": digit["text"],
            "span": {"start": digit["start"], "end": digit["end"]},
            "source": "spatial_ocr_bounded",
            "layout_context": {
                "page": digit["page"],
                "value_rect": dbox,
                "caption": caption["text"],
                "caption_span": {"start": caption["start"], "end": caption["end"]},
                "caption_rect": caption["rect"],
                "standard": standard.group().upper(),
                "standard_span": {"start": caption["start"] + standard.start(),
                                  "end": caption["start"] + standard.end()},
                "model_label": scope.group() if scope else None,
                "model_rect": heading["rect"] if heading else None,
            },
        })
    return found
