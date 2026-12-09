"""Browser acceptance against a real, local-only AutoClaim service."""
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


def run(page, url, width, out):
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.goto(url)
    service_card = page.locator(".service-message")
    expect(service_card).to_be_visible()
    expect(page.locator(".welcome")).to_have_count(0)
    assert service_card.get_by_role("button").count() == 3
    assert "compliance-landscape-" in page.locator(".chat-shell").evaluate(
        "e => getComputedStyle(e, '::before').backgroundImage")
    screen = lambda name: page.screenshot(path=out / f"{width}-{name}.png")
    screen("welcome")
    service_card.get_by_role("button", name="宣传材料合规审核").click()
    expect(service_card).to_have_count(0)
    expect(page.locator(".turn").last).to_contain_text("请发来宣传原文")
    prompt = page.get_by_label("对话输入")
    picker = page.get_by_label("上传文件")
    def send(text):
        prompt.fill(text)
        page.get_by_role("button", name="发送", exact=True).click()
    def chat(text):
        with page.expect_response(lambda r:r.url.endswith("/api/chat")) as event:
            send(text)
        assert event.value.ok, event.value.text()
        return event.value.json()
    def review(text):
        response = chat(text)
        assert response["type"] == "review", response
        expect(page.locator(".report-card").last).to_contain_text("宣传合规审核报告")
        return response
    def upload(name, data, role="material", mime="text/plain"):
        button_name = {
            "material": "上传宣传材料",
            "product_fact_files": "添加产品资料",
            "evidence_files": "添加证明材料",
        }[role]
        with page.expect_file_chooser() as chooser:
            page.get_by_role("button", name=button_name).click()
        chooser.value.set_files({"name":name,"mimeType":mime,"buffer":data})
        expect(page.get_by_label("已添加材料")).to_contain_text(name)
    def open_sidebar():
        if width < 700:
            page.get_by_role("button", name="打开工作台").click()
            expect(page.locator(".workspace-sidebar")).to_have_class("workspace-sidebar is-open")
    def create_new_chat():
        open_sidebar()
        page.get_by_role("button", name="新对话", exact=True).click()
    def restore_first_chat():
        open_sidebar()
        page.locator(".history-list button").first.click()
    def open_report():
        page.locator(".report-card").last.click()
        expect(page.get_by_role("dialog", name="审核报告")).to_be_visible()
        assert page.locator(".report-panel").evaluate("e=>e.getBoundingClientRect().width / innerWidth") > 0.95
    def close_report():
        page.get_by_role("button",name="返回对话").click()
    def download(label):
        with page.expect_download() as event:
            page.get_by_text(label,exact=True).click()
        return Path(event.value.path()).read_bytes()

    upload("ad.txt","真正的全自动驾驶".encode())
    received = chat("")
    assert received["type"] == "clarification" and received["received"]["material"]
    expect(page.locator(".turn").last).to_contain_text("已收到材料")
    expect(page.locator(".report-card")).to_have_count(0)
    first_turn = review("请审核")
    assert first_turn["case_id"] == received["case_id"] and first_turn["report_token"]
    snapshot = first_turn["review"]
    assert snapshot["report"]["material_filename"] == "ad.txt"
    open_report()
    substantive = [c for c in snapshot["report"]["claims"]
                   if any(i["type"] in ("wording_risk", "fact_conflict") for i in c["issues"])]
    expect(page.get_by_role("heading", name="宣传合规审核报告")).to_be_visible()
    expect(page.get_by_role("tab")).to_have_count(0)
    expect(page.locator(".decision-item")).to_have_count(len(substantive))
    visible_report = page.locator(".report-panel").inner_text()
    assert "修改建议" not in visible_report
    assert "业务审核意见" not in visible_report
    assert "法务审查依据" not in visible_report
    assert "证据不足" not in visible_report
    assert "C-001" not in visible_report
    if substantive:
        expect(page.get_by_text("对应原文").first).to_be_visible()
        expect(page.get_by_text("法律风险").first).to_be_visible()
        expect(page.locator(".decision-sourcequote mark").first).to_have_text(
            substantive[0]["quote"])
        if substantive[0]["legal_bases"]:
            expect(page.get_by_text("相关依据").first).to_be_visible()
    assert snapshot["reports"]["business_brief"] == snapshot["reports"]["legal_detailed"]
    assert download("导出审核报告").decode() == snapshot["reports"]["legal_detailed"]
    assert json.loads(download("原始数据")) == snapshot["report"]
    close_report()
    # New conversation must clear the previous case and restore without
    # sharing credentials, material selection or report authorization.
    create_new_chat()
    expect(page.locator(".report-card")).to_have_count(0)
    expect(page.locator(".turn")).to_have_count(0)
    expect(page.locator(".service-message")).to_be_visible()
    page.get_by_role("button",name="真正的全自动驾驶",exact=False).count()  # history list exists
    page.locator(".history-list button").first.click()
    expect(page.locator(".report-card")).to_have_count(1)
    expect(page.get_by_label("已添加材料")).to_have_count(0)
    expect(page.locator(".turn").last).to_contain_text("审核完成")
    # A fresh session must never inherit the last report.
    create_new_chat()
    page.get_by_role("button",name="宣传材料合规审核").first.click()
    expect(page.locator(".report-card")).to_have_count(0)
    # A real, high-priority wording issue must be prominent by default.
    priority = review("请审核：本车绝对安全，零事故保障！")["review"]
    high_wording = [c for c in priority["report"]["claims"]
                    if c["risk"] == "high"
                    and any(i["type"] == "wording_risk" for i in c["issues"])]
    assert high_wording, priority["report"]["claims"]
    open_report()
    expect(page.locator(".decision-item")).to_have_count(len(high_wording))
    expect(page.locator(".decision-sourcequote mark").first).to_have_text(high_wording[0]["quote"])
    expect(page.get_by_text("法律风险").first).to_be_visible()
    expect(page.get_by_text("相关依据").first).to_be_visible()
    assert "证据不足" not in page.locator(".report-panel").inner_text()
    assert "C-001" not in page.locator(".report-panel").inner_text()
    close_report()
    for model, config, standard, conflict in [
        ("星海","远行版","CLTC",1), ("星海","远行版","WLTC",0),
        ("星海","基础版","CLTC",0), ("其他车型","远行版","CLTC",0)
    ]:
        upload("配置表.txt",f"车型：{model}\n配置：{config}\n测试工况：{standard}\n续航里程：620公里".encode(),"product_fact_files")
        turn=review("请审核：车型：星海\n配置：远行版\nCLTC续航650公里。")
        assert turn["case_id"] != first_turn["case_id"] and turn["report_card"]["supersedes_report_id"] is None
        report=turn["review"]["report"]
        assert report["assessment"]["outcome_counts"]["fact_conflict"] == conflict
        assert report["extracted_facts"][0]["value"] == 620
        assert report["claims"][0]["evidence_relations"][0]["filename"] == "配置表.txt"
    upload("证明.txt","测试记录".encode(),"evidence_files")
    revision=review("根据新增材料重新核验")
    updated=revision["review"]["report"]
    assert revision["case_id"] == turn["case_id"]
    assert revision["report_card"]["supersedes_report_id"] == report["report_id"]
    assert revision["report_token"] != turn["report_token"]
    assert {a["filename"] for a in updated["attachments"]} == {"配置表.txt", "证明.txt"}
    assert updated["report_id"] != report["report_id"]
    assert any(a["role"]=="evidence" for a in updated["attachments"])
    page.locator(".report-card").first.click()
    expect(page.locator(".decision-source")).to_contain_text("历史报告")
    expect(page.get_by_role("button",name="原始数据")).to_have_count(0)
    close_report()
    clean=review("请审核：该车支持L2组合驾驶辅助，驾驶员须观察道路并随时接管。")["review"]
    assert not clean["report"]["attachments"]
    open_report()
    expect(page.locator(".decision-item")).to_have_count(0)
    close_report()
    png=io.BytesIO()
    Image.new("RGB",(200,120),"white").save(png,format="PNG")
    upload("poster.png",png.getvalue(),mime="image/png")
    send("请审核")
    expect(page.get_by_role("alert")).to_be_visible()
    pdf=urlopen(url+"/api/demo.pdf").read()
    data=page.evaluate_handle("""bytes => {const dt=new DataTransfer();dt.items.add(new File([new Uint8Array(bytes)],'ad.pdf',{type:'application/pdf'}));return dt}""",list(pdf))
    page.locator(".composer").dispatch_event("drop",{"dataTransfer":data})
    pdf_report=review("请审核")["review"]
    screen("chat")
    open_report()
    located = page.get_by_text("定位原图",exact=True)
    if located.count():
        located.first.click()
        expect(page.locator(".focus-box").first).to_be_visible()
    assert download("下载标注图") == base64.b64decode(pdf_report["pages"][0]["marked_png"])
    assert pdf_report["report"]["visual_review"]["located_findings"]>0
    page.locator(".report-panel").evaluate("e=>e.scrollTop=0")
    screen("report")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    assert page.locator(".report-panel").evaluate("e=>e.scrollWidth<=e.clientWidth+1"), page.locator(".report-panel").evaluate("e=>[...e.querySelectorAll('*')].filter(n=>n.getBoundingClientRect().right>innerWidth).slice(0,12).map(n=>[n.className,Math.round(n.getBoundingClientRect().width)])")
    close_report()
    send("为什么需要驾驶员接管？")
    expect(page.locator(".turn").last).to_contain_text("自由法律咨询暂不可用")
    forged = page.request.post(url+"/api/chat", headers={"X-AutoClaim-Chat":"1"}, data={
        "message":"解释一下报告", "case_id":revision["case_id"], "report_token":first_turn["report_token"]})
    assert forged.status == 409 and forged.json()["error"]["code"] == "case_mismatch"
    page.reload()
    expect(page.locator(".service-message")).to_be_visible()
    expect(page.locator(".welcome")).to_have_count(0)
    expect(page.locator(".turn")).to_have_count(0)
    assert not errors,errors


def run_model(page, url, width, out):
    page.goto(url)
    picker = page.locator(".service-message")
    expect(picker).to_be_visible()
    picker.get_by_role("button",name="汽车宣传法律问题咨询").click()
    prompt = page.get_by_label("对话输入")
    expect(prompt).to_be_focused()
    assert page.locator(".composer .chat-disclosure").count() == 0  # no noisy repeated fine print
    assert page.get_by_label("授权本轮问题及可用咨询历史发送至百炼").count() == 0
    case_consent = page.get_by_label("使用当前报告回答")
    def chat(text, *, context=False):
        prompt.fill(text)
        if context:
            expect(case_consent).to_be_visible()
            case_consent.check()
        with page.expect_response(lambda r:r.url.endswith("/api/chat")) as event:
            prompt.press("Enter")
        assert event.value.ok, event.value.text()
        data = event.value.json()
        expect(page.locator(".turn").last).to_contain_text(
            data["answer"]["analysis"] if data["type"]=="answer" else data["reply"])
        return data

    query = "汽车广告写全国销量第一需要什么依据？"
    first=chat(query)
    assert first["source"]=="cloud_model" and first["answer"]["sources"][0]["id"]=="AD-11"
    assert "上一轮" in chat("那只写去年可以吗？")["answer"]["analysis"]
    initial=chat("请审核：真正的全自动驾驶")
    assert initial["type"]=="review"
    assert chat("请解释当前报告")["model_status"]=="case_consent_required"
    answer=chat("请解释当前报告",context=True)
    assert answer["answer"]["report_id"]==initial["report_card"]["report_id"]
    page.locator(".turn").last.locator(".chat-sources summary").click()
    expect(page.locator(".turn").last.get_by_role("link")).to_be_visible()
    page.screenshot(path=out / f"{width}-mock-provider.png")
    page.get_by_role("button",name="切换服务").click()
    expect(page.locator(".service-message")).to_be_visible()
    page.locator(".service-message").get_by_role("button",name="产品事实与证据核验").click()
    expect(page.locator(".service-message")).to_have_count(0)
    page.get_by_role("button",name="开启新案件或独立咨询").click()
    expect(page.locator(".service-message")).to_be_visible()
    page.locator(".service-message").get_by_role("button",name="汽车宣传法律问题咨询").click()
    expect(prompt).to_be_focused()
    clean=chat(query)
    assert clean["case_id"] is None and clean["answer"]["report_id"] is None
    assert "上一轮" not in clean["answer"]["analysis"]


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--url",default="http://127.0.0.1:8502")
    parser.add_argument("--output",type=Path,default=Path("/tmp/autoclaim-browser"))
    parser.add_argument("--chromium",default=os.getenv("AUTOCLAIM_CHROME"))
    args=parser.parse_args()
    args.output.mkdir(parents=True,exist_ok=True)
    from socket import socket
    with socket() as sock:
        sock.bind(("127.0.0.1",0))
        port=sock.getsockname()[1]
    fixture_url=f"http://127.0.0.1:{port}"
    fixture=Path(__file__).with_name("mock_provider_service.py")
    with subprocess.Popen([sys.executable,str(fixture),str(port)]) as mock_service:
        try:
            for _ in range(50):
                try:
                    with urlopen(fixture_url+"/api/chat/settings",timeout=1) as response:
                        assert json.load(response)["legal_chat_configured"]
                    break
                except OSError:
                    time.sleep(.1)
            with sync_playwright() as pw:
                browser=pw.chromium.launch(executable_path=args.chromium,args=["--no-sandbox"])
                for width in (1440,1366,390):
                    viewport={"width":width,"height":844 if width==390 else 900}
                    with browser.new_context(viewport=viewport) as context:
                        run(context.new_page(),args.url,width,args.output)
                    with browser.new_context(viewport=viewport) as context:
                        run_model(context.new_page(),fixture_url,width,args.output)
                    print(f"{width}px passed (offline + mock provider)",flush=True)
                browser.close()
        finally:
            mock_service.terminate()


if __name__=="__main__":
    main()
