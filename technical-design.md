# 全球 AI & Web3 求职聚合平台 · 技术方案 V1.0

## 一、项目定位与核心目标
面向全球 AI、Web3 行业从业者，自动采集招聘网站、企业 Careers 页面、ATS 和招聘社区，经过 ETL、清洗、去重、分类与有效性检测，提供统一检索。核心能力：自动采集、数据聚合、智能分类、智能去重、生命周期管理、多维检索、采集监控。核心难点是稳定、低成本、可扩展的数据供应体系。

## 二、数据源规划
### 2.1 招聘平台
| 类型 | 平台 | 优先级 |
|---|---|---|
| Web3 | [Web3.career](https://web3.career/) | P0 |
| Web3 | [CryptoJobsList](https://cryptojobslist.com/) | P0 |
| Web3 | [Cryptocurrency Jobs](https://cryptocurrencyjobs.co/) | P1 |
| Web3 | [CryptoJobs](https://crypto.jobs/) | P1 |
| Web3 | [DeJob](https://www.dejob.top/) | P1 |
| AI | [AI Jobs](https://aijobs.net/)、[Dataaxy](https://dataaxy.com/) | P1 |
| AI | [Hugging Face Jobs](https://huggingface.co/jobs) | 待评估 |
| 创业公司 | [Wellfound](https://wellfound.com/)、[YC Jobs](https://www.ycombinator.com/jobs) | P1 |
| 远程 | [Remote OK](https://remoteok.com/)、[Remotive](https://remotive.com/) | P0 |
| 远程 | [We Work Remotely](https://weworkremotely.com/) | P1 |
| 综合 | [Adzuna](https://www.adzuna.com/) | P1 |
| 综合 | [LinkedIn](https://www.linkedin.com/jobs/)、[Indeed](https://www.indeed.com/)、[Glassdoor](https://www.glassdoor.com/) | P2 |
| 亚太 | [JobsDB](https://www.jobsdb.com/)、[Japan Dev](https://japan-dev.com/)、[TokyoDev](https://www.tokyodev.com/) | P2 |

候选来源尚未逐一实测；须核实接口、访问限制、费用及再分发授权。Web3.career、CryptoJobsList 优先评估 API 授权。Remotive 存在再分发限制。

### 2.2 企业 ATS
| ATS | 获取方式 | 优先级 |
|---|---|---|
| Greenhouse | Job Board API | P0 |
| Lever | Postings API | P0 |
| Ashby | Job Posting API | P0 |
| SmartRecruiters | Posting API | P0 |
| Personio | XML Feed | P1 |
| Recruitee | Careers API | P1 |
| Workable、Workday | 公开页面或获准接口 | P1 |
| Teamtailor、BambooHR | 页面或授权接口 | P2 |

```mermaid
flowchart TD
 A[多家企业] --> B[Greenhouse Adapter]
 A --> C[Lever Adapter]
 A --> D[Ashby Adapter]
 B --> E[统一采集平台]
 C --> E
 D --> E
```

### 2.3 招聘社区
Telegram：获准 API；Discord：授权 Bot；Hacker News Who is hiring：官方 API；Reddit、X：授权 API；GitHub：API；Newsletter：RSS 或授权邮件。社区岗位须标记第三方未验证。

### 2.4 企业名录
| 行业 | 赛道 | 示例 |
|---|---|---|
| AI | 基础模型 | OpenAI、Anthropic、Google DeepMind、Mistral |
| AI | Coding | Cursor、Replit、Lovable |
| AI | Agent / 应用 | Glean、Sierra、Perplexity |
| AI | 基础设施 | CoreWeave、Together AI、Hugging Face |
| Web3 | CEX | Binance、OKX、Bybit、Coinbase、Bitget |
| Web3 | 公链 | Solana、Aptos、Sui 生态 |
| Web3 | DeFi | Uniswap、Aave、dYdX |
| Web3 | 钱包与托管 | Ledger、Phantom、Fireblocks |
| Web3 | 支付与稳定币 | Circle、Tether、MoonPay |
| Web3 | 安全与数据 | Chainalysis、TRM Labs、CertiK |

通过获准使用的 Crunchbase、YC 名录、投资机构 Portfolio、生态名录持续发现企业。招聘平台负责发现增量，企业官网负责确认真实性与有效性。

## 三、整体技术架构
```mermaid
flowchart TD
 A[招聘平台 / ATS / 企业官网 / 社区] --> B[Source Registry / Scheduler / Queue]
 B --> C[API / HTML / Browser / Community Worker]
 C --> D[原始 JSON / HTML / 消息]
 D --> E[ETL: 标准化 / 去重 / 分类 / 状态 / 校验]
 E --> F[PostgreSQL / Search Index / Redis]
 F --> G[FastAPI]
 G --> H[求职网站]
 G --> I[管理后台]
 G --> J[订阅推送]
```
采用模块化单体 + 异步 Worker，不引入微服务、Kafka、Kubernetes。

## 四、数据采集引擎
| 优先级 | 策略 | 技术 | 成本 | 稳定性 |
|---|---|---|---|---|
| 1 | 官方 API | HTTPX | 极低 | 高 |
| 2 | RSS / XML | Feedparser | 极低 | 高 |
| 3 | HTML / JSON-LD | Scrapy、BeautifulSoup | 低 | 较高 |
| 4 | 动态网页 | Playwright | 中高 | 中 |
| 5 | 授权数据服务 | 商业 API | 付费 | 视供应商 |

```mermaid
flowchart TD
 A[采集任务及授权检查] --> B{API 或 Feed?}
 B -- 是 --> C[接口采集]
 B -- 否 --> D{静态页面可解析?}
 D -- 是 --> E[HTML / JSON-LD]
 D -- 否 --> F{允许动态渲染?}
 F -- 是 --> G[Playwright]
 F -- 否 --> H{授权商业数据?}
 H -- 是 --> I[数据接入]
 H -- 否 --> J[暂停 / 人工评估]
```
### 4.1 ATS 接口示例
```http
GET https://boards-api.greenhouse.io/v1/boards/{company}/jobs?content=true
GET https://api.lever.co/v0/postings/{company}?mode=json
GET https://api.ashbyhq.com/posting-api/job-board/{company}?includeCompensation=true
GET https://api.smartrecruiters.com/v1/companies/{company}/postings
```
company 为 ATS 企业标识；处理分页、区域部署及字段差异。新增同 ATS 企业通常只需配置。
### 4.2 网页解析
优先解析 schema.org/JobPosting JSON-LD、DOM CSS/XPath、RSS、内嵌 JSON 与允许使用的公开接口。动态页面通过 Playwright 执行 JS、等待列表、分页/滚动、提取链接、保存异常截图。HTTP 与 Browser Worker 独立并发部署。

## 五、反爬与 IP 池
| 问题 | 解决方案 |
|---|---|
| 429 | 限流、退避、Retry-After |
| 403 / IP 限制 | 暂停、核查权限或申请白名单 |
| 动态页面 | Playwright |
| DOM 变化 | 解析器版本、异常告警 |
| Timeout / 5xx | 有限重试、指数退避 |
| 地区差异 | 获准使用的区域节点 |
| 登录限制 | 官方授权 API |
| 验证码 / WAF | 暂停、申请授权 |
| 字段变动 | Schema 校验 |

第一期固定服务器 IP；第二期按需多区域云节点。数据中心代理仅按授权需求使用；住宅代理成本及隐私风险高，不优先。预留 Proxy Manager 管理合法出口、健康检测、区域路由、成本；不通过 IP 轮换规避明确访问限制。LinkedIn 不作为核心来源。

```yaml
source:
  name: greenhouse
  enabled: true
  fetch_type: api
  schedule:
    interval_minutes: 360
  rate_limit:
    requests_per_second: 1
    max_concurrency: 3
  retry:
    max_attempts: 3
    backoff_seconds: [30, 120, 600]
  circuit_breaker:
    failure_threshold: 5
    cooldown_minutes: 60
```
参数仅为初始示例，按来源政策调整；独立限流、熔断、重试。

## 六、任务调度
| 任务 | 频率 |
|---|---|
| 企业岗位同步 | 4–12 小时 |
| 招聘平台增量 | 1–6 小时 |
| 社区消息 | 15–60 分钟 |
| 有效性检查 | 24 小时 |
| 企业发现 | 每周 |
| 失败重试 | 退避策略 |
| 数据质量 | 每天 |

```mermaid
flowchart TD
 A[Celery Beat] --> B[Redis Queue]
 B --> C[API Worker]
 B --> D[HTML Worker]
 B --> E[Browser Worker]
 B --> F[Community Worker]
 C --> G[Raw Storage]
 D --> G
 E --> G
 F --> G
 G --> H[ETL Queue]
 H --> I[清洗与去重]
 I --> J[PostgreSQL]
```

## 七、ETL 数据处理
```mermaid
flowchart TD
 A[Extract] --> B[原始数据存储]
 B --> C[清洗与字段映射]
 C --> D[公司 / 薪资 / 地点标准化]
 D --> E[去重]
 E --> F[智能增强]
 F --> G[质量校验]
 G --> H[Load: 岗位主表 / 来源表 / 索引]
```
### 7.1 统一岗位结构
| 字段 | 含义 | 示例 |
|---|---|---|
| job_id | 内部 ID | UUID |
| company_id | 企业 ID | UUID |
| title | 原始标题 | Senior AI Engineer |
| normalized_title | 标准标题 | AI Engineer |
| industry / sub_industry | 行业及细分 | AI / Agent |
| job_category | 职能 | 软件工程 |
| seniority | 职级 | Senior |
| employment_type | 雇佣类型 | Full-time |
| work_mode | 办公方式 | Remote |
| remote_scope | 远程范围 | Worldwide |
| eligible_countries | 可申请国家 | US |
| country / city | 地点 | Singapore |
| salary_min / salary_max | 薪资上下限 | 100000 / 150000 |
| currency / salary_period | 币种及周期 | USD / Year |
| skills | 技术栈 | Python、LangGraph |
| visa_sponsorship | 签证支持 | Yes / No / Unknown |
| description | JD | 文本 |
| apply_url | 申请链接 | URL |
| published_at | 原始发布时间 | Timestamp |
| first_seen_at | 首次发现 | Timestamp |
| last_seen_at | 最近采集 | Timestamp |
| last_verified_at | 最近确认 | Timestamp |
| status | 招聘状态 | Open |
| verification_status | 验证状态 | Official / Unverified |

缺失字段为 null / Unknown；不能将首次发现时间冒充发布日期。
### 7.2 AI 数据增强
HTML 清洗、时间转换用 Python；薪资用正则；公司归一化用字典和实体匹配；地点用地理数据库；岗位分类、职级、技能、地域限制、签证支持采用规则优先 LLM 兜底；社区消息使用 LLM 结构化；跨语言去重使用 Embedding。仅处理新增或变化的数据。

```json
{
  "work_mode": "remote",
  "remote_scope": "country_restricted",
  "eligible_countries": ["US"],
  "worldwide_remote": false,
  "visa_sponsorship": "unknown"
}
```
示例依据 JD 中 Candidates must be based in the United States。

## 八、岗位去重
| 层级 | 策略 |
|---|---|
| L1 | source_id + external_job_id |
| L2 | 标准化官方申请 URL |
| L3 | 公司 + 岗位 + 地点 + 招聘编号 |
| L4 | JD Embedding + 业务字段 |
| L5 | 低置信度或冲突人工复核 |

去重不是删除来源。一个岗位可关联企业官网、Web3.career、Telegram 等多个来源。可信度优先级：官方 ATS / 官网 > 官方招聘账号 > 授权平台 > 社区。低优先级来源提供的独有薪资保留并标注来源。

## 九、岗位生命周期管理
```mermaid
stateDiagram-v2
 [*] --> Unverified
 Unverified --> Open: 官方确认
 Unverified --> Closed: 确认失效
 Open --> Closed: 确认下架
 Closed --> Open: 重新开放
 Open --> Unverified: 长期无法确认
```
| 场景 | 规则 |
|---|---|
| 官方 ATS 存在 | 开放 |
| 官方明确停止 | 关闭 |
| 完整同步连续两次缺失 | 进一步验证 |
| 404 / 410 持续出现 | 结合证据确认关闭 |
| 截止日期已过 | 关闭或复核 |
| 采集失败 | 保留原状态，标记可能过期 |
| 第三方未确认 | 未确认 |
| 社区长期未更新 | 待复核 |
| 关闭岗位再次出现 | 重新开放 |

采集失败不等于岗位关闭。增量 Feed 移除旧岗位也不等于关闭；必须确认完整同步。

## 十、数据库设计
PostgreSQL 核心表：companies、company_aliases、data_sources、company_sources、jobs、job_sources、job_versions、raw_records、crawl_tasks、crawl_runs、review_queue、job_subscriptions（二期）。

```mermaid
erDiagram
 COMPANIES ||--o{ JOBS : contains
 COMPANIES ||--o{ COMPANY_SOURCES : has
 DATA_SOURCES ||--o{ COMPANY_SOURCES : provides
 JOBS ||--o{ JOB_SOURCES : references
 DATA_SOURCES ||--o{ JOB_SOURCES : provides
 JOBS ||--o{ JOB_VERSIONS : records
 JOB_SOURCES ||--o{ RAW_RECORDS : contains
 DATA_SOURCES ||--o{ CRAWL_TASKS : schedules
 CRAWL_TASKS ||--o{ CRAWL_RUNS : executes
 CRAWL_RUNS ||--o{ RAW_RECORDS : collects
```
ODS：原始数据；DWD：清洗明细；DWS：去重聚合；ADS：搜索索引与统计。JSONB 保存原始 JSON，大型 HTML 与截图放 S3 / MinIO。

## 十一、技术栈
| 模块 | 选型 |
|---|---|
| 前端 | Next.js、TypeScript、Tailwind CSS、shadcn/ui |
| 后端 | FastAPI、SQLAlchemy、Pydantic、Alembic |
| 数据库 | PostgreSQL |
| 采集 | HTTPX、BeautifulSoup / Selectolax、Scrapy（按需）、Playwright |
| 消息采集 | 授权 API / SDK |
| 调度 | Celery、Redis、Celery Beat |
| ETL | Python |
| AI | LiteLLM、Structured Output |
| 向量检索 | pgvector |
| 搜索 | PostgreSQL FTS、pg_trgm；Meilisearch 按需 |
| 存储 | S3 / MinIO |
| 监控 | Sentry |
| 部署 | Docker Compose、Caddy / Nginx |

第一期无需 LangGraph、多 Agent：确定性流程采用传统 Workflow + 规则。

## 十二、工程目录
```text
career-platform/
├── apps/
│   ├── web/
│   ├── admin/
│   └── api/
├── collectors/
│   ├── core/ (base, http_client, browser, rate_limiter, proxy_manager)
│   ├── ats/ (greenhouse, lever, ashby, smartrecruiters)
│   ├── job_boards/ (web3career, cryptojobslist)
│   ├── websites/ (jsonld, generic_html)
│   └── communities/ (telegram, hackernews)
├── pipelines/ (extract, normalize, deduplicate, classify, validate, load)
├── services/ (company_discovery, job_verification, search, notifications)
├── workers/ (crawler_tasks, etl_tasks, verification_tasks)
├── database/ (models, migrations)
├── configs/ (companies.yaml, sources.yaml, taxonomy.yaml)
├── tests/
├── docs/technical-design.md
├── docker-compose.yml
└── README.md
```
```python
from abc import ABC, abstractmethod

class BaseCollector(ABC):
    @abstractmethod
    async def fetch_jobs(self, source_config):
        pass

    @abstractmethod
    def parse_job(self, raw_data):
        pass

    @abstractmethod
    async def verify_job(self, job):
        pass
```
返回结果还应包含完整同步、分页结束、成功状态等元数据。

## 十三、管理后台
数据源管理（增删、启停、策略）；企业管理（行业、网址、ATS）；任务管理（手动执行、重试、日志）；数据治理（重复、缺失、异常、复核）；成本统计（API、Token、流量、浏览器时长）。

示意仪表盘（模拟数据）：累计岗位 69,993，今日新增 386，成功率 98.6%，异常来源 2。近七日新增 210、324、290、175、152、310、386。来源运行状态：Greenhouse 21,032 正常；Lever 15,670 正常；Ashby 10,206 正常；Web3.career 8,510 正常；SmartRecruiters 6,021 超时；Telegram 8,554 解析异常。

## 十四、成本预估
默认 1000 家企业，每天同步 4 次，每次 2 个请求：每日 8000 请求，每月 240000 请求，平均 0.093 请求/秒；按响应 100 KB，月流量约 24 GB（不含详情、浏览器资源和重试）。

| 项目 | 月成本（人民币） |
|---|---:|
| 4 核 8G 云服务器 | 150–400 |
| 自建 PostgreSQL / Redis | 0 |
| 对象存储 | 10–50 |
| 网络流量 | 0–100 |
| LLM | 20–200 |
| 监控及域名 | 10–50 |
| IP 池 | 第一期不购买 |
| 合计 | 190–800 |

规划估算，非实时价格；不含商业数据授权、人工维护与额外浏览器集群。

## 十五、四周 MVP 计划
| 周次 | 任务 |
|---|---|
| 1 | 企业名录、4 个 ATS 采集器、调度、原始入库、100 家企业 |
| 2 | Job Schema、ETL、去重、AI 提取、生命周期及历史版本 |
| 3 | 列表与详情、检索筛选、企业页、申请跳转、管理后台 |
| 4 | 扩充至 500–1000 家、授权平台接入、异常及性能测试、上线 |

| 验收指标 | 目标 |
|---|---|
| 企业覆盖 | 500–1000 家 |
| ATS 适配器 | ≥4 |
| 开放岗位 | 争取 10000+ |
| 采集成功率 | ≥98% |
| 重复率 | ≤1% |
| 分类准确率 | ≥95% |
| 状态准确率 | ≥95% |
| 更新延迟 | ≤12 小时 |
| 搜索 P95 | ≤500ms |
| 来源可追溯 | 100% |

四周为个人开发的目标计划，不保证所有来源接入；准确率及重复率需人工标注测试集验证。

## 十六、长期护城河
1. 招聘数据聚合：统一检索。
2. 数据治理：重复、虚假、过期岗位及远程限制。
3. 招聘情报：招聘趋势、技能变化、薪资、AI 转型趋势。
4. AI Career Agent：简历匹配、推荐、能力差距、订阅。

积累历史数据，分析 AI 企业扩张、FDE / Agent / LLM Engineer 需求、真正全球 Remote 的企业、欧美与新加坡 Web3 薪资及技术栈需求。

## 十七、最终技术决策
| 决策 | 选择 |
|---|---|
| 核心来源 | 企业官方 ATS |
| 辅助来源 | 授权招聘平台及社区 |
| 采集架构 | Collector Adapter |
| 反爬 | API 优先、限流、退避、授权 |
| IP 池 | 预留，不采购 |
| ETL | 规则 + LLM 兜底 |
| 数据库 | PostgreSQL |
| 搜索 | FTS + pg_trgm |
| 调度 | Celery + Redis |
| 架构 | 模块化单体 + Worker |
| 部署 | Docker Compose |
| 一期目标 | 真实、有效、不重复的岗位库 |

下一步：专项数据源调研与可行性验证。清单字段包括公司名称、官网、行业、细分赛道、Careers URL、ATS 类型、企业标识、接口 URL、授权要求、聚合展示权限、采集方式、频率、测试结果、岗位数量、优先级。

本方案尚未实际运行采集器或逐一验证候选网站接口与商业授权条件。本文根据聊天中的 V1.0 方案整理，交互式组件转换为静态表格或 Mermaid，未重新开展数据源验证。
