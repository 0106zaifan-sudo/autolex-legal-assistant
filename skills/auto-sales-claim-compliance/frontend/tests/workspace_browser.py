"""Run with the Flask workbench on AUTOCLAIM_URL and a local Chromium executable."""
import io
import json
import os
from pathlib import Path
from urllib.request import urlopen

from PIL import Image
from playwright.sync_api import sync_playwright, expect

url = os.getenv("AUTOCLAIM_URL", "http://127.0.0.1:5176")
out = Path(os.environ["AUTOCLAIM_SCREENSHOTS"])
out.mkdir(parents=True, exist_ok=True)
pdf = urlopen(url + "/api/demo.pdf").read()
png = io.BytesIO()
Image.new("RGB", (200, 120), "white").save(png, format="PNG")
with sync_playwright() as driver:
    browser = driver.chromium.launch(executable_path=os.getenv("CHROMIUM", "/usr/bin/chromium"), args=["--no-sandbox"])
    for width in [1440, 1366, 390]:
        page = browser.new_page(viewport={"width": width, "height": 844 if width == 390 else 900})
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.on("console", lambda msg: errors.append(msg.text) if msg.type == "error" and "400" not in msg.text else None)
        page.goto(url)
        start = page.get_by_role("button", name="开始审核")
        expect(start).to_be_disabled()
        page.screenshot(path=out / f"intake-{width}.png")
        page.get_by_label("广告文案").fill("真正的全自动驾驶")
        proof = page.get_by_label("选择证明材料", exact=True)
        proof.set_input_files({"name":"续航记录.pdf","mimeType":"application/pdf","buffer":pdf})
        expect(page.get_by_text("续航记录.pdf · 仅本地")).to_be_visible()
        start.focus()
        page.keyboard.press("Enter")
        expect(page.get_by_role("heading", name="审核结果")).to_be_visible()
        findings = page.locator(".clear-source-line h4")
        quotes = findings.all_text_contents()
        assert quotes
        page.context.grant_permissions(["clipboard-read","clipboard-write"])
        page.get_by_role("button", name="复制 F-001 修改建议").click()
        assert page.evaluate("navigator.clipboard.readText()") == page.locator(".clear-suggestion p").first.inner_text()
        risk_filter = page.get_by_role("button", name="风险筛选")
        risk_filter.focus()
        page.keyboard.press("ArrowDown")
        page.keyboard.press("Enter")
        expect(page.get_by_text("当前筛选没有建议")).to_be_visible()
        risk_filter.focus()
        page.keyboard.press("Home")
        page.keyboard.press("Enter")
        page.get_by_text("定位原文",exact=True).first.click()
        expect(page.locator("mark").first).to_have_text(quotes[0])
        for legal in [False, True]:
            if legal:
                page.get_by_role("button",name="法务详细报告").click()
                expect(page.get_by_text("法规线索").first).to_be_visible()
                assert quotes == findings.all_text_contents()
            with page.expect_download() as capture:
                page.get_by_role("button",name=("法务" if legal else "业务")+" HTML").click()
            assert quotes[0] in Path(capture.value.path()).read_text()
        with page.expect_download() as capture:
            page.get_by_role("button",name="JSON",exact=True).click()
        report = json.loads(Path(capture.value.path()).read_text())
        assert [f["quote"] for f in report["findings"]] == quotes
        assert not report["evidence"]
        page.locator(".clear-recommendation").first.evaluate("el => el.scrollIntoView({block:'start'})")
        page.screenshot(path=out / f"legal-{width}.png")
        page.get_by_label("广告文案").fill("更新后的广告文案")
        expect(page.locator("#results")).to_have_count(0)
        page.get_by_role("button", name="删除 续航记录.pdf").click()
        expect(page.locator("#results")).to_have_count(0)
        material = page.get_by_label("上传审核材料")
        material.set_input_files({"name":"ad.txt","mimeType":"text/plain","buffer":"真正的全自动驾驶".encode()})
        start.click()
        expect(findings.first).to_be_visible()
        material.set_input_files({"name":"poster.png","mimeType":"image/png","buffer":png.getvalue()})
        expect(page.locator("#results")).to_have_count(0)
        start.click()
        expect(page.get_by_role("alert")).to_be_visible()
        data = page.evaluate_handle("""bytes => {const dt=new DataTransfer();dt.items.add(new File([new Uint8Array(bytes)],'ad.pdf',{type:'application/pdf'}));return dt}""", list(pdf))
        page.locator("button.upload").dispatch_event("drop", {"dataTransfer":data})
        start.click()
        expect(page.locator(".preview img")).to_be_visible()
        page.get_by_text("定位原文",exact=True).first.click()
        expect(page.locator(".focus-box").first).to_be_in_viewport()
        with page.expect_download() as capture:
            page.get_by_text("下载标注图").click()
        assert Path(capture.value.path()).read_bytes().startswith(b"\x89PNG")
        page.locator(".clear-list-heading").evaluate("el => el.scrollIntoView({block:'start'})")
        page.screenshot(path=out / f"review-{width}.png")
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        assert not errors, errors
        page.close()
        print(f"{width}px passed",flush=True)
    browser.close()
