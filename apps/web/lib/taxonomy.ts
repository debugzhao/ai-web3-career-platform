// URL keys <-> labels stored in the database. Labels must match pipelines/enrich.py exactly.

export const CATEGORIES = {
  eng: "软件工程",
  ai: "AI / ML 工程",
  data: "数据 / 分析",
  research: "研究",
  product: "产品",
  design: "设计",
  security: "安全 / 合规",
  sales: "销售",
  marketing: "市场 / 增长 / BD",
  ops: "运营",
  finance: "财务 / 法务 / 人事",
  other: "其他",
} as const;

export const SENIORITIES = {
  intern: "实习",
  junior: "初级",
  mid: "中级",
  senior: "高级",
  staff: "资深 / 专家",
  exec: "管理层",
  unknown: "未标注",
} as const;

export type CategoryKey = keyof typeof CATEGORIES;
export type SeniorityKey = keyof typeof SENIORITIES;

export const CATEGORY_KEYS = Object.keys(CATEGORIES) as CategoryKey[];
export const SENIORITY_KEYS = Object.keys(SENIORITIES) as SeniorityKey[];

// ISO 3166-1 alpha-2 codes stored in jobs.countries. Codes must match pipelines/geo.py.
export const COUNTRIES: Record<string, string> = {
  US: "美国", CA: "加拿大", MX: "墨西哥", BR: "巴西", AR: "阿根廷", CL: "智利", CO: "哥伦比亚", PE: "秘鲁", UY: "乌拉圭",
  CR: "哥斯达黎加", KY: "开曼群岛", GB: "英国", IE: "爱尔兰", FR: "法国", DE: "德国", NL: "荷兰", BE: "比利时", LU: "卢森堡", CH: "瑞士",
  AT: "奥地利", ES: "西班牙", PT: "葡萄牙", IT: "意大利", SE: "瑞典", NO: "挪威", DK: "丹麦", FI: "芬兰", IS: "冰岛",
  PL: "波兰", CZ: "捷克", SK: "斯洛伐克", HU: "匈牙利", RO: "罗马尼亚", BG: "保加利亚", GR: "希腊", CY: "塞浦路斯",
  MT: "马耳他", RS: "塞尔维亚", HR: "克罗地亚", SI: "斯洛文尼亚", UA: "乌克兰", LT: "立陶宛", LV: "拉脱维亚",
  EE: "爱沙尼亚", GE: "格鲁吉亚", AM: "亚美尼亚", TR: "土耳其", IL: "以色列", AE: "阿联酋", SA: "沙特阿拉伯",
  QA: "卡塔尔", KW: "科威特", KZ: "哈萨克斯坦", BH: "巴林", EG: "埃及", ZA: "南非", NG: "尼日利亚", KE: "肯尼亚", IN: "印度", PK: "巴基斯坦",
  BD: "孟加拉国", LK: "斯里兰卡", SG: "新加坡", MY: "马来西亚", TH: "泰国", VN: "越南", ID: "印度尼西亚",
  PH: "菲律宾", HK: "中国香港", TW: "中国台湾", CN: "中国大陆", JP: "日本", KR: "韩国", AU: "澳大利亚", NZ: "新西兰",
};
export const COUNTRY_CODES = Object.keys(COUNTRIES);

export const VISA_LABELS: Record<string, string> = { yes: "支持", no: "不支持", unknown: "未说明" };

export const STATUS_LABELS: Record<string, string> = { open: "开放", unverified: "未确认", closed: "已关闭" };

const SOURCE_LABELS: Record<string, string> = {
  greenhouse: "Greenhouse",
  lever: "Lever",
  ashby: "Ashby",
  recruitee: "Recruitee",
  workable: "Workable",
  personio: "Personio",
  teamtailor: "Teamtailor",
  bamboohr: "BambooHR",
  workday: "Workday",
  hackernews: "Hacker News",
  web3career: "Web3.career",
};

/** Third-party sources (community posts and job platforms): never shown as official. */
export const THIRD_PARTY_SOURCES = ["hackernews", "web3career"] as const;
/** Job platforms whose API terms ask for a followed link back (referrer kept). */
const PLATFORM_SOURCES = new Set<string>(["web3career"]);

/** How a source is shown: official ATS, job platform or community post. */
export function sourceKind(source: string): "official" | "platform" | "community" {
  if (PLATFORM_SOURCES.has(source)) return "platform";
  return isOfficialSource(source) ? "official" : "community";
}

/** rel for outbound links: platforms keep the referrer so they see the traffic their terms ask for. */
export function outboundRel(source: string): string {
  return PLATFORM_SOURCES.has(source) ? "noopener" : "noopener noreferrer";
}

/** Display name of a job source. */
export function sourceLabel(source: string): string {
  return SOURCE_LABELS[source] ?? source;
}

/** True for the official company ATS sources. */
export function isOfficialSource(source: string): boolean {
  return source in SOURCE_LABELS && !(THIRD_PARTY_SOURCES as readonly string[]).includes(source);
}
