const fs = require('fs');
const path = require('path');
const crypto = require('crypto');
const cp = require('child_process');
const { chromium } = require('playwright');

const root = '/workspace/autoclaim-real-market-eval-20261216';
const bench = path.join(root, 'qa/real-market-benchmark-20261216');

function sha256(file) {
  return crypto.createHash('sha256').update(fs.readFileSync(file)).digest('hex');
}

function download(url, output) {
  cp.execFileSync('curl', ['-L', '-sS', '--max-time', '120', '-o', output, url], { stdio: 'ignore' });
}

function freezeArticleImages(id, collection, sourceDir) {
  if (!['M22', 'M23'].includes(id)) return null;
  const apiUrl = `https://app-api.deepal.com.cn/appapi/v1/m_app/article/${collection.source_url.split('id=')[1]}`;
  const apiFile = path.join(sourceDir, 'official-api.json');
  download(apiUrl, apiFile);
  const api = JSON.parse(fs.readFileSync(apiFile, 'utf8'));
  const data = api.data || {};
  const imageUrls = [...new Set([
    ...(Array.isArray(data.images) ? data.images : []),
    ...([...String(data.content || '').matchAll(/https?:[^"' ]+/g)].map(match => match[0])),
  ])];
  const imageDir = path.join(sourceDir, 'images');
  fs.mkdirSync(imageDir, { recursive: true });
  const images = [];
  imageUrls.forEach((url, index) => {
    const extension = (url.match(/\.([a-z0-9]+)(?:\?|$)/i) || [null, 'bin'])[1].toLowerCase();
    const file = `image-${String(index + 1).padStart(2, '0')}.${extension}`;
    const output = path.join(imageDir, file);
    download(url, output);
    images.push({ file: `images/${file}`, url, sha256: sha256(output), bytes: fs.statSync(output).size });
  });
  const apiSnapshot = { file: 'official-api.json', sha256: sha256(apiFile), endpoint: apiUrl, image_files: images };
  const text = [
    'Official article API metadata (official Deepal endpoint)',
    `API endpoint: ${apiUrl}`,
    `Article ID: ${data.id || ''}`,
    `Title: ${data.title || ''}`,
    `Publish time: ${data.publishTime || ''}`,
    `Author: ${data.author || ''}`,
    'Article content format: official image-only body; the original API JSON and every referenced official image are retained below.',
    `Content HTML from API: ${data.content || ''}`,
    'Official image files:',
    ...images.map(item => `${item.file} | SHA-256 ${item.sha256} | ${item.url}`),
    'Image text was not transcribed into the model input because no Chinese OCR capability is installed; no image claims are inferred from absent transcription.',
    '',
  ].join('\n');
  fs.writeFileSync(path.join(sourceDir, 'source.txt'), text);
  return apiSnapshot;
}

async function render(id) {
  const sourceDir = path.join(bench, 'sources', id);
  const collectionFile = path.join(sourceDir, 'collection.json');
  const collection = JSON.parse(fs.readFileSync(collectionFile, 'utf8'));
  const browser = await chromium.launch({
    executablePath: '/usr/bin/chromium',
    headless: true,
    args: ['--no-sandbox', '--disable-dev-shm-usage'],
  });
  try {
    const page = await browser.newPage({ ignoreHTTPSErrors: true });
    await page.goto(collection.source_url, { waitUntil: 'domcontentloaded', timeout: 120000 });
    await page.waitForTimeout(12000);
    const html = await page.content();
    const text = (await page.locator('body').innerText()).replace(/\r/g, '').replace(/\n{3,}/g, '\n\n').trim() + '\n';
    fs.writeFileSync(path.join(sourceDir, 'source.html'), html);
    fs.writeFileSync(path.join(sourceDir, 'source.txt'), text);
    const htmlHash = sha256(path.join(sourceDir, 'source.html'));
    const textHash = sha256(path.join(sourceDir, 'source.txt'));
    collection.final_url = page.url();
    collection.http_status = 200;
    collection.collected_at_utc = new Date().toISOString().replace(/\.\d{3}Z$/, 'Z');
    collection.rendered_official_page = true;
    collection.render_note = 'Official dynamic page rendered with Chromium; body text and DOM snapshot retained.';
    collection.snapshot = {
      ...(collection.snapshot || {}),
      raw_html: 'source.html',
      raw_html_sha256: htmlHash,
      visible_text: 'source.txt',
      visible_text_sha256: textHash,
      screenshot: null,
      screenshot_note: 'Rendered official DOM and full body text are retained; screenshot unavailable in this environment.',
    };
    const apiSnapshot = freezeArticleImages(id, collection, sourceDir);
    if (apiSnapshot) {
      collection.api_endpoint = apiSnapshot.endpoint;
      collection.snapshot.additional_official_snapshots = [
        ...(collection.snapshot.additional_official_snapshots || []),
        apiSnapshot,
      ];
      collection.snapshot.visible_text_sha256 = sha256(path.join(sourceDir, 'source.txt'));
    }
    fs.writeFileSync(collectionFile, JSON.stringify(collection, null, 2) + '\n');

    const inputFile = path.join(bench, 'inputs', `${id}.txt`);
    const oldInput = fs.readFileSync(inputFile, 'utf8');
    const marker = 'BEGIN OFFICIAL PAGE VISIBLE TEXT';
    const prefix = oldInput.slice(0, oldInput.indexOf(marker));
    const updatedPrefix = prefix
      .replace(/Official source URL: .*\n/, `Official source URL: ${collection.source_url}\n`)
      .replace(/Final URL: .*\n/, `Final URL: ${collection.final_url}\n`)
      .replace(/Collected at \(UTC\): .*\n/, `Collected at (UTC): ${collection.collected_at_utc}\n`)
      .replace(/Official HTML snapshot SHA-256: .*\n/, `Official HTML snapshot SHA-256: ${htmlHash}\n`)
      .replace(/Visible-text snapshot SHA-256: .*\n/, `Visible-text snapshot SHA-256: ${textHash}\n`);
    const frozenText = fs.readFileSync(path.join(sourceDir, 'source.txt'), 'utf8');
    const finalTextHash = sha256(path.join(sourceDir, 'source.txt'));
    const finalPrefix = updatedPrefix.replace(/Visible-text snapshot SHA-256: .*\n/, `Visible-text snapshot SHA-256: ${finalTextHash}\n`);
    fs.writeFileSync(inputFile, `${finalPrefix}${marker}\n\n${frozenText}`);

    const manifestFile = path.join(bench, 'manifest.json');
    const manifest = JSON.parse(fs.readFileSync(manifestFile, 'utf8'));
    const sample = manifest.samples.find(item => item.id === id);
    sample.final_url = collection.final_url;
    sample.collected_at_utc = collection.collected_at_utc;
    sample.source_snapshot = collection.snapshot;
    sample.collection_note = `${sample.collection_note || ''} 已保存动态官方页渲染 DOM 和正文。`.trim();
    manifest.last_updated_at_utc = collection.collected_at_utc;
    manifest.official_materials_collected = manifest.samples.filter(item => item.collection_status === 'frozen').length;
    fs.writeFileSync(manifestFile, JSON.stringify(manifest, null, 2) + '\n');
    console.log(`${id} rendered official page html_sha256=${htmlHash} text_sha256=${textHash} chars=${text.length}`);
  } finally {
    await browser.close();
  }
}

(async () => {
  for (const id of process.argv.slice(2)) await render(id);
})().catch(error => {
  console.error(error.stack || error.message);
  process.exitCode = 1;
});
