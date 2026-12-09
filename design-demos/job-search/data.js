/* 三版原型共用的示例数据。字段对齐 technical-design.md §7.1；职位标题、公司、薪资取自 2026-12-09 线上站的真实条目，
   JD 摘要、来源时间、技能等为原型示例，不代表真实岗位内容。 */
window.NOW = new Date("2026-12-09T08:00:00Z");

window.META = {
  open: 11054, unverified: 1286, closed: 8912,
  todayNew: 386, todayClosed: 52, companies: 1012,
  syncedAt: "2026-12-09T06:11:00Z",
  week: [210, 324, 290, 175, 152, 310, 386],
  sources: [
    { name: "Greenhouse", jobs: 5412, ok: true },
    { name: "Ashby", jobs: 3108, ok: true },
    { name: "Lever", jobs: 1870, ok: true },
    { name: "Web3.career", jobs: 842, ok: true },
    { name: "SmartRecruiters", jobs: 610, ok: false, error: "请求超时，已重试 3 次", affected: ["Bitget", "Bybit"] },
    { name: "Telegram", jobs: 498, ok: false, error: "消息解析异常", affected: ["DeJob 频道"] },
  ],
};

window.FACETS = {
  industry: [["AI", 6820], ["Web3", 4234]],
  category: [["软件工程", 3105], ["市场 / 增长 / BD", 1712], ["AI / ML 工程", 1240], ["运营", 986], ["产品", 744], ["研究", 612], ["数据 / 分析", 590], ["安全 / 合规", 433], ["设计", 318], ["财务 / 人事", 512]],
  seniority: [["初级", 802], ["中级", 2210], ["高级", 3967], ["资深 / 专家", 1388], ["管理层", 1004], ["未标注", 1683]],
  mode: [["远程", 2861], ["混合", 2304], ["现场", 3712], ["未标注", 2177]],
  region: [["美国", 4410], ["新加坡", 912], ["香港", 640], ["英国", 588], ["阿联酋", 301], ["日本", 276], ["印度", 402], ["全球远程", 734]],
  visa: [["支持签证", 1206], ["不支持", 980], ["未说明", 8868]],
};

const L = (n) => `assets/logos/${n}.png`;

window.COMPANIES = {
  OpenAI:      { logo: L("openai"),      industry: "AI",   sub: "基础模型", ats: "Ashby",       open: 412, site: "openai.com" },
  Anthropic:   { logo: L("anthropic"),   industry: "AI",   sub: "基础模型", ats: "Greenhouse",  open: 268, site: "anthropic.com" },
  Cohere:      { logo: L("cohere"),      industry: "AI",   sub: "基础模型", ats: "Ashby",       open: 74,  site: "cohere.com" },
  Sierra:      { logo: L("sierra"),      industry: "AI",   sub: "Agent",    ats: "Ashby",       open: 58,  site: "sierra.ai" },
  Etched:      { logo: L("etched"),      industry: "AI",   sub: "芯片",     ats: "Ashby",       open: 31,  site: "etched.com" },
  CoreWeave:   { logo: L("coreweave"),   industry: "AI",   sub: "算力",     ats: "Greenhouse",  open: 196, site: "coreweave.com" },
  Tenstorrent: { logo: L("tenstorrent"), industry: "AI",   sub: "芯片",     ats: "Greenhouse",  open: 143, site: "tenstorrent.com" },
  Krea:        { logo: L("krea"),        industry: "AI",   sub: "应用",     ats: "Ashby",       open: 12,  site: "krea.ai" },
  Braintrust:  { logo: L("braintrust"),  industry: "AI",   sub: "开发工具", ats: "Ashby",       open: 19,  site: "braintrust.dev" },
  Binance:     { logo: L("binance"),     industry: "Web3", sub: "交易所",   ats: "Greenhouse",  open: 387, site: "binance.com" },
  OKX:         { logo: L("okx"),         industry: "Web3", sub: "交易所",   ats: "Greenhouse",  open: 255, site: "okx.com" },
  Coinbase:    { logo: L("coinbase"),    industry: "Web3", sub: "交易所",   ats: "Greenhouse",  open: 301, site: "coinbase.com" },
  Gemini:      { logo: L("gemini"),      industry: "Web3", sub: "交易所",   ats: "Greenhouse",  open: 64,  site: "gemini.com" },
  "TRM Labs":  { logo: L("trm"),         industry: "Web3", sub: "安全与数据", ats: "Ashby",     open: 47,  site: "trmlabs.com" },
  Chainalysis: { logo: L("chainalysis"), industry: "Web3", sub: "安全与数据", ats: "Greenhouse", open: 39, site: "chainalysis.com" },
  Uniswap:     { logo: L("uniswap"),     industry: "Web3", sub: "DeFi",     ats: "Ashby",       open: 22,  site: "uniswap.org" },
  DriveWealth: { logo: L("drivewealth"), industry: "Web3", sub: "RWA / 券商", ats: "Lever",     open: 18,  site: "drivewealth.com" },
  HOTCOIN:     { logo: L("hotcoin"),     industry: "Web3", sub: "交易所",   ats: null,          open: 6,   site: "hotcoin.com" },
};

const h = (hoursAgo) => new Date(window.NOW - hoursAgo * 3600e3).toISOString();
const off = (ats, hrs) => ({ kind: "official", name: ats, label: `${ats} 官方招聘页`, at: h(hrs) });

window.JOBS = [
  { id: "j01", title: "Research Engineer, Pretraining Alignment", company: "Anthropic", category: "AI / ML 工程", seniority: "高级", mode: "现场", employment: "全职",
    location: "San Francisco · New York · Seattle", region: "美国", salary: [315000, 560000, "USD", "年"], published: h(9), lastVerified: h(2), status: "open", verified: true,
    visa: "支持", remoteScope: null, skills: ["Python", "PyTorch", "分布式训练", "RLHF"],
    sources: [off("Greenhouse", 2), { kind: "platform", name: "LinkedIn", label: "LinkedIn", at: h(6) }],
    jd: ["Design and run experiments that shape how large models learn values during pretraining.", "Build data pipelines and evaluations across thousands of accelerators.", "Partner closely with interpretability and finetuning teams."] },
  { id: "j02", title: "Campaign Operation Specialist - Web3", company: "Binance", category: "运营", seniority: "中级", mode: "未标注", employment: "全职",
    location: "Hong Kong · Singapore · Taiwan · UAE", region: "香港", salary: null, published: h(7), lastVerified: h(2), status: "open", verified: true,
    visa: "未说明", remoteScope: null, skills: ["活动运营", "数据分析", "英文 / 中文"],
    sources: [off("Greenhouse", 2), { kind: "platform", name: "Web3.career", label: "Web3.career", at: h(5) }],
    jd: ["Plan and execute growth campaigns for Binance Web3 Wallet across APAC.", "Coordinate with product, risk and community teams on campaign rules.", "Track campaign KPIs and produce weekly retros."] },
  { id: "j03", title: "Partner Director, Capgemini AMER", company: "OpenAI", category: "市场 / 增长 / BD", seniority: "管理层", mode: "混合", employment: "全职",
    location: "San Francisco", region: "美国", salary: [378000, 420000, "USD", "年"], published: h(8), lastVerified: h(2), status: "open", verified: true,
    visa: "未说明", remoteScope: null, skills: ["战略合作", "企业销售", "SI 生态"],
    sources: [off("Ashby", 2)],
    jd: ["Own OpenAI's strategic relationship with Capgemini across the Americas.", "Build joint go-to-market motions and co-sell programs.", "Represent partner needs back to product and deployment teams."] },
  { id: "j04", title: "后端工程师", company: "HOTCOIN", category: "软件工程", seniority: "中级", mode: "现场", employment: "全职",
    location: "深圳", region: "中国", salary: [3500, 7000, "USD", "月"], published: h(31), lastVerified: h(12), status: "unverified", verified: false,
    visa: "未说明", remoteScope: null, skills: ["Go", "MySQL", "Kafka", "撮合引擎"],
    sources: [{ kind: "community", name: "Telegram", label: "DeJob — Web3 招聘求职频道", at: h(31) }],
    jd: ["#招聘 HOTCOIN #CEX —— 一家全球化区块链数字资产交易平台。", "负责交易核心服务与清结算系统开发，熟悉高并发场景。", "合作方式：#全职 #实地 #深圳。"] },
  { id: "j05", title: "All Source Analyst", company: "TRM Labs", category: "安全 / 合规", seniority: "中级", mode: "远程", employment: "全职",
    location: "United States", region: "美国", salary: [115000, 168333, "USD", "年"], published: h(10), lastVerified: h(2), status: "open", verified: true,
    visa: "不支持", remoteScope: "仅限美国", skills: ["OSINT", "链上分析", "情报报告"],
    sources: [off("Ashby", 2)],
    jd: ["Investigate illicit finance using blockchain intelligence and open sources.", "Write finished intelligence products for government and enterprise clients.", "Candidates must be based in the United States."] },
  { id: "j06", title: "Senior Risk Product Designer, Risk", company: "OKX", category: "设计", seniority: "高级", mode: "未标注", employment: "全职",
    location: "Singapore", region: "新加坡", salary: null, published: h(6), lastVerified: h(2), status: "open", verified: true,
    visa: "未说明", remoteScope: null, skills: ["Figma", "风控产品", "B 端设计"],
    sources: [off("Greenhouse", 2), { kind: "platform", name: "LinkedIn", label: "LinkedIn", at: h(4) }],
    jd: ["Design risk-control tooling used by OKX operations and compliance teams.", "Turn complex rule engines into clear, auditable interfaces.", "Work with risk PMs and data scientists on fraud detection flows."] },
  { id: "j07", title: "Platform Mechanical Engineering Lead", company: "Etched", category: "软件工程", seniority: "资深 / 专家", mode: "现场", employment: "全职",
    location: "San Jose", region: "美国", salary: [250000, 300000, "USD", "年"], published: h(9), lastVerified: h(2), status: "open", verified: true,
    visa: "支持", remoteScope: null, skills: ["散热设计", "机箱结构", "量产"],
    sources: [off("Ashby", 2)],
    jd: ["Lead mechanical design of Sohu server platforms from concept to volume.", "Own thermal, structural and serviceability trade-offs.", "Work with ODM partners on DFM and reliability testing."] },
  { id: "j08", title: "Account Executive", company: "Cohere", category: "市场 / 增长 / BD", seniority: "中级", mode: "远程", employment: "全职",
    location: "Singapore", region: "新加坡", salary: null, published: h(8), lastVerified: h(3), status: "open", verified: true,
    visa: "未说明", remoteScope: "亚太时区", skills: ["企业销售", "LLM 方案", "APAC"],
    sources: [off("Ashby", 3)],
    jd: ["Drive new enterprise revenue for Cohere's models across Southeast Asia.", "Run full-cycle sales from discovery to procurement.", "Partner with solutions engineers on technical pilots."] },
  { id: "j09", title: "Abuse Investigator (Threat to Life)", company: "OpenAI", category: "安全 / 合规", seniority: "高级", mode: "现场", employment: "全职",
    location: "New York City", region: "美国", salary: [198000, 320000, "USD", "年"], published: h(9), lastVerified: h(2), status: "open", verified: true,
    visa: "未说明", remoteScope: null, skills: ["事件调查", "信任与安全", "危机响应"],
    sources: [off("Ashby", 2)],
    jd: ["Investigate high-severity misuse involving risk to human life.", "Coordinate with law enforcement and internal response teams.", "Turn investigation findings into product safeguards."] },
  { id: "j10", title: "Agent Strategist", company: "Sierra", category: "产品", seniority: "中级", mode: "现场", employment: "全职",
    location: "Seoul", region: "韩国", salary: null, published: h(10), lastVerified: h(2), status: "open", verified: true,
    visa: "未说明", remoteScope: null, skills: ["对话设计", "客户成功", "韩语"],
    sources: [off("Ashby", 2)],
    jd: ["Design and launch customer-facing AI agents for Korean enterprises.", "Translate business processes into agent journeys and guardrails.", "Measure resolution quality and iterate with customers."] },
  { id: "j11", title: "Staff Software Engineer, Exchange Core", company: "Coinbase", category: "软件工程", seniority: "资深 / 专家", mode: "远程", employment: "全职",
    location: "Remote — US", region: "美国", salary: [252000, 297000, "USD", "年"], published: h(20), lastVerified: h(2), status: "open", verified: true,
    visa: "支持", remoteScope: "仅限美国", skills: ["Go", "Low-latency", "Kafka", "Postgres"],
    sources: [off("Greenhouse", 2), { kind: "platform", name: "Web3.career", label: "Web3.career", at: h(14) }, { kind: "community", name: "X", label: "@CoinbaseCareers", at: h(18) }],
    jd: ["Own the matching and order-routing services behind Coinbase Exchange.", "Raise the bar on latency, correctness and on-call health.", "Mentor engineers across the trading platform group."] },
  { id: "j12", title: "Operations Manager, Fleet Reliability", company: "CoreWeave", category: "运营", seniority: "管理层", mode: "未标注", employment: "全职",
    location: "Washington, D.C.", region: "美国", salary: null, published: h(11), lastVerified: h(2), status: "open", verified: true,
    visa: "未说明", remoteScope: null, skills: ["数据中心", "SRE", "供应商管理"],
    sources: [off("Greenhouse", 2)],
    jd: ["Run reliability operations for GPU fleets across East Coast data centers.", "Own incident reviews and hardware RMA processes.", "Build dashboards that make fleet health visible to leadership."] },
  { id: "j13", title: "Smart Contract Engineer, Protocol", company: "Uniswap", category: "软件工程", seniority: "高级", mode: "远程", employment: "全职",
    location: "Remote — Global", region: "全球远程", salary: [220000, 280000, "USD", "年"], published: h(26), lastVerified: h(3), status: "open", verified: true,
    visa: "未说明", remoteScope: "全球", skills: ["Solidity", "Foundry", "EVM", "形式化验证"],
    sources: [off("Ashby", 3), { kind: "platform", name: "Web3.career", label: "Web3.career", at: h(20) }],
    jd: ["Design and ship core protocol contracts and hooks.", "Lead audits, invariant testing and gas optimization.", "Write public specs and engage with the research community."] },
  { id: "j14", title: "RTL Engineer", company: "Tenstorrent", category: "软件工程", seniority: "中级", mode: "未标注", employment: "全职",
    location: "Tokyo", region: "日本", salary: null, published: h(9), lastVerified: h(2), status: "open", verified: true,
    visa: "支持", remoteScope: null, skills: ["SystemVerilog", "RISC-V", "综合"],
    sources: [off("Greenhouse", 2)],
    jd: ["Implement RTL for RISC-V based AI accelerator blocks.", "Close timing with physical design teams.", "Contribute to verification plans and coverage."] },
  { id: "j15", title: "Lead, Corporate Security", company: "Gemini", category: "安全 / 合规", seniority: "管理层", mode: "未标注", employment: "全职",
    location: "New York", region: "美国", salary: [168000, 240000, "USD", "年"], published: h(32), lastVerified: h(2), status: "open", verified: true,
    visa: "未说明", remoteScope: null, skills: ["零信任", "SOC", "身份安全"],
    sources: [off("Greenhouse", 2)],
    jd: ["Lead corporate security programs across identity, endpoints and SaaS.", "Run the security operations roadmap and on-call.", "Report risk posture to the CISO."] },
  { id: "j16", title: "AI Growth Specialist (BDR)", company: "Krea", category: "市场 / 增长 / BD", seniority: "初级", mode: "现场", employment: "全职",
    location: "San Francisco", region: "美国", salary: [80000, 120000, "USD", "年"], published: h(10), lastVerified: h(3), status: "open", verified: true,
    visa: "未说明", remoteScope: null, skills: ["外呼", "增长实验", "创意工具"],
    sources: [off("Ashby", 3)],
    jd: ["Source and qualify teams adopting Krea for creative production.", "Run outbound experiments and report what works.", "Feed customer insight back to product."] },
  { id: "j17", title: "Blockchain Investigations Specialist", company: "Chainalysis", category: "数据 / 分析", seniority: "中级", mode: "混合", employment: "全职",
    location: "London", region: "英国", salary: [70000, 90000, "GBP", "年"], published: h(48), lastVerified: h(4), status: "open", verified: true,
    visa: "未说明", remoteScope: null, skills: ["Reactor", "链上追踪", "SQL"],
    sources: [off("Greenhouse", 4)],
    jd: ["Support public-sector customers on complex crypto investigations.", "Deliver training on tracing methodology.", "Develop typologies for emerging fraud patterns."] },
  { id: "j18", title: "GTM Recruiter", company: "Braintrust", category: "财务 / 人事", seniority: "中级", mode: "现场", employment: "全职",
    location: "San Francisco", region: "美国", salary: null, published: h(10), lastVerified: h(3), status: "open", verified: true,
    visa: "未说明", remoteScope: null, skills: ["招聘", "GTM", "雇主品牌"],
    sources: [off("Ashby", 3)],
    jd: ["Own full-cycle hiring for sales, marketing and solutions roles.", "Build sourcing pipelines and interview loops.", "Partner with founders on hiring plans."] },
  { id: "j19", title: "Staff Data Engineer, Options", company: "DriveWealth", category: "数据 / 分析", seniority: "资深 / 专家", mode: "现场", employment: "全职",
    location: "Hyderabad", region: "印度", salary: null, published: h(15), lastVerified: h(12), status: "unverified", verified: false,
    visa: "未说明", remoteScope: null, skills: ["Spark", "Kafka", "期权数据"],
    sources: [{ kind: "platform", name: "Web3.career", label: "Web3.career", at: h(15) }],
    jd: ["Build data platforms for options trading and settlement.", "Own data quality across real-time and batch pipelines.", "官方招聘页暂未找到该职位，等待确认。"] },
  { id: "j20", title: "Senior Product Manager, Wallet", company: "OKX", category: "产品", seniority: "高级", mode: "混合", employment: "全职",
    location: "Hong Kong", region: "香港", salary: null, published: h(52), lastVerified: h(2), status: "open", verified: true,
    visa: "未说明", remoteScope: null, skills: ["钱包", "账户抽象", "增长"],
    sources: [off("Greenhouse", 2)],
    jd: ["Own the roadmap for OKX Wallet onboarding and account security.", "Ship account-abstraction features across chains.", "Work with growth on activation and retention."] },
  { id: "j21", title: "Finance & Strategy, GTM AMER Sales", company: "Anthropic", category: "财务 / 人事", seniority: "高级", mode: "现场", employment: "全职",
    location: "San Francisco", region: "美国", salary: [200000, 255000, "USD", "年"], published: h(8), lastVerified: h(2), status: "open", verified: true,
    visa: "未说明", remoteScope: null, skills: ["财务模型", "销售规划", "SQL"],
    sources: [off("Greenhouse", 2)],
    jd: ["Build the planning model behind AMER sales capacity and quota.", "Partner with sales leadership on territory design.", "Track bookings and pipeline health weekly."] },
  { id: "j22", title: "Market Maker, Derivatives", company: "Binance", category: "数据 / 分析", seniority: "高级", mode: "未标注", employment: "全职",
    location: "Dubai", region: "阿联酋", salary: null, published: h(70), lastVerified: h(40), status: "closed", verified: true,
    visa: "未说明", remoteScope: null, skills: ["做市", "Python", "期权定价"],
    sources: [off("Greenhouse", 40)],
    jd: ["该职位已从官方招聘页下架（连续两次完整同步缺失）。", "保留原始信息供参考，不再提供申请入口。"] },
  { id: "j23", title: "Solutions Architect, Inference", company: "CoreWeave", category: "AI / ML 工程", seniority: "高级", mode: "远程", employment: "全职",
    location: "Remote — US", region: "美国", salary: [180000, 230000, "USD", "年"], published: h(30), lastVerified: h(2), status: "open", verified: true,
    visa: "未说明", remoteScope: "仅限美国", skills: ["Kubernetes", "vLLM", "GPU"],
    sources: [off("Greenhouse", 2)],
    jd: ["Help AI labs deploy inference at scale on CoreWeave Cloud.", "Design reference architectures and benchmark results.", "Act as the technical lead in enterprise deals."] },
  { id: "j24", title: "Member of Technical Staff, Post-training", company: "OpenAI", category: "AI / ML 工程", seniority: "资深 / 专家", mode: "现场", employment: "全职",
    location: "San Francisco", region: "美国", salary: [310000, 460000, "USD", "年"], published: h(40), lastVerified: h(2), status: "open", verified: true,
    visa: "支持", remoteScope: null, skills: ["RL", "评测", "PyTorch"],
    sources: [off("Ashby", 2), { kind: "community", name: "Hacker News", label: "Who is hiring · 12 月", at: h(36) }],
    jd: ["Improve model capabilities through reinforcement learning and data.", "Build evaluations that track real-world usefulness.", "Ship improvements into ChatGPT and the API."] },
];

/* ---------- 工具函数 ---------- */
window.fmt = {
  ago(iso) {
    const m = (window.NOW - new Date(iso)) / 60000;
    if (m < 60) return `${Math.max(1, Math.round(m))} 分钟前`;
    const hr = m / 60;
    if (hr < 24) return `${Math.round(hr)} 小时前`;
    return `${Math.round(hr / 24)} 天前`;
  },
  agoShort(iso) {
    const hr = (window.NOW - new Date(iso)) / 3600e3;
    return hr < 24 ? `${Math.max(1, Math.round(hr))}h` : `${Math.round(hr / 24)}d`;
  },
  money(n, cur) {
    const sym = { USD: "$", GBP: "£", EUR: "€" }[cur] || cur + " ";
    return n >= 1000 ? `${sym}${(n / 1000).toFixed(n % 1000 ? 1 : 0).replace(/\.0$/, "")}k` : `${sym}${n}`;
  },
  salary(s) {
    if (!s) return null;
    const [a, b, cur, per] = s;
    return `${fmt.money(a, cur)}–${fmt.money(b, cur).replace(/^[^\d]+/, "")} / ${per}`;
  },
  /** 年化美元，用于薪资区间条：月薪 ×12，GBP 粗略按 1.27 换算 */
  annualUSD(s) {
    if (!s) return null;
    const rate = { USD: 1, GBP: 1.27, EUR: 1.08 }[s[2]] || 1;
    const k = s[3] === "月" ? 12 : 1;
    return [s[0] * k * rate, s[1] * k * rate];
  },
  date(iso) {
    const d = new Date(iso);
    return `${d.getUTCFullYear()}-${String(d.getUTCMonth() + 1).padStart(2, "0")}-${String(d.getUTCDate()).padStart(2, "0")}`;
  },
  num: (n) => n.toLocaleString("en-US"),
};
window.STATUS = { open: "开放", unverified: "未确认", closed: "已关闭" };
