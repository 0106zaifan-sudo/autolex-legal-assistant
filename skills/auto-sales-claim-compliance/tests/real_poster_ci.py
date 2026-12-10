"""Real image HTTP end-to-end review, without credentials or fabricated OCR.

Downloads a public repost of a Xiaomi YU7 promotional image. For diagnostics,
uses a REAL local Tesseract OCR binary, NOT Qwen. No provider service used.
Produces the actual service JSON/HTML/annotated PNG outputs.
This is a visual pipeline smoke test, NOT an independent verification of specs.
"""
from __future__ import annotations

import csv
import hashlib
import io
import json
import os
from pathlib import Path
import re
import subprocess
import urllib.request
from unittest.mock import patch

from PIL import Image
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


def actual_local_ocr(page: visual.VisualPage, _key: str, **kwargs) -> visual.VisualPage:
    image_path = OUT / "ocr_input.png"
    image_path.write_bytes(page.png)
    # tesseract emits actual OCR text + physical coordinates; no scripted recognition.
    result = subprocess.run(
        ["tesseract", str(image_path), "stdout", "-l", "chi_sim+eng",
         "--psm", "11", "tsv"], capture_output=True, text=True, check=True,
    )
    grouped: dict[tuple[int, int, int], list[dict]] = {}
    for word in csv.DictReader(io.StringIO(result.stdout), delimiter="\t"):
        raw = (word.get("text") or "").strip()
        if not raw:
            continue
        try:
            confidence = float(word.get("conf") or "-1")
        except ValueError:
            continue
        if confidence < 20:
            continue
        key = (int(word["block_num"]), int(word["par_num"]), int(word["line_num"]))
        grouped.setdefault(key, []).append(word)
    lines = []
    for group in grouped.values():
        group.sort(key=lambda w: (int(w["top"]), int(w["left"])))
        text = " ".join(w["text"].strip() for w in group)
        text = re.sub(r"(?<=[\u3400-\u9fff])\s+(?=[\u3400-\u9fff])", "", text)
        x = min(int(w["left"]) for w in group)
        y = min(int(w["top"]) for w in group)
        right = max(int(w["left"]) + int(w["width"]) for w in group)
        bottom = max(int(w["top"]) + int(w["height"]) for w in group)
        lines.append({"text": text, "rect": [x, y, right, bottom],
                      "source": "tesseract_local_real_ocr"})
    (OUT / "ocr_lines.json").write_text(
        json.dumps(lines, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (OUT / "ocr_text.txt").write_text(
        "\n".join(item["text"] for item in lines), encoding="utf-8"
    )
    return visual.VisualPage(page.number, page.png, page.width, page.height,
                             lines, "tesseract_local_real_ocr")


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
        "ocr_engine": "tesseract chi_sim+eng, real OCR, not Qwen",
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


if __name__ == "__main__":
    main()
