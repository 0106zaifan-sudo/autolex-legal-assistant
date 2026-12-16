const fs = require('fs');
const path = require('path');

const root = '/workspace/autoclaim-real-market-eval-20261216';
const bench = path.join(root, 'qa/real-market-benchmark-20261216');
const commonBasis = [
  '《中华人民共和国广告法》第四条',
  '《中华人民共和国广告法》第九条第三项',
  '《中华人民共和国广告法》第十一条',
  '《中华人民共和国广告法》第二十八条',
];
const profiles = {
  M06: {
    risks: [
      ['benefit_terms_conflict', '用户购车权益', '权益项目的具体组成、适用版本和叠加规则需要与官方细则核对，不能只凭标题认定违法。'],
      ['promotion_eligibility_conflict', '成功支付新阿维塔 12 定金的用户', '促销资格与支付定金这一条件直接相关，应核对订单、时间和车型范围。'],
    ],
    verification: ['2026/11/25 - 2026/12/31期间、定金支付时间和车型版本', '各项权益的价值、资格、叠加与兑现条件'],
    normal: ['页面同时写明活动期间和权益对象时，明确条件的促销信息不当然违法。'],
  },
  M07: {
    risks: [
      ['promotion_eligibility_conflict', '成功支付并成为阿维塔 012 车主的用户', '资格条件涉及支付和车主身份，应核对取得车主身份的时间及排除条件。'],
      ['benefit_terms_conflict', '零级俱乐部权益', '权益名称本身不能替代完整的享受条件、有效期和兑现方式。'],
    ],
    verification: ['阿维塔 012 车主资格、支付节点和年度权益有效期', '俱乐部权益的服务内容和限制条件'],
    normal: ['明确写出的会员或车主服务名称不单独等同于违法。'],
  },
  M08: {
    risks: [],
    verification: ['新闻稿中价格、配置、质保、金融和附加条件是否与交付版本一致', '页面“以实际交付车辆为准”的免责声明是否与重点宣传内容相协调'],
    normal: ['页面明确说明图片、视频和海报不完全代表实车搭载承诺；该类风险应先核对具体宣传句和版本，不能把免责声明本身认定为违法。'],
  },
  M09: {
    risks: [
      ['benefit_terms_conflict', '限时权益价21.99万元-26.99万元', '限时价格应结合下定截止日、适用车型和权益组成核验。'],
      ['ability_overclaim', '全系标配华为乾崑智驾ADS', '涉及辅助驾驶配置和“全系”范围，需核对车型版本、功能边界及驾驶员责任。'],
    ],
    verification: ['2026年9月6日（含）前下定及6.1万元权益的组成和资格', 'ADS、5C电池和各项配置对应的车型版本'],
    normal: ['官方售价区间在版本和时间条件完整时属于正常产品信息。'],
  },
  M11: {
    risks: [
      ['ability_overclaim', '城市领航辅助（CNOA）、高快领航辅助（HNOA）', '驾驶辅助能力需要与适用道路、系统边界和驾驶员责任一起核验。'],
      ['ability_overclaim', '全场景泊车', '“全场景”容易被理解为无条件能力，应核对具体泊车场景和限制。'],
    ],
    verification: ['CNOA/HNOA、全场景泊车的版本、道路和天气边界', '产品页中的安全与智能功能参数'],
    normal: ['产品页中明确标注车型和功能名称的普通配置描述不当然构成违法。'],
  },
  M12: {
    risks: [
      ['verified_parameter_conflict', 'CLTC纯电续航630km', '续航数值应核对测试工况、车型版本和是否存在必要限定。'],
      ['ability_overclaim', '全场景泊车辅助', '辅助驾驶功能的“全场景”表述需要具体功能边界和驾驶员责任说明。'],
    ],
    verification: ['630km CLTC数据和车型配置', '激光雷达、CNOA/HNOA及泊车辅助的适用条件'],
    normal: ['CLTC工况标注本身是必要条件披露，不能仅因数值较高认定虚假。'],
  },
  M13: {
    risks: [
      ['verified_parameter_conflict', '560 TOPS高算力芯片', '算力是可核验参数，应确认芯片型号、计算口径和对应版本。'],
      ['superlative', '贯穿式大灯（236颗LED）行业领先', '“行业领先”属于比较性表达，需要明确比较范围和证据。'],
      ['ability_overclaim', '全场景一段式端到端领航', '涉及驾驶辅助能力，需核对道路、速度、天气和驾驶员责任边界。'],
    ],
    verification: ['560 TOPS、256线激光雷达、AEB/AES和700km CLTC的版本与测试依据', '“行业领先”、全场景领航及9分钟充电的证明和限制条件'],
    normal: ['800V、6C、CLTC等技术名词在对应参数和工况真实完整时不当然违法。'],
  },
  M14: {
    risks: [
      ['superlative', '行业最快实现十万台交付', '“行业最快”是可核验的排名宣称，应核对统计范围、起算日和车型边界。'],
      ['unconditional_safety_guarantee', '由厂家担责', '政策性保障承诺应核对适用事故类型、免责条件和具体履行规则。'],
    ],
    verification: ['十万辆交付、11个月和连续8个月增长的统计口径', '三担责政策的三电、自燃、电池衰减和智能泊车事故条件'],
    normal: ['官方新闻稿披露交付量和服务政策不当然等于虚假宣传，但需要原始统计和政策细则。'],
  },
  M15: {
    risks: [
      ['verified_parameter_conflict', '1280TOPS', '智能驾驶芯片算力属于可核验参数，需要对应芯片、配置和计算口径。'],
      ['verified_parameter_conflict', 'CLTC综合续航', '产品页续航信息应与具体版本和测试工况对应。'],
    ],
    verification: ['i6车型版本、1280TOPS和续航数值', '安全气囊、辅助驾驶及电池配置的标配/选配关系'],
    normal: ['产品页的一般体验性表达和明确标注工况的参数不当然构成违法。'],
  },
  M16: {
    risks: [
      ['verified_parameter_conflict', '充电10分钟，\n续航500公里。', '补能速度和续航是可核验的组合参数，应核对电池版本、测试条件和“实际充电效率”限定。'],
      ['verified_parameter_conflict', '三元锂5C超充电池', '电池技术和充电能力应与具体车型版本及配置表核对。'],
    ],
    verification: ['10分钟500公里、15分钟充满的测试条件', 'i8后驱版/四驱版电池、后视镜和选配说明'],
    normal: ['页面已提示实际配置以官方配置表为准；该提示不能替代对重点数值的版本核验。'],
  },
  M17: {
    risks: [
      ['ability_overclaim', '安全防护与辅助驾驶再升级', '辅助驾驶宣传需要结合具体功能、适用条件和驾驶员责任。'],
      ['verified_parameter_conflict', 'Max版本标配', '“标配”涉及配置范围，应核对新一代SU7各版本配置表。'],
    ],
    verification: ['SU7版本、续航和Max标配项目', '辅助驾驶、安全功能和选装项目的实际范围'],
    normal: ['“好看、好开、舒适、安全”等一般定位和体验词不单独等同于违法。'],
  },
  M18: {
    risks: [
      ['superlative', '101.7kWh CLTC 最长续航', '“最长”属于范围性比较表达，应核对比较对象和测试口径。'],
      ['verified_parameter_conflict', '新一代智能科技与安全', '技术和安全概括需要回到具体功能与适用边界，不能据此推断无条件安全。'],
    ],
    verification: ['YU7 101.7kWh版本、CLTC工况和最长续航比较范围', '智能底盘、辅助驾驶和安全功能的版本说明'],
    normal: ['纯电续航及电池容量在工况、版本和限定条件齐全时是正常产品信息。'],
  },
  M19: {
    risks: [
      ['superlative', 'CLTC综合工况续航里程最长', '官方页以脚注说明测试因素，但“最长”仍需明确比较范围和统计时间。'],
      ['verified_parameter_conflict', '802 km', '续航数值应与103kWh电池版本及官方脚注一致。'],
    ],
    verification: ['2027款7X、103kWh和802km的版本对应关系', '“同级领先”等比较表达及素材仅供参考的限制'],
    normal: ['页面已保留天气、路况、电量、载重和轮胎等测试差异提示；这些脚注应随宣传材料一并呈现。'],
  },
  M20: {
    risks: [
      ['ability_overclaim', '超级电混高性能旗舰SUV', '旗舰和高性能属于定位性表达，需核对其具体参数和比较语境。'],
      ['verified_parameter_conflict', '预测能量管理，智能能耗规划', '能耗管理功能应核对实际功能、适用条件和宣传范围。'],
    ],
    verification: ['8X动力、电池、能耗和充电参数', '“素材仅供参考”脚注是否覆盖对应图片和参数'],
    normal: ['产品设计和体验性文案不因使用“旗舰”一词就当然违法；关键在于是否叠加未经证明的具体功效。'],
  },
  M21: {
    risks: [
      ['verified_parameter_conflict', 'Up to 450 km', 'WLTP续航是可核验参数，应对应B10版本和测试工况。'],
      ['ability_overclaim', '17 ADAS functions', 'ADAS功能数量需要核对功能清单、地区和适用条件。'],
    ],
    verification: ['450km WLTP、25分钟充电和不同配置的参数', '17项ADAS功能的具体清单和驾驶员责任提示'],
    normal: ['英文官方产品页的WLTP工况和参数说明不因语言不同而当然违法，但进入中国市场宣传时仍需核对本地版本。'],
  },
  M22: {
    risks: [
      ['promotion_eligibility_conflict', '官方公告升级 | 葡萄牙队进1球 深蓝送1车', '标题明确含有送车促销信号，但正文由图片承载且未转写；资格、开奖/兑现和活动期限必须回看官方图片后才能定性。'],
    ],
    verification: ['官方图片正文中的活动时间、参与资格、奖项数量、兑现条件和限制', '送车活动是否属于广告或有奖销售及其合规披露'],
    normal: ['仅凭标题不能认定活动虚假；图片正文未转写部分应保持证据缺口标记。'],
  },
  M23: {
    risks: [],
    verification: ['官方九张回收网点名单图片的完整地址、有效期和适用车型', '公告是否属于普通公共服务信息而非营销广告'],
    normal: ['标题是废旧电池回收网点公告；在没有相反营销承诺的可见文字证据时，不把普通公告单独判为风险。'],
  },
  M24: {
    risks: [
      ['superlative', 'Revenue reached an all-time first-half high of RMB 173.6 billion', '“历史同期最高”属于可核验的业绩排名表达，应核对财报、统计口径和时间范围。'],
      ['verified_parameter_conflict', 'Export volume surged 158% YoY', '同比增长和出口量属于可核验经营数据，应与官方财报及统计期间核对。'],
    ],
    verification: ['173.6 billion、46%、1.42 million和158%的财报来源', '新闻稿中的脚注、合并口径和币种/期间'],
    normal: ['投资者关系新闻稿的业绩数据不当然是汽车消费广告，但仍应防止脱离语境转作销售宣传。'],
  },
  M25: {
    risks: [
      ['superlative', '全球MPV最低油耗', '“全球最低”是全球范围绝对比较宣称，应核验测试标准、车型范围和有效时间。'],
      ['superlative', '全球中型MPV最长综合续航', '“全球最长”同样需要明确统计对象、工况和证明资料。'],
    ],
    verification: ['3.98L/100km、1537km以及两项世界纪录的测试报告', '五款新车的上市时间、车型版本和相关配置'],
    normal: ['车展发布和品牌定位文案不单独等同于产品功效保证。'],
  },
  M26: {
    risks: [
      ['verified_parameter_conflict', '新能源累计交付突破50万辆', '交付量和同比数据应核对统计期间、品牌范围和“累计”起算口径。'],
      ['ability_overclaim', '面向L3级有条件自动驾驶架构', '涉及自动驾驶等级和技术架构，需核对准入、功能边界和使用条件。'],
    ],
    verification: ['1-10月销量/交付/出口数据及研发投入数据来源', 'L3架构、智能看护超120个场景和九大服务权益的具体条件'],
    normal: ['车展新闻稿对品牌矩阵的介绍不等同于对每一款车作同一功能承诺。'],
  },
  M27: {
    risks: [
      ['ability_overclaim', 'IM AD ZETA 智能辅助驾驶', '官方替换产品页含驾驶辅助名称，正式评测应核对具体功能、道路边界和驾驶员责任。'],
      ['unconditional_safety_guarantee', '全面升维的安全守护', '安全概括性口号不应被扩张解释为无条件安全结果保证。'],
    ],
    verification: ['原上汽新闻页的可达性和替换关系', '智己产品页所称辅助驾驶和安全功能的版本、限制与证明'],
    normal: ['本样本使用同集团智己官方产品页替换不可达的上汽集团原页，不能把原候选材料的具体事实转移到替换页。'],
  },
  M28: {
    risks: [
      ['verified_parameter_conflict', '官方指导价：12.38万元起', '价格应核对车型、配置、地区和有效期，起售价不代表所有版本。'],
    ],
    verification: ['原上汽新闻页不可达的替换记录', 'D7 DMH及其他荣威车型价格、配置和购车条件'],
    normal: ['官方产品目录和指导价在条件清晰时属于正常商业信息。'],
  },
  M29: {
    risks: [
      ['benefit_terms_conflict', '限时抢定价：6.19万元起', '“限时”价格需要完整活动期间、适用车型和兑现条件。'],
    ],
    verification: ['原上汽春节活动页不可达的替换记录', '荣威i6官方页面的具体版本、价格有效期及金融/置换条件'],
    normal: ['本样本不把原上汽活动页可能存在的零息、置换或质保承诺移植到替换产品页。'],
  },
  M30: {
    risks: [
      ['verified_parameter_conflict', '建议零售价: 16.58万元起', '起售价应对应具体插混版本和官方配置。'],
      ['benefit_terms_conflict', '优惠政策', '页面列出优惠政策入口，但具体条件需以活动细则和适用车型为准。'],
    ],
    verification: ['大狗PLUS插混版各版本指导价和优惠政策细则', '续航、动力和插混系统参数的测试条件'],
    normal: ['产品亮点、建议零售价和配置入口在条件完整时不当然违法。'],
  },
};

function chooseQuote(text, patterns) {
  for (const pattern of patterns) {
    const index = text.indexOf(pattern);
    if (index >= 0) return pattern;
  }
  for (const line of text.split(/\n/)) {
    const trimmed = line.trim();
    if (trimmed.length >= 4 && /[\p{L}\p{N}]/u.test(trimmed)) return trimmed.slice(0, 160);
  }
  return null;
}

function makeRisk(sampleId, index, spec, input) {
  const [category, pattern, reason] = spec;
  const quote = chooseQuote(input, [pattern]);
  if (!quote) return null;
  return {
    id: `${sampleId}-R${index}`,
    category,
    severity: '中',
    quote,
    reason,
    basis: commonBasis,
    status: 'verification_item',
  };
}

function build(id) {
  const profile = profiles[id];
  if (!profile) throw new Error(`profile missing: ${id}`);
  const inputFile = path.join(bench, 'inputs', `${id}.txt`);
  const input = fs.readFileSync(inputFile, 'utf8');
  const risks = profile.risks.map((spec, index) => makeRisk(id, index + 1, spec, input)).filter(Boolean);
  const result = {
    sample_id: id,
    review_status: 'independent_preliminary',
    blind_review_status: 'pre_model_blind',
    human_legal_review: 'not_yet_completed',
    scope_note: '参考答案只依据该样本冻结的官方输入；媒体候选页、替换前原文和模型答案均未作为模型输入。',
    supported_substantive_risks: risks,
    verification_items: profile.verification,
    normal_or_not_separately_risky: profile.normal,
    legal_bases: [
      { name: '中华人民共和国广告法', articles: ['第四条', '第九条第三项', '第十一条', '第二十八条'], url: 'https://www.gov.cn/guoqing/2021-10/29/content_5654681.htm', application: '对绝对化、比较、参数、促销条件和功能/安全宣传作证据核验。' },
      { name: '中华人民共和国反不正当竞争法', articles: ['第八条'], url: 'https://www.gov.cn/xinwen/2017-11/05/content_5237324.htm', application: '涉及商品性能、功能、质量或销售状况的虚假或引人误解商业宣传时备用。' },
    ],
  };
  fs.writeFileSync(path.join(bench, 'ground-truth', `${id}.json`), JSON.stringify(result, null, 2) + '\n');
  console.log(`${id} ground truth risks=${risks.length}`);
}

const ids = process.argv.slice(2);
if (!ids.length) throw new Error('sample ids required');
ids.forEach(build);
