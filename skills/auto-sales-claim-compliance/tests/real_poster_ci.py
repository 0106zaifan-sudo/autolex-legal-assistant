"""Real image HTTP end-to-end review, without credentials or fabricated OCR.

Downloads a public repost of a Xiaomi YU7 promotional image. For diagnostics,
uses a REAL local RapidOCR ONNX model, NOT Qwen. No provider service used.
Produces the actual service JSON/HTML/annotated PNG outputs.
This is a visual pipeline smoke test, NOT an independent verification of specs.
"""
from __future__ import annotations

import hashlib
import io
import json
import os
from pathlib import Path
import urllib.request
from unittest.mock import patch

from PIL import Image
import numpy as np
from rapidocr_onnxruntime import RapidOCR
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import service
import visual

URL = (
    "https://d2fuek8fvjoyvv.cloudfront.net/china-biz-trend.theletter.jp/"
    "uploadfile/be46f3d9-6e7c-40f7-ac5f-11bae353b5b5-1751163442.jpg"
)
OUT = Path(os.getenv("AUTOCLAIM_REAL_POSTER_OUT", "/tmp/autoclaim-real-poster"))
OUT.mkdir(parents=True, exist_ok=True)


def download() -> bytes:
    req = urllib.request.Request(
        URL, headers={"User-Agent": "Mozilla/5.0 AutoClaim-Research-Test/1.0"}
    )
    with urllib.request.urlopen(req, timeout=35) as response:
        data = response.read(12 * 1024 * 1024 + 1)
    if len(data) > 12 * 1024 * 1024:
        raise ValueError("public poster exceeds upload limit")
    with Image.open(io.BytesIO(data)) as img:
        img.verify()
    (OUT / "source.jpg").write_bytes(data)
    return data


_reader = None


def actual_local_ocr(page: visual.VisualPage, _key: str, **kwargs) -> visual.VisualPage:
    global _reader
    if _reader is None:
        _reader = RapidOCR()
    image = np.asarray(Image.open(io.BytesIO(page.png)).convert("RGB"))
    recognition, _ = _reader(image)
    lines = []
    for item in (recognition or []):
        polygon, text, confidence = item
        if float(confidence) < 0.25 or not text.strip():
            continue
        xs = [int(p[0]) for p in polygon]
        ys = [int(p[1]) for p in polygon]
        lines.append({"text": text.strip(),
                      "rect": [min(xs), min(ys), max(xs), max(ys)],
                      "source": "rapidocr_real"})
    lines.sort(key=lambda x: (x["rect"][1], x["rect"][0]))
    (OUT / "ocr_lines.json").write_text(
        json.dumps(lines, ensure_ascii=False, indent=2), encoding="utf-8")
    (OUT / "ocr_text.txt").write_text(
        "\\n".join(item["text"] for item in lines), encoding="utf-8")
    return visual.VisualPage(page.number, page.png, page.width, page.height,
                             lines, "rapidocr_real")


def main() -> None:
    data = download()
    # The actual image goes through the Flask HTTP upload route; only the
    # OCR provider call is replaced with *real* locally computed OCR.
    with patch.dict(os.environ, {"DASHSCOPE_API_KEY": "local-ocr-no-network"}), patch(
        "visual.ocr_page", side_effect=actual_local_ocr
    ):
        response = service.app.test_client().post(
            "/api/review",
            data={"settings": json.dumps({"ocr": True, "consent": True}),
                  "material": (io.BytesIO(data), "xiaomi_yu7_promo.jpg")},
            headers={"X-AutoClaim-Review": "1"},
        )
    (OUT / "http_status.txt").write_text(str(response.status_code))
    if response.status_code != 200:
        (OUT / "response_error.json").write_text(response.get_data(as_text=True))
        raise AssertionError("Real poster HTTP upload failed: " + response.get_data(as_text=True)[:500])
    result = response.get_json()
    report = result["report"]
    (OUT / "review.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (OUT / "review.html").write_text(result["readable_report"], encoding="utf-8")
    for page in result["pages"]:
        import base64
        (OUT / f"marked_p{page['page']}.png").write_bytes(
            base64.b64decode(page["marked_png"])
        )
    claims = [
        {"quote": c["quote"], "category": c["category"],
         "risk": c["risk"], "outcome": c["outcome"]}
        for c in report.get("claims", [])
    ]
    summary = {
        "source": URL,
        "source_provenance": "third-party repost; NOT independently verified official original",
        "image_sha256": hashlib.sha256(data).hexdigest(),
        "ocr_engine": "RapidOCR ONNX, real local OCR, not Qwen",
        "report_id": report["report_id"],
        "recognized_lines": len(json.loads((OUT / "ocr_lines.json").read_text())),
        "claims": claims,
        "located_findings": report["visual_review"].get("located_findings"),
        "unread_pages": report["visual_review"].get("unread_pages"),
        "warnings": report.get("warnings", []),
    }
    (OUT / "summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    assert result["readable_report"].find(report["report_id"]) >= 0
    assert len(result["pages"]) == 1
    assert (OUT / "marked_p1.png").stat().st_size > 1000
    # Do not declare success merely because upload, OCR and export work.
    # Source image contains three visually associated model/range panels;
    # all three figures are independently recognized by OCR.
    recognized = (OUT / "ocr_text.txt").read_text(encoding="utf-8")
    for number in ("835km", "770km", "760km"):
        assert number in recognized, f"OCR omitted {number}"
    range_claims = [item for item in report.get("claims", [])
                    if item["category"] == "range_and_performance"]
    assert len(range_claims) >= 3, (
        f"Layout-sensitive range claim extraction failed: {len(range_claims)} "
        "claims for 3 numeric panels; investigate per-column OCR relationships"
    )
    exported = result["readable_report"]
    assert "3 项宣传参数待核对" in exported
    assert all(number in exported for number in ("835km", "770km", "760km"))
    assert "未识别到明确的表述风险或事实冲突" not in exported
    assert all(claim["layout_context"]["standard"] == "CLTC" for claim in range_claims)
    assert len({c["layout_context"]["caption_rect"][0] for c in range_claims}) == 3
    notes = report["visual_review"].get("source_notes", [])
    assert len(notes) >= 1, "Poster fine print read by OCR was not retained in the report"
    assert any("数据来自" in note["text"] for note in notes)
    assert "查看原图小字说明" in exported and "数据来自" in exported
    assert report["visual_review"]["complete_graphic_semantic_review"] is False



if __name__ == "__main__":
    main()
