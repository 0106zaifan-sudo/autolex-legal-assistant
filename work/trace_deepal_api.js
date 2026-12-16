const { chromium } = require('playwright');

const url = process.argv[2];
if (!url) throw new Error('url required');

(async () => {
  const browser = await chromium.launch({ executablePath: '/usr/bin/chromium', headless: true, args: ['--no-sandbox', '--disable-dev-shm-usage'] });
  try {
    const page = await browser.newPage({ ignoreHTTPSErrors: true });
    page.on('response', async response => {
      const responseUrl = response.url();
      if (!responseUrl.includes('deepal.com.cn')) return;
      const type = response.headers()['content-type'] || '';
      if (!/json|javascript|text|html/i.test(type)) return;
      if (!/api|policy|content|detail|news|official|20260820093/i.test(responseUrl)) return;
      console.log(`RESPONSE ${response.status()} ${type} ${responseUrl}`);
      if (/json|text/i.test(type) && !/\.js(?:\?|$)/i.test(responseUrl)) {
        try {
          const body = await response.text();
          console.log(`BODY ${body.slice(0, 3000).replace(/\s+/g, ' ')}`);
        } catch (_) {}
      }
    });
    await page.goto(url, { waitUntil: 'networkidle', timeout: 120000 }).catch(error => console.log(`GOTO ${error.message}`));
    await page.waitForTimeout(15000);
    console.log(`BODY_TEXT ${(await page.locator('body').innerText()).slice(0, 1000).replace(/\s+/g, ' ')}`);
  } finally {
    await browser.close();
  }
})().catch(error => { console.error(error.stack || error.message); process.exitCode = 1; });
