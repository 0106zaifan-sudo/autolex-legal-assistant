"""End-to-end acceptance for AutoClaim's single conversation input and review flow."""
import argparse
import base64
import io
import json
import os
import subprocess
import sys
import time
from pathlib import Path
from urllib.request import urlopen

from PIL import Image
from playwright.sync_api import expect, sync_playwright


def suite(page, url, width, out):
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.goto(url)
    expect(page.locator(".empty-state")).to_be_visible()
    assert page.locator(".service-message").count() == 0
    expect(page.get_by_role("button", name="上传文件", exact=True)).to_have_count(1)
    expect(page.locator(".composer-tools button")).to_have_count(2)
    assert "compliance-landscape" in page.locator(".chat-shell").evaluate(
        "e => getComputedStyle(e, '::before').backgroundImage")
    page.screenshot(path=out / f"{width}-welcome.png")
    prompt = page.get_by_label("对话输入")

    def sidebar():
        if width < 800:
            page.get_by_role("button", name="打开侧边栏").click()
            expect(page.locator(".workspace-sidebar")).to_have_class("workspace-sidebar is-open")

    def new():
        sidebar()
        page.get_by_role("button", name="新对话", exact=True).click()
        expect(page.locator(".empty-state")).to_be_visible()
        expect(page.locator(".report-card")).to_have_count(0)

    def upload_many(*materials):
        with page.expect_file_chooser() as chooser:
            page.get_by_role("button", name="上传文件", exact=True).click()
        chooser.value.set_files([
            {"name": name, "mimeType": mime, "buffer": raw}
            for name, raw, mime in materials
        ])
        for name, _, _ in materials:
            expect(page.get_by_label("已添加材料")).to_contain_text(name)

    def upload(name, raw, mime="text/plain"):
        upload_many((name, raw, mime))

    def send(message):
        prompt.fill(message)
        with page.expect_response(lambda r: r.url.endswith("/api/chat")) as event:
            page.get_by_role("button", name="发送", exact=True).click()
        assert event.value.ok, event.value.text()
        return event.value.json()

    def review(message=""):
        response = send(message)
        assert response["type"] == "review", response
        expect(page.locator(".report-card").last).to_contain_text("宣传合规审核报告")
        return response

    def report_open():
        page.locator(".report-card").last.click()
        expect(page.get_by_role("dialog", name="审核报告")).to_be_visible()
        assert page.locator(".report-panel").evaluate(
            "e => e.getBoundingClientRect().width / innerWidth") > .95

    def report_close():
        page.get_by_role("button", name="返回对话").click()

    def download(label):
        with page.expect_download() as event:
            page.get_by_text(label, exact=True).click()
        return Path(event.value.path()).read_bytes()

    # File alone is enough: first file is the primary ad, and is reviewed.
    upload("ad.txt", "真正的全自动驾驶".encode())
    first = review()
    assert first["case_id"] and first["report_token"]
    assert first["review"]["report"]["material_filename"] == "ad.txt"
    report_open()
    findings = [c for c in first["review"]["report"]["claims"]
                if any(issue["type"] in ("wording_risk", "fact_conflict")
                       for issue in c["issues"])]
    expect(page.locator(".decision-item")).to_have_count(len(findings))
    expect(page.get_by_role("heading", name="宣传合规审核报告")).to_be_visible()
    expect(page.get_by_role("tab")).to_have_count(0)
    assert "不直接作违法认定" not in page.locator(".report-panel").inner_text()
    assert "高风险表述" not in page.locator(".report-panel").inner_text()
    assert "业务审核意见" not in page.locator(".report-panel").inner_text()
    if findings:
        expect(page.locator(".decision-sourcequote mark").first).to_have_text(findings[0]["quote"])
        expect(page.get_by_text("法律风险").first).to_be_visible()
        expect(page.get_by_text("相关依据").first).to_be_visible()
    assert download("导出审核报告").decode() == first["review"]["reports"]["legal_detailed"]
    assert json.loads(download("原始数据")) == first["review"]["report"]
    report_close()

    # New conversation is empty, while previous report can be restored.
    new()
    sidebar()
    page.locator(".history-list button").first.click()
    expect(page.locator(".report-card")).to_have_count(1)
    new()

    # Single request, with copied marketing language, no mandatory service selection.
    assert review("请审核：本车绝对安全，零事故保障！")["review"]["report"]["claims"]
    report_open()
    page.screenshot(path=out / f"{width}-report.png")
    report_close()

    # Complete review of one main material and multiple supporting files.
    new()
    upload_many(
        ("01_星海_宣传文案.txt", "车型：星海\n配置：远行版\nCLTC续航650公里。".encode(), "text/plain"),
        ("02_星海_产品技术参数.txt",
         "车型：星海\n配置：远行版\n测试工况：CLTC\n续航里程：620公里".encode(), "text/plain"),
    )
    combined = review()
    assert combined["review"]["report"]["material_filename"].startswith("01_")
    assert len(combined["review"]["report"]["attachments"]) == 1
    assert combined["review"]["report"]["assessment"]["outcome_counts"]["fact_conflict"] >= 1

    upload("03_星海_购车活动细则.txt", "适用城市：广州\n优惠限指定配置".encode())
    updated = review()
    assert updated["case_id"] == combined["case_id"]
    assert updated["report_card"]["supersedes_report_id"] == combined["report_card"]["report_id"]
    assert len(updated["review"]["report"]["attachments"]) == 2
    report_open()
    assert "事实对照" in page.locator(".report-panel").inner_text()
    report_close()

    # Drag/drop is the same upload path and gives a visible hover signal.
    new()
    pdf = urlopen(url + "/api/demo.pdf").read()
    handle = page.evaluate_handle("""raw => {
      const dt = new DataTransfer();
      dt.items.add(new File([new Uint8Array(raw)], "ad.pdf", {type:"application/pdf"}));
      return dt;
    }""", list(pdf))
    page.locator(".composer").dispatch_event("dragenter", {"dataTransfer": handle})
    expect(page.get_by_text("松开即可添加文件")).to_be_visible()
    page.locator(".composer").dispatch_event("drop", {"dataTransfer": handle})
    expect(page.get_by_text("松开即可添加文件")).to_have_count(0)
    pdf_review = review()
    assert pdf_review["review"]["pages"]
    report_open()
    locations = page.get_by_text("定位原图", exact=True)
    if locations.count():
        locations.first.click()
        expect(page.locator(".focus-box").first).to_be_visible()
    assert download("下载标注图") == base64.b64decode(
        pdf_review["review"]["pages"][0]["marked_png"])
    page.screenshot(path=out / f"{width}-pdf-report.png")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    report_close()

    # Image requires cloud OCR; denial must not publish any review.
    new()
    buffer = io.BytesIO()
    Image.new("RGB", (200, 120), "white").save(buffer, format="PNG")
    upload("poster.png", buffer.getvalue(), "image/png")
    prompt.fill("请审核")
    with page.expect_response(lambda r: r.url.endswith("/api/chat")) as event:
        page.get_by_role("button", name="发送", exact=True).click()
    assert event.value.status >= 400
    expect(page.get_by_role("alert")).to_be_visible()
    assert not errors, errors
    page.reload()
    expect(page.locator(".empty-state")).to_be_visible()
    expect(page.locator(".turn")).to_have_count(0)


def model_suite(page, url, width, out):
    page.goto(url)
    expect(page.locator(".empty-state")).to_be_visible()
    prompt = page.get_by_label("对话输入")

    def chat(message, *, authorize=None):
        prompt.fill(message)
        if authorize is not None:
            page.once("dialog", lambda dialog: (
                dialog.accept() if authorize else dialog.dismiss()))
        with page.expect_response(lambda r: r.url.endswith("/api/chat")) as event:
            prompt.press("Enter")
        assert event.value.ok, event.value.text()
        data = event.value.json()
        expect(page.locator(".turn").last).to_contain_text(
            data["answer"]["analysis"] if data["type"] == "answer" else data["reply"])
        return data

    first = chat("汽车广告写全国销量第一需要什么依据？")
    assert first["source"] == "cloud_model"
    assert "上一轮" in chat("那只写去年可以吗？")["answer"]["analysis"]
    review = chat("请审核：真正的全自动驾驶")
    assert review["type"] == "review"
    refused = chat("请解释当前报告", authorize=False)
    assert refused["model_status"] == "case_consent_required"
    approved = chat("请解释当前报告", authorize=True)
    assert approved["answer"]["report_id"] == review["report_card"]["report_id"]
    page.screenshot(path=out / f"{width}-mock-provider.png")

    if width < 800:
        page.get_by_role("button", name="打开侧边栏").click()
    page.get_by_role("button", name="新对话", exact=True).click()
    expect(page.locator(".empty-state")).to_be_visible()
    clean = chat("汽车广告写全国销量第一需要什么依据？")
    assert clean["case_id"] is None
    assert clean["answer"]["report_id"] is None
    assert "上一轮" not in clean["answer"]["analysis"]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default="http://127.0.0.1:8502")
    parser.add_argument("--output", type=Path, default=Path("/tmp/autoclaim-browser"))
    parser.add_argument("--chromium", default=os.getenv("AUTOCLAIM_CHROME"))
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    from socket import socket
    with socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    fixture_url = f"http://127.0.0.1:{port}"
    fixture = Path(__file__).with_name("mock_provider_service.py")
    with subprocess.Popen([sys.executable, str(fixture), str(port)]) as mock:
        try:
            for _ in range(50):
                try:
                    with urlopen(fixture_url + "/api/chat/settings", timeout=1) as response:
                        assert json.load(response)["legal_chat_configured"]
                    break
                except OSError:
                    time.sleep(.1)
            with sync_playwright() as pw:
                browser = pw.chromium.launch(
                    executable_path=args.chromium, args=["--no-sandbox"])
                for width in (1440, 1366, 390):
                    viewport = {"width": width, "height": 844 if width == 390 else 900}
                    with browser.new_context(viewport=viewport) as context:
                        suite(context.new_page(), args.url, width, args.output)
                    with browser.new_context(viewport=viewport) as context:
                        model_suite(context.new_page(), fixture_url, width, args.output)
                    print(f"{width}px passed (offline + mock provider)", flush=True)
                browser.close()
        finally:
            mock.terminate()


if __name__ == "__main__":
    main()
