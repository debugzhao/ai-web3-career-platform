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

export const VISA_LABELS: Record<string, string> = { yes: "支持", no: "不支持", unknown: "未说明" };

export const STATUS_LABELS: Record<string, string> = { open: "开放", unverified: "未确认", closed: "已关闭" };

const SOURCE_LABELS: Record<string, string> = { greenhouse: "Greenhouse", lever: "Lever", ashby: "Ashby", hackernews: "Hacker News" };

/** Display name of a job source. */
export function sourceLabel(source: string): string {
  return SOURCE_LABELS[source] ?? source;
}

/** True for the official company ATS sources. */
export function isOfficialSource(source: string): boolean {
  return source === "greenhouse" || source === "lever" || source === "ashby";
}
