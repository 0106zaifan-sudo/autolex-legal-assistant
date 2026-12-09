"""Browser acceptance against a real, local-only AutoClaim service."""
import argparse
import io
import json
import os
from pathlib import Path
from urllib.request import urlopen

from PIL import Image
from playwright.sync_api import expect, sync_playwright


def run(page, url, width, out):
    errors, reviews = [], []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.on("request", lambda request: reviews.append(request) if request.url.endswith("/api/review") else None)
    page.goto(url)
    dialog = page.locator(".welcome")
    expect(dialog).to_be_visible()
    assert dialog.get_by_role("radio").count() == 3
    screen = lambda name: page.screenshot(path=out / f"{width}-{name}.png")
    screen("welcome")
    page.get_by_role("button", name="跳过").click()
    page.get_by_role("button", name="选择服务").click()
    page.get_by_label("宣传材料合规审核", exact=True).check()
    page.get_by_role("button", name="进入对话").click()
    prompt = page.get_by_label("对话输入")
    picker = page.get_by_label("上传文件")
    def send(text):
        prompt.fill(text)
        page.get_by_role("button", name="发送", exact=True).click()
    def review(text):
        with page.expect_response(lambda r:r.url.endswith("/api/review")) as event:
            send(text)
        assert event.value.ok, event.value.text()
        response = event.value.json()
        expect(page.locator(".report-card").last).to_contain_text(response["report"]["report_id"])
        return response
    def upload(name, data, role="material", mime="text/plain"):
        page.get_by_label("附件用途").select_option(role)
        picker.set_input_files({"name":name,"mimeType":mime,"buffer":data})
    def open_report():
        page.locator(".report-card").last.click()
        expect(page.get_by_role("dialog", name="专业报告")).to_be_visible()
    def close_report():
        page.get_by_role("button",name="返回对话").click()
    def download(label):
        with page.expect_download() as event:
            page.get_by_text(label,exact=True).click()
        return Path(event.value.path()).read_bytes()

    upload("ad.txt","真正的全自动驾驶".encode())
    send("")
    expect(page.locator(".turn").last).to_contain_text("已收到材料")
    assert not reviews
    snapshot = review("请审核")
    assert snapshot["report"]["material_filename"] == "ad.txt"
    open_report()
    page.get_by_text("定位原文",exact=True).first.click()
    expect(page.locator("mark")).to_have_text(snapshot["report"]["claims"][0]["quote"])
    page.context.grant_permissions(["clipboard-read","clipboard-write"])
    page.get_by_role("button",name="复制 C-001 修改建议").click()
    assert page.evaluate("navigator.clipboard.readText()") == page.locator(".clear-suggestion p").first.inner_text()
    for label, key in [("业务","business_brief"),("法务","legal_detailed")]:
        if label == "法务":
            page.get_by_text("法务详细报告",exact=True).click()
            expect(page.get_by_text("法规线索").first).to_be_visible()
        assert download(label+" HTML").decode() == snapshot["reports"][key]
    assert json.loads(download("JSON")) == snapshot["report"]
    close_report()
    for model, config, standard, conflict in [
        ("星海","远行版","CLTC",1), ("星海","远行版","WLTC",0),
        ("星海","基础版","CLTC",0), ("其他车型","远行版","CLTC",0)
    ]:
        upload("配置表.txt",f"车型：{model}\n配置：{config}\n测试工况：{standard}\n续航里程：620公里".encode(),"product_fact_files")
        report=review("请审核：车型：星海\n配置：远行版\nCLTC续航650公里。")["report"]
        assert report["assessment"]["outcome_counts"]["fact_conflict"] == conflict
        assert report["extracted_facts"][0]["value"] == 620
        assert report["claims"][0]["evidence_relations"][0]["filename"] == "配置表.txt"
    upload("证明.txt","测试记录".encode(),"evidence_files")
    updated=review("根据新增材料重新核验")["report"]
    assert updated["report_id"] != report["report_id"]
    assert any(a["role"]=="evidence" for a in updated["attachments"])
    page.locator(".report-card").first.click()
    expect(page.locator(".result-overline")).to_have_text("历史结果")
    expect(page.get_by_role("button",name="JSON",exact=True)).to_have_count(0)
    close_report()
    clean=review("请审核：该车支持L2组合驾驶辅助，驾驶员须观察道路并随时接管。")
    assert not clean["report"]["attachments"]
    open_report()
    expect(page.locator(".clear-recommendation")).to_have_count(0)
    page.get_by_text("法务详细报告",exact=True).click()
    expect(page.locator(".clear-recommendation")).to_have_count(1)
    close_report()
    png=io.BytesIO()
    Image.new("RGB",(200,120),"white").save(png,format="PNG")
    upload("poster.png",png.getvalue(),mime="image/png")
    send("请审核")
    expect(page.get_by_role("alert")).to_be_visible()
    pdf=urlopen(url+"/api/demo.pdf").read()
    data=page.evaluate_handle("""bytes => {const dt=new DataTransfer();dt.items.add(new File([new Uint8Array(bytes)],'ad.pdf',{type:'application/pdf'}));return dt}""",list(pdf))
    page.locator(".composer").dispatch_event("drop",{"dataTransfer":data})
    pdf_report=review("请审核")
    screen("chat")
    open_report()
    page.get_by_text("定位原文",exact=True).first.click()
    expect(page.locator(".focus-box").first).to_be_in_viewport()
    assert download("下载标注图").startswith(b"\x89PNG")
    assert pdf_report["report"]["visual_review"]["located_findings"]>0
    page.locator(".report-panel").evaluate("e=>e.scrollTop=0")
    screen("report")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    assert page.locator(".report-panel").evaluate("e=>e.scrollWidth<=e.clientWidth+1"), page.locator(".report-panel").evaluate("e=>[...e.querySelectorAll('*')].filter(n=>n.getBoundingClientRect().right>innerWidth).slice(0,12).map(n=>[n.className,Math.round(n.getBoundingClientRect().width)])")
    close_report()
    send("为什么需要驾驶员接管？")
    expect(page.locator(".turn").last).to_contain_text("自由法律咨询暂不可用")
    page.reload()
    expect(dialog).to_be_hidden()
    expect(page.locator(".turn")).to_have_count(0)
    assert not errors,errors


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--url",default="http://127.0.0.1:8502")
    parser.add_argument("--output",type=Path,default=Path("/tmp/autoclaim-browser"))
    parser.add_argument("--chromium",default=os.getenv("AUTOCLAIM_CHROME"))
    args=parser.parse_args()
    args.output.mkdir(parents=True,exist_ok=True)
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=args.chromium,args=["--no-sandbox"])
        for width in (1440,1366,390):
            page=browser.new_page(viewport={"width":width,"height":844 if width==390 else 900})
            run(page,args.url,width,args.output)
            page.close()
            print(f"{width}px passed",flush=True)
        browser.close()


if __name__=="__main__":
    main()
