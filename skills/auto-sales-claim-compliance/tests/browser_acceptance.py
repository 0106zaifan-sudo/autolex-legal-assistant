"""Run against a private workbench with Playwright and Chromium installed."""
import argparse
import json
from pathlib import Path

import pymupdf
from playwright.sync_api import expect, sync_playwright


def review(page):
    page.get_by_role('button', name='开始核验').click()
    expect(page.get_by_role('heading', name='审核结果')).to_be_visible()


def no_report(page):
    expect(page.get_by_role('heading', name='审核结果')).to_have_count(0)
    expect(page.get_by_role('button', name='审核报告')).to_have_count(0)
    expect(page.get_by_role('link', name='下载标注图')).to_have_count(0)


def download(page, label):
    with page.expect_download() as event:
        page.get_by_text(label, exact=True).click()
    item = event.value
    return item.suggested_filename, item.path().read_bytes()


def choose_menu(page, label, option, within=None):
    source = within if within is not None else page
    source.get_by_role('button', name=label, exact=True).click()
    menu = page.get_by_role('listbox')
    expect(menu).to_be_visible()
    menu.get_by_role('option', name=option, exact=True).click()


def show_records(page):
    details = page.locator('details.settings-block').first
    if not details.evaluate('(node) => node.open'):
        details.locator('summary').click()


def check_layout(page):
    assert page.evaluate('document.documentElement.scrollWidth === innerWidth')
    assert page.locator('.car-sketch').evaluate('image => image.complete && image.naturalWidth > 0')
    title = page.get_by_role('heading', name='宣传合规核验', exact=True).bounding_box()
    art = page.locator('.car-sketch').bounding_box()
    assert title and art and title['x'] + title['width'] <= art['x'] + 1


def open_evidence(page, quote):
    card = page.locator('.clear-recommendation').filter(has=page.locator('h4', has_text=quote)).first
    details = card.locator('details.clear-evidence-details')
    if not details.evaluate('(node) => node.open'):
        details.locator('summary').click()
    return card


def review_text(page, output, name):
    page.get_by_role('button', name='载入示例').click()
    review(page)
    expect(page.get_by_text('建议这样调整').first).to_be_visible()
    assert page.locator('.review-aside').count() == 0
    assert page.locator('.review-overview').count() == 0
    assert page.locator('.clear-recommendation').count() == 4
    assert float(page.locator('.clear-suggestion p').first.evaluate('(node) => getComputedStyle(node).fontSize.replace("px", "")')) >= 18
    page.screenshot(path=output / f'{name}-text-review.png', full_page=True, animations='disabled')
    page.get_by_label('宣传文案').fill('CLTC续航800公里')
    no_report(page)
    review(page)
    page.get_by_role('textbox', name='材料编号', exact=True).fill('EDIT-01')
    no_report(page)
    review(page)
    choose_menu(page, '投放渠道', '销售话术')
    no_report(page)
    review(page)
    page.get_by_label('车型 / 配置').fill('测试车型')
    no_report(page)

    show_records(page)
    facts = page.get_by_role('group', name='事实 1', exact=True)
    records = page.get_by_role('group', name='材料 1', exact=True)
    facts.get_by_label('适用车型').fill('测试车型')
    records.get_by_label('适用车型').fill('测试车型')
    review(page)
    open_evidence(page, 'CLTC续航800公里')
    expect(page.get_by_text('数值冲突 · 待人工复核', exact=True).first).to_be_visible()
    show_records(page)
    facts.get_by_label('数值（公里）').fill('800')
    no_report(page)
    review(page)
    open_evidence(page, 'CLTC续航800公里')
    expect(page.get_by_text('数值一致 · 证明材料待核验', exact=True).first).to_be_visible()
    show_records(page)
    page.get_by_role('button', name='添加事实').click()
    no_report(page)
    second = page.get_by_role('group', name='事实 2', exact=True)
    second.get_by_label('事实编号').fill('FACT-01')
    review_error = page.get_by_role('button', name='开始核验')
    review_error.click()
    expect(page.get_by_role('alert')).to_contain_text('编号不能重复')
    choose_menu(page, '指标', '价格', within=second)
    expect(second.get_by_label('数值（元）')).to_be_visible()
    page.get_by_role('button', name='删除事实 2').click()
    review(page)
    show_records(page)
    page.get_by_role('button', name='添加材料').click()
    no_report(page)
    second_record = page.get_by_role('group', name='材料 2', exact=True)
    second_record.get_by_label('完整主张引文').fill('CLTC续航800公里')
    second_record.get_by_label('材料类型').fill('补充检测报告')
    review(page)
    open_evidence(page, 'CLTC续航800公里')
    expect(page.get_by_text('已登记：DOC-01、DOC-02', exact=False)).to_be_visible()
    show_records(page)
    page.get_by_role('button', name='删除材料 1').click()
    no_report(page)
    review(page)
    name, body = download(page, 'JSON')
    report = json.loads(body)
    assert report['material_id'] == 'EDIT-01' and report['material_filename'] is None
    assert [entry['id'] for entry in report['evidence']] == ['DOC-02']
    assert report['product_facts'][0]['value'] == 800 and report['report_id'] in name

    page.get_by_text('百炼模型与授权', exact=False).first.click()
    page.get_by_label('千问主张抽取').check()
    no_report(page)
    page.get_by_label('千问主张抽取').uncheck()


def review_visual(page, output, name):
    page.get_by_role('button', name='图片 / 图文 PDF').click()
    no_report(page)
    page.get_by_role('button', name='载入示例').click()
    review(page)
    expect(page.get_by_role('img', name='第 1 页风险标注')).to_be_visible()
    first = page.locator('.clear-recommendation').filter(has=page.locator('h4', has_text='全自动驾驶')).first
    second = page.locator('.clear-recommendation').filter(has=page.locator('h4', has_text='CLTC续航800公里')).first
    focus = page.locator('.focus-box')
    expect(page.locator('.clear-recommendation')).to_have_count(4)
    expect(first.get_by_text('建议这样调整')).to_be_visible()
    expect(first.get_by_role('button', name='复制 F-001 修改建议')).to_be_visible()
    expect(focus).to_have_count(1)
    first_y = focus.get_attribute('y')
    second.get_by_role('link', name='定位原文').click()
    expect(focus).not_to_have_attribute('y', first_y)
    # On mobile the preview and evidence card are vertically stacked. Assert
    # the source is visible immediately after "定位原文", BEFORE opening a
    # different card's details (which naturally scrolls back to the card).
    expect(focus).to_be_in_viewport()
    open_evidence(page, 'CLTC续航800公里')
    expect(page.get_by_text('数值冲突 · 待人工复核', exact=True).first).to_be_visible()
    check_layout(page)
    page.screenshot(path=output / f'{name}-review.png', full_page=True, animations='disabled')
    page.get_by_role('button', name='原图', exact=True).click()
    expect(page.get_by_role('img', name='第 1 页原图')).to_be_visible()
    expect(focus).to_have_count(0)
    first.get_by_role('link', name='定位原文').click()
    expect(focus).to_have_count(1)
    choose_menu(page, '风险筛选', '高优先级')
    expect(page.locator('.clear-recommendation')).to_have_count(1)
    json_name, body = download(page, 'JSON')
    html_name, html = download(page, '审核报告')
    png_name, png = download(page, '下载标注图')
    report = json.loads(body)
    assert report['finding_count'] == report['visual_review']['located_findings'] == 4
    assert all(report['report_id'] in filename for filename in (json_name, html_name, png_name))
    for expected in (report['report_id'], report['material_filename'], '风险提示', '待补材料', '人工核验结论'):
        assert expected in html.decode()
    assert png.startswith(b'\x89PNG')
    if name == 'desktop':
        (output / 'example-report.html').write_bytes(html)
    page.get_by_role('button', name='移除文件').click()
    no_report(page)


def review_uploads(page):
    with pymupdf.open() as doc:
        first = doc.new_page(width=600, height=240)
        first.insert_text((50, 75), 'CLTC续航800公里', fontname='china-s', fontsize=24)
        second = doc.new_page(width=330, height=600)
        second.insert_text((40, 280), '终身免费升级', fontname='china-s', fontsize=24)
        pdf = doc.tobytes()
    page.get_by_label('上传审核材料').set_input_files({'name':'两页海报.pdf','mimeType':'application/pdf','buffer':pdf})
    review(page)
    page.locator('.clear-recommendation').filter(has=page.locator('h4', has_text='终身免费')).first.get_by_role('link', name='定位原文').click()
    expect(page.get_by_role('button', name='查看页码')).to_contain_text('第 2 页')
    expect(page.get_by_role('img', name='第 2 页风险标注')).to_be_visible()
    expect(page.locator('.focus-box')).to_have_count(1)
    page.get_by_label('上传审核材料').set_input_files({'name':'替换海报.pdf','mimeType':'application/pdf','buffer':pdf})
    no_report(page)
    review(page)
    _, body = download(page, 'JSON')
    assert json.loads(body)['material_filename'] == '替换海报.pdf'
    page.get_by_role('button', name='文字材料').click()
    no_report(page)
    page.get_by_label('上传审核材料').set_input_files({
        'name':'新文案.txt','mimeType':'text/plain','buffer':'欢迎到店试驾。'.encode(),
    })
    review(page)
    _, body = download(page, 'JSON')
    report = json.loads(body)
    assert report['material_filename'] == '新文案.txt' and not report['findings']


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--url', default='http://127.0.0.1:8502')
    parser.add_argument('--chromium')
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path=args.chromium)
        for name, width, height in [('desktop', 1440, 960), ('mobile', 390, 844)]:
            page = browser.new_page(viewport={'width': width,'height': height},
                                    is_mobile=name == 'mobile', has_touch=name == 'mobile',
                                    accept_downloads=True)
            errors = []
            page.on('pageerror', lambda error: errors.append(str(error)))
            page.goto(args.url)
            expect(page.get_by_role('heading', name='宣传合规核验', exact=True)).to_be_visible()
            check_layout(page)
            page.screenshot(path=args.output / f'{name}-home.png', animations='disabled')
            page.get_by_role('button', name='投放渠道').focus()
            page.keyboard.press('Enter')
            expect(page.get_by_role('listbox')).to_be_visible()
            page.keyboard.press('Escape')
            expect(page.get_by_role('listbox')).to_have_count(0)
            review_text(page, args.output, name)
            review_visual(page, args.output, name)
            review_uploads(page)
            assert not errors, errors
            page.close()
            print(f'{name} {width}×{height}: forms, invalidation, PDF focus, uploads and downloads passed')
        browser.close()


if __name__ == '__main__':
    main()
