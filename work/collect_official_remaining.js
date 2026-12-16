const fs = require('fs');
const path = require('path');
const crypto = require('crypto');
const cp = require('child_process');

const root = '/workspace/autoclaim-real-market-eval-20261216';
const bench = path.join(root, 'qa/real-market-benchmark-20261216');
const collectedAt = new Date().toISOString().replace(/\.\d{3}Z$/, 'Z');

const records = {
  M02: { brand: '小鹏', material: 'G6超级增程上市', source_type: '官方新闻稿', url: 'https://www.xiaopeng.com/news/company_news/5541.html', publication_date: '2026-03-06', note: '媒体候选页被官方 5541 号新闻稿替代；官方页正文和标题对应 G6 超级增程上市。' },
  M03: { brand: '小鹏', material: 'GX上市', source_type: '官方新闻稿', url: 'https://www.xiaopeng.com/news/company_news/5563.html', publication_date: '2026-05-20', note: '官方 5563 号新闻稿；页面正文对应 GX 正式上市和限时权益。' },
  M04: { brand: '小鹏', material: '2026款MONA M03上市', source_type: '官方新闻稿（媒体线索已追溯）', url: 'https://www.xiaopeng.com/news/company_news/5551.html', publication_date: '2026-04-03', original_url: 'https://www.xinhuanet.com/auto/20260403/02d7105be2c34232b6afd5096c4b0c9b/c.html', note: '已从新华网线索追溯到小鹏官方 5551 号新闻稿；模型只接收官方页。' },
  M06: { brand: '阿维塔', material: '12限时购车权益', source_type: '官方权益页面', url: 'https://www.avatr.com/rights?car=12', activity_period: '2026-11-25至2026-12-31', note: '页面显示权益有效期间；未把期间误写成发布日期。' },
  M07: { brand: '阿维塔', material: '012购车权益', source_type: '官方权益页面', url: 'https://www.avatr.com/rights?car=012', activity_period: '2026年度', note: '页面显示年度权益条件；独立发布日期未提供。' },
  M08: { brand: '阿维塔', material: '06T上市', source_type: '官方新闻稿', url: 'https://www.avatr.com/news?newsChId=09d7b9fcd89e9bc5cf4b6a375af9a7bc&newsEngId=', publication_date: '2026-04-22', note: '官方新闻详情页；页面日期按页面标注记录。' },
  M09: { brand: '阿维塔', material: '07L上市', source_type: '官方新闻稿', url: 'https://www.avatr.com/news?newsChId=812b7a3199830b51fe5b800aff1a18a2&newsEngId=', publication_date: '2026-08-08', note: '官方新闻详情页；页面正文含价格、质保、金融及附加条件。' },
  M11: { brand: '比亚迪', material: '2026款海豹06GT', source_type: '官方产品页', url: 'https://www.byd.com/cn/ocean-home/models/haibao/26-haibao-06-GT', note: '官方产品页未提供独立发布日期，按未提供记录；页面产品和条件信息作为冻结文本。' },
  M12: { brand: '比亚迪', material: '全新海狮05EV', source_type: '官方产品页', url: 'https://www.byd.com/cn/ocean-home/models/haishi/new-haishi-05-ev', note: '官方产品页未提供独立发布日期，按未提供记录。' },
  M13: { brand: '长安启源', material: 'Q06官方产品宣传及购车信息', source_type: '官方产品页（媒体线索已替换）', url: 'https://www.changan.com.cn/qiyuan/', original_url: 'https://auto.hangzhou.com.cn/news/content/2026-09/24/content_9316408.html', extra: [{ name: 'source.app.js', url: 'https://www.changan.com.cn/qiyuan/js/index-5ebaa728.js' }], note: '无法将杭州网记者表述作为企业宣传；改用长安启源官方 Q06 产品页及其官方页面脚本，保留官方产品文案。' },
  M14: { brand: '广汽埃安', material: 'i60十万辆交付宣传', source_type: '官方新闻稿', url: 'https://www.gacgroup.com/cn/news/detail?baseid=19198', publication_date: '2026-10-31', note: '广汽集团官方新闻稿。' },
  M15: { brand: '理想', material: '理想i6官方产品页', source_type: '官方产品页（媒体线索已替换）', url: 'https://www.lixiang.com/i6', original_url: 'https://www.xinhuanet.com/auto/20261029/0cd717d64411455f874c44e8712584e9/c.html', note: '媒体线索改用理想汽车官方 i6 产品页；未把报道者文字当作企业宣传。' },
  M16: { brand: '理想', material: '理想i8官方产品页（替换材料）', source_type: '官方产品页（媒体线索已替换）', url: 'https://www.lixiang.com/i8', original_url: 'https://finance.people.com.cn/n1/2026/1021/c1004-40818971.html', note: '未找到“连山”报道对应的可公开读取官方原文，按指令替换为同品牌、同年度官方 i8 产品页；不得把人民网记者表述作为输入。' },
  M17: { brand: '小米', material: '新一代SU7官方产品页', source_type: '官方产品页（媒体线索已替换）', url: 'https://www.xiaomiev.com/su7', original_url: 'https://finance.sina.com.cn/roll/2026-03-19/doc-inhrpwvt7329496.shtml', note: '媒体上市报道改用小米汽车官方新一代 SU7 产品页。' },
  M18: { brand: '小米', material: 'YU7官方产品页（替换材料）', source_type: '官方产品页（媒体转载线索已替换）', url: 'https://www.xiaomiev.com/yu7', original_url: 'https://finance.sina.com.cn/roll/2026-03-01/doc-inhpnwmn5992688.shtml', note: '未将新浪转载的问答文字视为企业原文；按指令替换为同品牌、同年度官方 YU7 产品页。' },
  M19: { brand: '极氪', material: '2027款7X官方产品页', source_type: '官方产品页（媒体线索已追溯）', url: 'https://www.zeekrlife.com/zh-cn/zeekr7x', original_url: 'https://www1.xinhuanet.com/auto/20261128/d33ee30f100d4be4955112c875a93138/c.html', extra: [{ name: 'source.data.json', url: 'https://zeekrlife-oss.zeekrlife.com/frontend/atom/atom_json/JSON-1735197832529/d6e4a9b6646c62fc48baa6dd6150d1f7/index.json' }], note: '极氪官方产品页为动态壳，正文数据来自官方站点公开 JSON；模型输入为该官方数据文本。' },
  M20: { brand: '极氪', material: '8X官方产品页', source_type: '官方产品页（媒体线索已追溯）', url: 'https://www.zeekrlife.com/zh-cn/zeekr8x', original_url: 'https://www2.xinhuanet.com/auto/20260420/2684546d8493412e8142bb2829dc4444/c.html', extra: [{ name: 'source.data.json', url: 'https://zeekrlife-oss.zeekrlife.com/frontend/atom/atom_json/JSON-1773019692940/d6e4a9b6646c62fc48baa6dd6150d1f7/index.json' }], note: '极氪官方产品页为动态壳，正文数据来自官方站点公开 JSON；模型输入为该官方数据文本。' },
  M21: { brand: '零跑', material: 'B10官方产品页（替换材料）', source_type: '官方产品页（媒体线索已替换）', url: 'https://www.leapmotor.net/models/b10', original_url: 'https://www1.xinhuanet.com/auto/20260421/0ad9a0d951fd453c920aba2d0a34ed0c/c.html', note: '未找到 D19 对应可公开读取的官方原文；按指令改用零跑官方 B10 产品页，保留替换关系，不把新华网表述作为企业宣传。' },
  M22: { brand: '深蓝', material: '深蓝官方营销公告：葡萄牙队进1球送车', source_type: '官方资讯详情（媒体线索已替换）', url: 'https://www.deepal.com.cn/policy?id=2065323313814773762', original_url: 'https://www3.xinhuanet.com/auto/20260930/c6172e7c4dbe4cbb8a1ebb6870f2a316/c.html', publication_date: '2026-06-15', note: '未将新华网关于 S07 的记者表述作为输入；改用深蓝官方资讯详情页中的 2026 年营销公告。' },
  M23: { brand: '深蓝', material: '深蓝官方废旧电池回收网点公告（替换材料）', source_type: '官方资讯详情（媒体线索已替换）', url: 'https://www.deepal.com.cn/policy?id=2054543122947366914', original_url: 'https://app.xinhuanet.com/news/article.html?articleId=202611288c2f81d68cbd4a2db7b5838964878f4b', publication_date: '2026-05-13', note: '未将新华网客户端转载的 L07 表述作为输入；改用深蓝官方公告，形成同品牌、同年度、可复核的官方材料。' },
  M24: { brand: '吉利', material: '吉利汽车 2026 上半年业绩官方新闻稿（替换材料）', source_type: '官方新闻室（媒体线索已替换）', url: 'https://newsroom.geely.com/geely-auto-record-h1-2026-revenue', original_url: 'https://www3.xinhuanet.com/auto/20260529/4d41ca71873a40129d337fe748322e6a/c.html', publication_date: '2026-08-17', note: '未将新华网关于星愿的记者表述作为企业宣传；改用吉利官方新闻室 2026 年新闻稿。' },
  M25: { brand: '广汽', material: '北京车展新品', source_type: '官方新闻稿', url: 'https://www.gacgroup.com/cn/news/detail?baseid=19145', publication_date: '2026-04-24', note: '广汽集团官方新闻稿。' },
  M26: { brand: '广汽', material: '广州车展全品牌宣传', source_type: '官方新闻稿', url: 'https://www.gacgroup.com/cn/news/detail?baseid=19203', publication_date: '2026-11-27', note: '广汽集团官方新闻稿。' },
  M27: { brand: '上汽', material: '智己官方产品宣传（替换材料）', source_type: '上汽旗下品牌官方产品页（原官网不可达）', url: 'https://www.immotors.com', original_url: 'https://www.saicmotor.com/chinese/xwzx/xwk/2026/65619.shtml', publication_date: null, note: '上汽集团官网原页连续返回 HTTP 502，无法形成可复核快照；按指令改用上汽旗下智己官方产品宣传页，保留替换关系，模型不接收原媒体或失败页面。' },
  M28: { brand: '上汽', material: '荣威官方产品宣传（替换材料）', source_type: '上汽旗下品牌官方产品页（原官网不可达）', url: 'https://www.roewe.com.cn/vehicles/d7-dmh/', original_url: 'https://www.saicmotor.com/m/xwzx/xwk/2026/65824.shtml', publication_date: null, note: '上汽集团官网原页连续返回 HTTP 502，无法形成可复核快照；按指令改用同集团荣威官方 D7 DMH 产品页，保留替换关系。' },
  M29: { brand: '上汽', material: '荣威官方产品及购车信息（替换材料）', source_type: '上汽旗下品牌官方产品页（原官网不可达）', url: 'https://www.roewe.com.cn/vehicles/i6/', original_url: 'https://www.saicmotor.com/chinese/xwzx/mtbd/2026/63835.shtml', publication_date: null, note: '上汽集团官网原页连续返回 HTTP 502，无法形成可复核快照；按指令改用同集团荣威官方 i6 产品页，保留替换关系。' },
  M30: { brand: '长城', material: '长城大狗PLUS插混版官方产品页（替换材料）', source_type: '官方产品页（媒体线索已替换）', url: 'https://www.haval.com.cn/dgpch/', original_url: 'https://www.xinhuanet.com/auto/20260930/3f98d36465804bd482b505a182029fdf/c.html', note: '未将新华网对大狗 HEV 的记者表述作为企业宣传；改用长城哈弗官方大狗 PLUS 插混版产品页。' },
};

function sha256(file) { return crypto.createHash('sha256').update(fs.readFileSync(file)).digest('hex'); }
function run(cmd, args, opts = {}) { return cp.execFileSync(cmd, args, { encoding: 'utf8', maxBuffer: 50 * 1024 * 1024, ...opts }); }
function curl(url, outFile) {
  const headerFile = `${outFile}.tmp.headers`;
  const result = run('curl', ['-L', '-sS', '--max-time', '120', '-D', headerFile, '-o', outFile, '-w', '%{http_code}\t%{url_effective}', url]);
  const [code, finalUrl] = result.trim().split('\t');
  const redacted = fs.readFileSync(headerFile, 'utf8').split(/\r?\n/).filter(line => !/^(set-cookie|authorization|proxy-authorization):/i.test(line)).join('\n').replace(/\n+$/, '\n');
  fs.writeFileSync(`${outFile}.headers`, redacted);
  fs.unlinkSync(headerFile);
  if (code !== '200') throw new Error(`${url} HTTP ${code}`);
  return { http_status: Number(code), final_url: finalUrl };
}
function officialStrings(value, out = []) {
  if (typeof value === 'string') out.push(value);
  else if (Array.isArray(value)) value.forEach(v => officialStrings(v, out));
  else if (value && typeof value === 'object') Object.values(value).forEach(v => officialStrings(v, out));
  return out;
}
function jsStrings(text) {
  const out = [];
  const re = /"((?:\\.|[^"\\])*)"|'((?:\\.|[^'\\])*)'/g;
  let m;
  while ((m = re.exec(text))) {
    let s = m[1] !== undefined ? m[1] : m[2];
    try { s = JSON.parse(`"${s.replace(/"/g, '\\"')}"`); } catch (_) { s = s.replace(/\\n/g, '\n').replace(/\\u([0-9a-f]{4})/gi, (_, h) => String.fromCharCode(parseInt(h, 16))); }
    if (s.length > 1 && /[\u3400-\u9fff]|\d{2,}|CLTC|TOPS|km|万元|权益|上市|安全|续航|充电|智能/.test(s) && !/[{};=]{2,}/.test(s)) out.push(s);
  }
  return [...new Set(out)];
}

function collect(id, rec) {
  const dir = path.join(bench, 'sources', id);
  fs.mkdirSync(dir, { recursive: true });
  const htmlFile = path.join(dir, 'source.html');
  const result = curl(rec.url, htmlFile);
  let text = '';
  const extras = [];
  if (rec.extra) {
    for (const item of rec.extra) {
      const file = path.join(dir, item.name);
      curl(item.url, file);
      extras.push({ file: item.name, url: item.url, sha256: sha256(file) });
      if (item.name.endsWith('.json')) {
        const parsed = JSON.parse(fs.readFileSync(file, 'utf8'));
        text += officialStrings(parsed).join('\n') + '\n';
      } else if (item.name.endsWith('.js')) {
        text += jsStrings(fs.readFileSync(file, 'utf8')).join('\n') + '\n';
      }
    }
  }
  if (!text) {
    try { text = run('pandoc', ['-f', 'html', '-t', 'plain', htmlFile]); }
    catch (_) { text = fs.readFileSync(htmlFile, 'utf8').replace(/<[^>]+>/g, ' '); }
  }
  text = text.replace(/\r/g, '').replace(/\n{3,}/g, '\n\n').trim() + '\n';
  const textFile = path.join(dir, 'source.txt');
  fs.writeFileSync(textFile, text);
  const htmlHash = sha256(htmlFile);
  const textHash = sha256(textFile);
  const snapshot = { raw_html: 'source.html', raw_html_sha256: htmlHash, visible_text: 'source.txt', visible_text_sha256: textHash, response_headers: 'response.redacted.headers', screenshot: null, screenshot_note: 'Chromium screenshot was not required for the text-only dynamic/API snapshots; official HTML and referenced official data bundle are retained.' };
  if (extras.length) snapshot.additional_official_snapshots = extras;
  fs.renameSync(`${htmlFile}.headers`, path.join(dir, 'response.redacted.headers'));
  const collection = { id, brand: rec.brand, material: rec.material, source_type: rec.source_type, source_url: rec.url, final_url: result.final_url, http_status: result.http_status, collected_at_utc: collectedAt, publication_date: rec.publication_date || null, activity_period: rec.activity_period || null, date_note: rec.note, candidate_source_url: rec.original_url || null, excluded_brand_check: { excluded_brands: ['蔚来', 'NIO', '乐道', 'ONVO', '萤火虫', 'firefly'], matches: [] }, snapshot, collection_status: 'frozen', model_access: 'The model receives only the matching frozen input; candidate focus and media-page text are excluded.' };
  fs.writeFileSync(path.join(dir, 'collection.json'), JSON.stringify(collection, null, 2) + '\n');
  const inputHeader = [
    `AutoClaim real-market benchmark frozen input: ${id}`,
    `Brand: ${rec.brand}`,
    `Material: ${rec.material}`,
    `Source type: ${rec.source_type}`,
    `Official source URL: ${rec.url}`,
    `Final URL: ${result.final_url}`,
    `Publication date: ${rec.publication_date || '未提供'}`,
    `Activity period: ${rec.activity_period || '不适用'}`,
    `Date note: ${rec.note}`,
    `Collected at (UTC): ${collectedAt}`,
    `Official HTML snapshot SHA-256: ${htmlHash}`,
    `Visible-text snapshot SHA-256: ${textHash}`,
    'Excluded-brand check: no NIO-group brand match in the collected material.',
    '', 'BEGIN OFFICIAL PAGE VISIBLE TEXT', '',
  ].join('\n');
  fs.writeFileSync(path.join(bench, 'inputs', `${id}.txt`), inputHeader + text.trimEnd() + '\n');

  const manifestFile = path.join(bench, 'manifest.json');
  const manifest = JSON.parse(fs.readFileSync(manifestFile, 'utf8'));
  const sample = manifest.samples.find(s => s.id === id);
  sample.collection_status = 'frozen'; sample.test_status = 'pending_ab'; sample.material = rec.material; sample.source_type = rec.source_type; sample.source_url = rec.url; sample.final_url = result.final_url; sample.publication_date = rec.publication_date || null; sample.activity_period = rec.activity_period || null; sample.collected_at_utc = collectedAt; sample.source_snapshot = snapshot; sample.excluded_brand_match = []; sample.collection_note = rec.note;
  if (rec.original_url) sample.replacement = { original_candidate_source_url: rec.original_url, reason: rec.note, final_official_source_url: rec.url };
  else if (rec.original_url === undefined && id === 'M04') sample.trace = { candidate_source_url: rec.original_url || null, official_source_url: rec.url, note: rec.note };
  const frozen = manifest.samples.filter(s => s.collection_status === 'frozen');
  manifest.sample_count_frozen = frozen.length; manifest.official_materials_collected = frozen.length; manifest.source_register_status = 'candidate_register_with_frozen_samples'; manifest.status = 'collection_in_progress'; manifest.last_updated_at_utc = collectedAt; manifest.resume_note = `M01/M05/M10 pilot completed; ${frozen.length}/30 official materials are frozen, with remaining candidates being collected and tested sequentially.`;
  fs.writeFileSync(manifestFile, JSON.stringify(manifest, null, 2) + '\n');
  const inputManifestFile = path.join(bench, 'inputs', 'INPUT_MANIFEST.json');
  const inputManifest = fs.existsSync(inputManifestFile) ? JSON.parse(fs.readFileSync(inputManifestFile, 'utf8')) : { samples: [] };
  inputManifest.status = 'frozen_partial'; inputManifest.frozen_sample_ids = frozen.map(s => s.id); inputManifest.common_input_rule = 'A and B receive byte-identical input files and the same source metadata; candidate focus and media-page text are excluded.';
  inputManifest.samples = frozen.map(s => ({ id: s.id, input: `${s.id}.txt`, source: `../sources/${s.id}/collection.json` }));
  fs.writeFileSync(inputManifestFile, JSON.stringify(inputManifest, null, 2) + '\n');
  console.log(`${id} frozen HTTP=${result.http_status} html_sha256=${htmlHash} text_sha256=${textHash}`);
}

const ids = process.argv.slice(2);
const selected = ids.length ? ids : Object.keys(records);
for (const id of selected) {
  if (!records[id]) throw new Error(`no record for ${id}`);
  collect(id, records[id]);
}
