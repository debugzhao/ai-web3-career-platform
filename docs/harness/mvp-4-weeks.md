# AI & Web3 求职聚合平台｜4 周 MVP 执行 Harness

```harness
project: AI & Web3 求职聚合平台
phase: 4 周 MVP
timezone: Asia/Shanghai
allow_self_verify: false        # 多个 Agent 会话互为验收方
milestones: [G1:20, G2:30, G3:20, G4:10, G5:20]
```

| 项目 | 内容 |
|---|---|
| 周期 | 2026-12-10 ～ 2027-01-06；每周三晚对照里程碑复盘一次（12-16、12-23、12-30），2027-01-06 交付 |
| 依据 | [技术方案 V1.0](../../technical-design.md) 全文 · [M0 一天版 harness](m0-one-day-launch.md)（本阶段的起点） |
| 执行者 | 多个 AI 编码 Agent 会话并行认领、互为验收方；1 名人工（项目负责人）负责待决策事项、账号与密钥、对外申请授权、人工标注复核 |
| 已定约束 | 模块化单体 + 异步 Worker，不引入微服务、Kafka、Kubernetes；PostgreSQL + Redis + Celery；FastAPI + Next.js；Docker Compose 部署 |

> **一句话结论**：在 M0 已上线的基础上，用 31 个任务把平台升级成技术方案 §15 定义的 MVP：4 个以上 ATS 适配器、500 家以上企业、带分类和去重的岗位库、详情页、企业页和管理后台，并用人工标注测试集证明各项验收指标达标。完成度按 5 个里程碑的权重计算。**最大风险是 3 项必须由项目负责人尽早拍板的事：分类体系 D-03（12-17 前）、LLM 供应商与预算 D-02（12-18 前）、人工标注人力 D-06（12-24 前）**。它们分别卡住岗位分类、AI 增强和指标验收。

---

## 1. 执行协议（人和 Agent 都必须遵守）

本文档是本阶段进度的**唯一事实来源**。任务状态只存在每张任务卡的 ```` ```task ```` 块里；第 3 节「进度总览」由脚本生成。不要另建看板，也不要手改总览。

### 1.1 冷启动流程（每次新会话都从这里开始）

Agent 不记得上一次会话做过什么，所以每次都按同一流程重建上下文：

1. 运行 `node scripts/harness/harness.mjs check docs/harness/mvp-4-weeks.md`，确认文档处于一致状态。有错误先修错误：修正任务块，或在第 6 节登记问题。
2. 读第 2 节（目标、约束、不做清单）和第 7 节日志最近 20 行，了解当前进展。
3. 如果有自己名下 `doing` 且租约未过期的任务，继续做它；否则先看有没有负责人不是自己的 `verifying` 任务需要验收，再运行 `next` 挑第一个可认领任务。
4. 用 `claim` 认领任务，再读该任务卡的全部字段，以及卡片「来源」指向的技术方案原文。
5. 执行任务，然后按 1.4 节提交待验。
6. 会话结束前，把未完成的发现写进任务卡或日志，不要只留在对话里。

**开工前提**：M0 harness 的里程碑完成度必须是 100 / 100。否则先回到 [M0 harness](m0-one-day-launch.md) 完成剩余任务。本文档所有任务都默认 M0 的代码、表结构和名录已经存在。

执行者名字统一用 `agent-<会话短名>`，例如 `agent-a`；人工用 `owner-human`。同一会话全程使用同一个名字。

### 1.2 状态机

| 状态 | 含义 | 进入条件 |
|---|---|---|
| `todo` | 未开始 | 初始状态 |
| `doing` | 进行中 | 用 `claim` 认领：依赖全部 `done`（或卡片标了 `start_with_mock: true`），且尝试次数未超出预算 |
| `verifying` | 待验证 | 交付物已提交，填好 `commit`，等待独立验收 |
| `done` | 已完成 | 见 1.4 节完成门槛，由验收方设置 |
| `blocked` | 阻塞 | 填好 `blocked_reason`、`blocker_owner`、`unblock_by`，并在第 6 节登记 |
| `dropped` | 已取消 | 范围变化；填 `drop_reason`，任务卡不删除 |

允许的流转：`todo → doing → verifying → done`；任何未完成状态都可以 `→ blocked`；`blocked → todo`（解除阻塞后重新排队）；`verifying → doing`（验收不通过，打回返工）；`todo / blocked → dropped`（需要项目负责人同意）。

### 1.3 认领与并发

- 认领用 `claim`，脚本会写入 `owner`、`lease_until`，并把 `attempts` 加 1。默认租约 4 小时，长任务用 `--hours 8`。
- 租约过期且没有续期的任务，其他执行者可以重新认领。要续期就重新 `set` 一次 `lease_until`。
- 不同执行者同时改本文件时，提交前先 `git pull`。冲突只会出现在各自的任务块和日志末尾，保留双方内容后重新 `sync` 即可。
- 多个 Agent 并行时，各自在独立的 git worktree 和分支上开发；涉及数据库迁移的任务，合并前先 rebase 到主分支并重新生成迁移序号，避免 Alembic 出现多个 head。

### 1.4 完成门槛与独立验收

标记 `done` 必须同时满足以下条件，`set` 命令会自动检查，缺一项就拒绝写入：

1. 「验收标准」逐条通过。
2. 「验证方式」里的命令由**验收方**实际执行过：验收方是执行者以外的另一个 Agent 会话、CI 或人工。
3. 填好 `commit`（提交哈希）和 `verified_by`（验收方）。
4. 「完成证据」写明执行的命令、退出码、关键输出摘要（通过条数、指标数值、截图位置等）。
5. 依赖任务全部 `done`。

执行者最多只能把任务推进到 `verifying`。原因是：执行者自己验收，容易对未覆盖的情况视而不见。

### 1.5 预算与停止条件

- 每个任务有 `max_attempts`（默认 3）和 `timebox`（预估工时的 1.5 倍）。
- 满足以下任一条件时，停止重试，把任务转为 `blocked` 并上报：尝试次数用完；超出时间盒；同一个错误连续出现两次且没有新思路。
- 遇到文档没有定义的产品规则或技术决策，**停下来登记到第 6 节**，不要自行发明。能安全降级的，按第 6 节「未决时的降级方案」先推进。
- 需要注册账号、开通付费服务、填写密钥、对外发送授权申请的步骤，一律交给人工：把任务转为 `blocked`，`blocker_owner` 填 `owner-human`。

### 1.6 命令速查

```bash
node scripts/harness/harness.mjs check docs/harness/mvp-4-weeks.md [--git]
node scripts/harness/harness.mjs next  docs/harness/mvp-4-weeks.md
node scripts/harness/harness.mjs claim docs/harness/mvp-4-weeks.md <任务ID> --owner agent-a --hours 8
node scripts/harness/harness.mjs set   docs/harness/mvp-4-weeks.md <任务ID> status=verifying commit=<哈希> --actor agent-a --note "说明"
node scripts/harness/harness.mjs set   docs/harness/mvp-4-weeks.md <任务ID> status=done verified_by=agent-b --actor agent-b --note "验收结论"
node scripts/harness/harness.mjs sync  docs/harness/mvp-4-weeks.md
```

`claim` 和 `set` 会自动追加日志、重新生成总览。回写本文档的提交使用 `docs(harness): <说明>`；代码提交遵循 Conventional Commits，只用英文。

---

## 2. 目标、约束与范围

### 2.1 目标与完成度定义

| 目标 | 判定口径（可量化） |
|---|---|
| O1：真实、有效、不重复的岗位库 | 技术方案 §15 验收指标全部达标：企业覆盖 500–1000 家；ATS 适配器 ≥ 4；开放岗位争取 10000+；采集成功率 ≥ 98%；重复率 ≤ 1%；分类准确率 ≥ 95%；状态准确率 ≥ 95%；更新延迟 ≤ 12 小时；搜索 P95 ≤ 500ms；来源可追溯 100% |
| O2：可用的求职产品 | 列表、多维筛选、详情页、企业页、申请跳转在生产环境可用 |
| O3：可运营 | 管理后台能增删启停数据源和企业、手动重跑任务、查看采集日志和监控 |

阶段完成 = 里程碑完成度 100 / 100。「开放岗位 10000+」是技术方案中的「争取」目标：达不到时在 MVP-QA-02 报告中写明实际值和原因，不阻塞里程碑。

### 2.2 里程碑

里程碑下的任务**全部** `done` 才计入该里程碑权重，不计部分分。P2 任务不挂里程碑，不影响完成度。

| 里程碑 | 内容 | 权重 | 对应任务 | 对应方案条目 |
|---|---|---|---|---|
| G1 | 采集与调度底座：完整表结构、Celery 调度、原始数据存储、第 4 个 ATS、按来源限流熔断 | 20 | MVP-INFRA-01、MVP-INFRA-02、MVP-ETL-01、MVP-COL-01、MVP-COL-02 | §3、§4、§5、§6、§10、§15 第 1 周 |
| G2 | 数据治理：标准化、分类、AI 增强、五层去重、生命周期与历史版本、质量校验 | 30 | MVP-ETL-02 ～ MVP-ETL-09 | §7、§8、§9、§15 第 2 周 |
| G3 | 求职前台：检索接口、列表筛选、详情页、企业页 | 20 | MVP-API-01、MVP-WEB-01、MVP-WEB-02、MVP-WEB-03 | §11、§15 第 3 周 |
| G4 | 管理后台：数据源与企业管理、任务管理与监控 | 10 | MVP-ADM-01、MVP-ADM-02 | §13、§15 第 3 周 |
| G5 | 规模、验收与上线：扩充名录、授权平台调研、标注测试集、指标评测、性能与异常测试、生产部署 | 20 | MVP-COL-03、MVP-COL-04、MVP-COL-06、MVP-QA-01 ～ MVP-QA-04、MVP-OPS-01、MVP-OPS-02 | §14、§15 第 4 周与验收指标 |

### 2.3 全局约束（红线）

| 类别 | 约束 | 来源 |
|---|---|---|
| 架构 | 模块化单体 + 异步 Worker；不引入微服务、Kafka、Kubernetes；第一期不使用 LangGraph 和多 Agent，确定性流程用传统 Workflow + 规则 | 技术方案 §3、§11 |
| 技术 | 后端 FastAPI、SQLAlchemy、Pydantic、Alembic；调度 Celery + Celery Beat + Redis；数据库 PostgreSQL（含 pgvector、pg_trgm）；对象存储 S3 / MinIO；LLM 调用统一经 LiteLLM 并使用结构化输出；监控 Sentry | 技术方案 §11 |
| 技术 | 目录结构按技术方案 §12；沿用 M0 的 `BaseCollector`、`NormalizedJob`，扩展而不是重写 | 技术方案 §12 |
| 合规 | 采集优先级：官方 API > RSS / XML > HTML / JSON-LD > Playwright > 授权数据服务；每个来源都要先过授权检查，未获授权的平台不采集 | 技术方案 §4 |
| 合规 | 每个来源独立配置限流、重试、熔断；遇到 403、验证码、WAF 时暂停该来源，不通过 IP 轮换绕过；LinkedIn 不作为来源；第一期不采购 IP 池 | 技术方案 §5 |
| 数据 | 缺失字段为 `null` 或 `Unknown`；不能用 `first_seen_at` 冒充 `published_at` | 技术方案 §7.1 |
| 数据 | 去重不删除来源：一个岗位关联多个来源，可信度为官方 ATS / 官网 > 官方招聘账号 > 授权平台 > 社区 | 技术方案 §8 |
| 数据 | 采集失败不等于岗位关闭；增量 Feed 中消失也不等于关闭，必须由完整同步确认 | 技术方案 §9 |
| 成本 | LLM 和 Embedding 只处理新增或变化的数据；每次调用记录 Token 用量；月度总成本在 D-02 确定的预算内 | 技术方案 §7.2、§14 |
| 安全 | 密钥只放环境变量，不写入仓库、日志和前端产物；对外的网站只用只读数据库账号；管理后台必须鉴权（方式见 D-05） | 通用安全要求 |
| 质量 | 新增模块必须同时提交单元测试；`make test` 不通过不得提交待验；测试不访问外网 | 通用质量要求 |
| 流程 | 改动用户可见流程的任务，须在真实浏览器里连真实后端走通主流程，并至少覆盖一次带旧状态的场景（如带旧查询参数的链接） | 编写指南 §3 |
| 流程 | 提交信息遵循 Conventional Commits，只用英文；不提交 `.env` 和密钥 | 仓库协作规范 |

**统一的环境与命令**（MVP-INFRA-01、MVP-INFRA-02 负责落地，之后所有任务的「验证方式」都基于它们）：

| 名称 | 含义 |
|---|---|
| `make up` | `docker compose up -d` 启动 postgres、redis、minio、api、worker、beat、web |
| `make migrate` | `uv run alembic upgrade head` |
| `make test` | 运行全部 Python 与前端单元测试 |
| `API_URL` | 接口地址，本地 `http://localhost:8000` |
| `WEB_URL` | 网站地址，本地 `http://localhost:3000` |
| `ADMIN_URL` | 管理后台地址，本地 `http://localhost:3001` |
| `DATABASE_URL` / `REDIS_URL` / `S3_ENDPOINT` | 数据库、Redis、对象存储连接配置 |

### 2.4 本阶段不做

| 内容 | 原因 / 计划时间 |
|---|---|
| 订阅推送（`job_subscriptions`） | 技术方案 §10 标为二期 |
| 招聘社区来源（Telegram、Discord、Reddit、X、HN、Newsletter） | 技术方案 §15 四周计划未包含；需逐个申请授权，二期 |
| P1、P2 级 ATS（Personio、Recruitee、Workable、Workday、Teamtailor、BambooHR） | 验收只要求 ≥ 4 个适配器；二期按名录中的实际分布补充 |
| Playwright 动态页面采集、通用 HTML / JSON-LD 采集器 | 第一期以官方 ATS 为核心来源；二期按需要接入的企业官网再做 |
| LinkedIn、Indeed、Glassdoor | 技术方案 §5 明确不作为核心来源 |
| Proxy Manager、IP 池采购 | 技术方案 §5、§17：预留，不采购 |
| Meilisearch | 技术方案 §11：按需；先用 PostgreSQL FTS + pg_trgm |
| 成本统计页（API、Token、流量、浏览器时长） | 技术方案 §13 的后台功能之一，排在 P2 之后，二期做；本阶段只在日志中记录 Token 用量 |
| 招聘情报、AI Career Agent、简历匹配 | 技术方案 §16 长期规划 |

---

## 3. 进度总览

<!-- harness:overview:start -->
> 本节由 `harness.mjs sync` 根据任务卡的 task 块生成，不要手改。状态以任务卡为准。

| 状态 | 数量 |
|---|---|
| 未开始 `todo` | 31 |
| 进行中 `doing` | 0 |
| 阻塞 `blocked` | 0 |
| 待验证 `verifying` | 0 |
| 已完成 `done` | 0 |
| 已取消 `dropped` | 0 |

**任务完成率**：0 / 31（0%，不含已取消任务）

### 里程碑

| 里程碑 | 权重 | 任务数 | 已完成 | 达成 |
|---|---|---|---|---|
| G1 | 20 | 5 | 0 | — |
| G2 | 30 | 8 | 0 | — |
| G3 | 20 | 4 | 0 | — |
| G4 | 10 | 2 | 0 | — |
| G5 | 20 | 9 | 0 | — |

**里程碑完成度**：0 / 100（里程碑下任务全部完成才计入权重，不计部分分）

### 进行中

无

### 待验证

无

### 阻塞

无
<!-- harness:overview:end -->

---

## 4. 关键路径与依赖

| 序 | 节点 | 计划日期 | 说明 |
|---|---|---|---|
| 1 | MVP-INFRA-01 | 12-10 ～ 12-11 | 完整表结构是几乎所有任务的前提 |
| 2 | MVP-INFRA-02 → MVP-ETL-01 | 12-11 ～ 12-14 | 调度和原始数据存储，后面的 ETL 都读 `raw_records` |
| 3 | MVP-ETL-02 → MVP-ETL-04 | 12-15 ～ 12-18 | 标准化后才能分类；ETL-04 依赖 D-03 分类体系 |
| 4 | MVP-ETL-05、MVP-ETL-06 → MVP-ETL-07 | 12-18 ～ 12-23 | AI 增强与去重；依赖 D-02 LLM 供应商 |
| 5 | MVP-QA-01 → MVP-QA-02 | 12-24 ～ 12-31 | 标注测试集和指标评测；依赖 D-06 人工标注 |
| 6 | MVP-OPS-01 → MVP-OPS-02 | 12-31 ～ 01-06 | 生产部署与上线；依赖 D-01 服务器 |

可并行的任务线：

- **线 A（前台）**：MVP-API-01 只依赖 MVP-INFRA-01；MVP-WEB-01、MVP-WEB-02、MVP-WEB-03 标了 `start_with_mock: true`，可以按接口契约提前开发。
- **线 B（采集扩展）**：MVP-COL-01（SmartRecruiters）、MVP-COL-03（名录扩到 300 家）、MVP-COL-04（授权平台调研）互不依赖，第一周即可开工。
- **线 C（管理后台）**：MVP-ADM-01 在 MVP-API-01 完成后开工，与线 A 并行。
- **线 D（数据治理）**：MVP-ETL-03（薪资）、MVP-ETL-08（生命周期）只依赖 MVP-ETL-01，可与 MVP-ETL-02 并行。

---

## 5. 任务清单

优先级：`P0` 关键路径，延误会推迟整体交付；`P1` 本阶段必须完成；`P2` 应该完成，资源紧张时可以顺延；`P3` 加分项，不计入完成度。

### 5.1 基础设施

#### MVP-INFRA-01 迁移到 SQLAlchemy + Alembic 并建立完整表结构

```task
id: MVP-INFRA-01
priority: P0
milestone: G1
deps: []
status: todo
owner: -
lease_until: -
attempts: 0
max_attempts: 3
timebox: 9h
commit: -
verified_by: -
```

- **目标**：数据库从 M0 的手写 SQL 升级为 Alembic 管理的迁移，具备技术方案 §10 的全部核心表，M0 线上数据无损迁移。
- **来源**：技术方案 §7.1（统一岗位结构）、§10（核心表与 ER 图）、§11（SQLAlchemy、Alembic）
- **输入与依赖**：无前置任务（以 M0 完成为前提）。先读 M0 的 `database/schema.sql`。
- **交付物**：
  1. `database/models/`：`companies`、`company_aliases`、`data_sources`、`company_sources`、`jobs`、`job_sources`、`job_versions`、`raw_records`、`crawl_tasks`、`crawl_runs`、`review_queue` 的 SQLAlchemy 模型；`jobs` 包含 §7.1 全部字段（含 `normalized_title`、`job_category`、`seniority`、`remote_scope`、`eligible_countries`、`skills`、`visa_sponsorship`、`last_verified_at`、`verification_status`）
  2. `database/migrations/`：Alembic 初始迁移，加上一个把 M0 数据搬入新结构的数据迁移（M0 的 `source + external_job_id` 写入 `job_sources`）
  3. 启用 `pgvector`、`pg_trgm` 扩展；`jobs` 上建全文检索与 trigram 索引
  4. 只读角色 `career_readonly` 的授权迁移
  5. `tests/database/test_migrations.py`
- **约束**：同全局约束；迁移必须可回滚（`downgrade` 可执行）。
- **验收标准**：
  1. 空库执行 `make migrate` 成功，11 张核心表都存在，外键关系与技术方案 §10 的 ER 图一致
  2. 在导入 M0 数据快照的库上执行迁移：迁移前后 `open` 岗位数一致，每个岗位至少有 1 条 `job_sources` 记录
  3. `alembic downgrade -1` 再 `upgrade head` 均成功
  4. `alembic heads` 只有一个 head
  5. `career_readonly` 不能写任何表
- **验证方式**：
  ```bash
  make up && make migrate
  uv run pytest tests/database/test_migrations.py -v
  uv run alembic downgrade -1 && uv run alembic upgrade head && uv run alembic heads
  ```
- **完成证据**：-

#### MVP-INFRA-02 搭建 Celery 调度、Worker 分组与 Docker Compose 环境

```task
id: MVP-INFRA-02
priority: P0
milestone: G1
deps: [MVP-INFRA-01]
status: todo
owner: -
lease_until: -
attempts: 0
max_attempts: 3
timebox: 9h
commit: -
verified_by: -
```

- **目标**：采集和 ETL 从 M0 的命令行脚本变成由 Celery Beat 按频率调度、按 Worker 类型分队列执行的任务。
- **来源**：技术方案 §3（架构图）、§6（任务频率表与调度流程图）、§11（Celery、Redis、Docker Compose）
- **输入与依赖**：前置 MVP-INFRA-01。M0 的定时任务（GitHub Actions）在本任务完成并部署后由 MVP-OPS-01 下线，本任务不动它。
- **交付物**：
  1. `docker-compose.yml`：postgres、redis、minio、api、worker-api、worker-etl、beat、web 服务，含健康检查（admin 服务由 MVP-ADM-01 加入）
  2. `workers/celery_app.py`：队列 `crawl_api`、`etl`、`verification`；HTML、Browser、Community 队列先预留名称，不启动 Worker
  3. `workers/crawler_tasks.py`、`workers/etl_tasks.py`、`workers/verification_tasks.py`：采集完成后把结果投递到 ETL 队列
  4. Beat 计划：企业岗位同步每 6 小时、有效性检查每 24 小时、数据质量检查每天一次（频率在 `configs/sources.yaml` 中可配置）
  5. 每次运行写 `crawl_tasks`、`crawl_runs`
  6. `Makefile`：`up`、`down`、`migrate`、`test`、`logs`
- **约束**：同全局约束
- **验收标准**：
  1. `make up` 后所有服务健康检查通过
  2. 手动触发单个企业的同步任务，`crawl_runs` 新增一条成功记录，ETL 任务随后被执行
  3. 停止 `worker-etl` 时采集仍能完成，ETL 任务在队列中积压；重启后积压被消费，没有丢失
  4. 同一企业的同步任务重复投递时，同一时刻只有一个在执行（任务锁）
  5. Beat 计划中的频率与 `configs/sources.yaml` 配置一致，修改配置后重启 beat 即生效
- **验证方式**：
  ```bash
  make up && docker compose ps
  uv run python -m workers.cli trigger-sync --company <任一 slug> --wait
  uv run pytest tests/workers -v
  ```
- **完成证据**：-

#### MVP-INFRA-03 接入 Sentry 与采集运行指标

```task
id: MVP-INFRA-03
priority: P2
deps: [MVP-INFRA-02]
status: todo
owner: -
lease_until: -
attempts: 0
max_attempts: 2
timebox: 3h
commit: -
verified_by: -
```

- **目标**：API、Worker 的异常能在 Sentry 中看到，并带上来源、企业等上下文。
- **来源**：技术方案 §11（监控：Sentry）、§13（采集监控）
- **输入与依赖**：前置 MVP-INFRA-02；Sentry DSN 由人工提供（未提供时用环境变量开关关闭，不阻塞其他任务）。
- **交付物**：
  1. `apps/api`、`workers` 中的 Sentry 初始化，DSN 通过 `SENTRY_DSN` 配置，未配置时不启用
  2. 采集异常事件附带 `source`、`company_slug`、`crawl_run_id` 标签
- **约束**：上报内容中不得包含连接串和密钥。
- **验收标准**：
  1. 设置 `SENTRY_DSN` 后人为触发一次采集异常，Sentry 收到事件且标签齐全
  2. 未设置 `SENTRY_DSN` 时服务正常启动，不报错
  3. 上报的事件中搜不到 `DATABASE_URL` 的值
- **验证方式**：
  ```bash
  SENTRY_DSN=<测试 DSN> uv run python -m workers.cli raise-test-error
  uv run pytest tests/observability -v
  ```
- **完成证据**：-

### 5.2 数据采集

#### MVP-COL-01 实现 SmartRecruiters 采集器

```task
id: MVP-COL-01
priority: P1
milestone: G1
deps: []
status: todo
owner: -
lease_until: -
attempts: 0
max_attempts: 3
timebox: 4.5h
commit: -
verified_by: -
```

- **目标**：ATS 适配器达到 4 个，名录中使用 SmartRecruiters 的企业可被采集。
- **来源**：技术方案 §2.2（SmartRecruiters P0）、§4.1（`api.smartrecruiters.com/v1/companies/{company}/postings`）、§15（ATS 适配器 ≥ 4）
- **输入与依赖**：无前置任务，复用 M0 的 `BaseCollector` 和 `http_client`。
- **交付物**：
  1. `collectors/ats/smartrecruiters.py`：处理分页（`offset` / `limit`）直到取完
  2. `tests/fixtures/smartrecruiters/*.json`（含多页样本）与 `tests/collectors/test_smartrecruiters.py`
  3. `configs/companies.yaml` 中新增至少 5 家实测可用的 SmartRecruiters 企业
- **约束**：同全局约束
- **验收标准**：
  1. 用 fixture 解析出的 `title`、`external_job_id`、`apply_url`、`location_raw`、`published_at` 与 fixture 原值一致
  2. 3 页的 fixture 全部取完后 `is_full_sync` 为 `True`，岗位数等于 3 页之和
  3. 第 2 页请求失败时 `succeeded` 为 `False`、`is_full_sync` 为 `False`，不会导致第 3 页之后的岗位被判定为下架
  4. 新增的 5 家企业实测接口返回 200 且岗位数 ≥ 1
- **验证方式**：
  ```bash
  uv run pytest tests/collectors/test_smartrecruiters.py -v
  uv run python collectors/tools/verify_companies.py configs/companies.yaml --ats smartrecruiters
  ```
- **完成证据**：-

#### MVP-COL-02 实现来源注册表与按来源的限流、重试和熔断

```task
id: MVP-COL-02
priority: P1
milestone: G1
deps: [MVP-INFRA-02]
status: todo
owner: -
lease_until: -
attempts: 0
max_attempts: 3
timebox: 6h
commit: -
verified_by: -
```

- **目标**：每个来源的采集策略由配置决定，某个来源持续出错时自动熔断，不拖累其他来源。
- **来源**：技术方案 §3（Source Registry）、§5（问题与对策表、`source` YAML 示例）
- **输入与依赖**：前置 MVP-INFRA-02。
- **交付物**：
  1. `configs/sources.yaml`：按技术方案 §5 的结构为每个 ATS 配置 `enabled`、`fetch_type`、`schedule`、`rate_limit`、`retry`、`circuit_breaker`
  2. `collectors/core/rate_limiter.py`：基于 Redis 的按来源令牌桶，多个 Worker 进程共享
  3. `collectors/core/circuit_breaker.py`：连续失败达到阈值后熔断，冷却期内跳过该来源并记录 `crawl_runs.status=skipped_circuit_open`
  4. 同步配置到 `data_sources` 表
  5. `tests/collectors/test_rate_limiter.py`、`test_circuit_breaker.py`
- **约束**：同全局约束
- **验收标准**：
  1. 两个 Worker 进程同时采集同一来源时，合计请求速率不超过 `requests_per_second`（误差 ≤ 10%）
  2. 连续失败达到 `failure_threshold` 后，冷却期内该来源的任务全部跳过，其他来源照常运行
  3. 冷却期结束后的第一次请求成功即恢复，失败则重新进入冷却
  4. 熔断期间不改动该来源下任何岗位的状态（与「采集失败保留原状态」一致）
  5. `enabled: false` 的来源不会被调度
- **验证方式**：
  ```bash
  uv run pytest tests/collectors/test_rate_limiter.py tests/collectors/test_circuit_breaker.py -v
  ```
- **完成证据**：-

#### MVP-COL-03 将企业名录扩充到 300 家

```task
id: MVP-COL-03
priority: P1
milestone: G5
deps: []
status: todo
owner: -
lease_until: -
attempts: 0
max_attempts: 4
timebox: 9h
commit: -
verified_by: -
```

- **目标**：名录从 M0 的 100 家扩到 300 家，为第 4 周达到 500 家打基础。
- **来源**：技术方案 §2.4（企业名录与发现渠道）、§15（企业覆盖 500–1000 家）、§17 下一步（数据源调研清单字段）
- **输入与依赖**：无前置任务。按技术方案 §17 的清单字段补全名录：公司名称、官网、行业、细分赛道、Careers URL、ATS 类型、企业标识、接口 URL、授权要求、采集方式、频率、测试结果、岗位数量、优先级。
- **交付物**：
  1. `configs/companies.yaml`：`enabled: true` 的企业 ≥ 300 家，字段按上述清单补全
  2. `docs/data/company-verification-mvp.md`：实测报告，含按行业、细分赛道、ATS 的分布统计，以及使用了本阶段尚不支持的 ATS 的企业清单（为二期选型提供依据）
- **约束**：只用获准使用的公开渠道发现企业（YC 名录、投资机构 Portfolio、生态名录、企业官网），不抓取需要登录或付费的数据。
- **验收标准**：
  1. `enabled: true` 的企业 ≥ 300 家，AI 和 Web3 各 ≥ 100 家，技术方案 §2.4 表中列出的每个细分赛道至少 5 家
  2. 每家启用企业实测接口返回 200 且岗位数 ≥ 1
  3. `slug` 和 `(ats, ats_slug)` 无重复
  4. 报告的统计数字与校验脚本最新一次输出一致
- **验证方式**：
  ```bash
  uv run python collectors/tools/verify_companies.py configs/companies.yaml --report /tmp/verify.md
  ```
- **完成证据**：-

#### MVP-COL-04 调研招聘平台的 API 授权与可行性

```task
id: MVP-COL-04
priority: P1
milestone: G5
deps: []
status: todo
owner: -
lease_until: -
attempts: 0
max_attempts: 3
timebox: 6h
commit: -
verified_by: -
```

- **目标**：弄清楚 P0 招聘平台能否合法接入、怎么接入、要花多少钱，给 D-07 提供决策依据。
- **来源**：技术方案 §2.1（候选来源尚未逐一实测；Web3.career、CryptoJobsList 优先评估 API 授权；Remotive 存在再分发限制）、§15 第 4 周「授权平台接入」
- **输入与依赖**：无前置任务。**对外发送授权申请属于人工操作**：Agent 准备申请邮件草稿，由项目负责人审阅后发送。
- **交付物**：
  1. `docs/data/job-board-feasibility.md`：逐个评估 Web3.career、CryptoJobsList、Remote OK、Remotive、Adzuna，每个平台写明：有无官方 API 或 Feed、访问限制、费用、服务条款中关于再分发与聚合展示的原文要点及链接、结论（可接入 / 需申请 / 不可接入）、建议优先级
  2. 需申请授权的平台各附一份申请邮件草稿
- **约束**：只阅读公开文档和服务条款，不注册账号、不调用需要密钥的接口。
- **验收标准**：
  1. 5 个平台都有结论，且每个结论都附有服务条款或 API 文档的链接
  2. 每个「可接入」结论都写明允许展示的字段范围和署名要求
  3. 报告末尾给出推荐接入顺序，并在第 6 节 D-07 的「结论」栏引用本报告
- **验证方式**：
  ```bash
  grep -cE '^### ' docs/data/job-board-feasibility.md   # 应 ≥ 5
  grep -nE '结论[:：]' docs/data/job-board-feasibility.md
  ```
- **完成证据**：-

#### MVP-COL-05 接入首个获得授权的招聘平台

```task
id: MVP-COL-05
priority: P2
deps: [MVP-COL-04, MVP-ETL-06]
status: todo
owner: -
lease_until: -
attempts: 0
max_attempts: 4
timebox: 9h
commit: -
verified_by: -
```

- **目标**：在官方 ATS 之外，接入一个授权招聘平台补充增量岗位，并与已有岗位正确合并。
- **来源**：技术方案 §2.1、§8（多来源关联与可信度优先级）、§15 第 4 周「授权平台接入」
- **输入与依赖**：前置 MVP-COL-04（可行性结论）、MVP-ETL-06（跨来源去重）；需要 D-07 已有「可接入」的平台且密钥已由人工配置。D-07 结论为「无可接入平台」时，本任务转 `dropped`。
- **交付物**：
  1. `collectors/job_boards/<平台名>.py` 及测试
  2. `configs/sources.yaml` 中该平台的配置，`fetch_type`、频率按平台限制设置
- **约束**：只展示授权允许的字段；平台岗位的 `verification_status` 为 `Unverified`，除非与官方 ATS 岗位合并。
- **验收标准**：
  1. 平台岗位与已有官方 ATS 岗位重复时，合并为同一个 `job`，`job_sources` 中出现两条来源，主字段以官方 ATS 为准
  2. 平台独有的薪资信息被保留，并标注来源
  3. 仅存在于平台的岗位标记为 `Unverified`
  4. 请求速率与配额符合平台限制
- **验证方式**：
  ```bash
  uv run pytest tests/collectors/job_boards -v
  uv run python -m workers.cli trigger-sync --source <平台名> --wait
  ```
- **完成证据**：-

#### MVP-COL-06 将企业名录扩充到 500 家以上并完成全量同步

```task
id: MVP-COL-06
priority: P1
milestone: G5
deps: [MVP-COL-03, MVP-COL-02, MVP-COL-01]
status: todo
owner: -
lease_until: -
attempts: 0
max_attempts: 4
timebox: 9h
commit: -
verified_by: -
```

- **目标**：达到技术方案 §15「企业覆盖 500–1000 家」的验收指标，并在这个规模下稳定完成全量同步。
- **来源**：技术方案 §15 第 4 周「扩充至 500–1000 家」及验收指标
- **输入与依赖**：前置 MVP-COL-03、MVP-COL-02（规模变大后必须有限流熔断）、MVP-COL-01。
- **交付物**：
  1. `configs/companies.yaml`：`enabled: true` 的企业 ≥ 500 家
  2. `docs/data/company-verification-mvp.md` 更新统计
  3. 一次全量同步的运行记录（`crawl_runs` 汇总）
- **约束**：同 MVP-COL-03。
- **验收标准**：
  1. `enabled: true` 的企业 ≥ 500 家，每家实测接口返回 200 且岗位数 ≥ 1
  2. 一轮全量同步的企业成功率 ≥ 98%
  3. 一轮全量同步在 6 小时调度周期内完成（记录实际耗时）
  4. 同步完成后 `open` 岗位数已记录在完成证据中（目标 10000+，未达到时写明原因，不阻塞本任务）
- **验证方式**：
  ```bash
  uv run python collectors/tools/verify_companies.py configs/companies.yaml --report /tmp/verify.md
  uv run python -m workers.cli trigger-sync --all --wait
  psql "$DATABASE_URL" -c "select status, count(*) from crawl_runs where started_at > now() - interval '7 hours' group by status;"
  ```
- **完成证据**：-

### 5.3 ETL 与数据治理

#### MVP-ETL-01 原始记录落库与增量变更检测

```task
id: MVP-ETL-01
priority: P0
milestone: G1
deps: [MVP-INFRA-01, MVP-INFRA-02]
status: todo
owner: -
lease_until: -
attempts: 0
max_attempts: 3
timebox: 6h
commit: -
verified_by: -
```

- **目标**：每次采集的原始数据都被保存，可追溯、可重放；后续 ETL 只处理新增或变化的记录，控制 LLM 成本。
- **来源**：技术方案 §7（ETL 流程：Extract → 原始数据存储）、§7.2（仅处理新增或变化的数据）、§10（ODS 层；JSONB 保存原始 JSON，大型 HTML 与截图放 S3 / MinIO）
- **输入与依赖**：前置 MVP-INFRA-01、MVP-INFRA-02。
- **交付物**：
  1. `pipelines/extract.py`：把采集结果写入 `raw_records`（JSONB），超过 256 KB 的正文存 MinIO 并在记录中保存对象键
  2. 内容哈希（对规范化后的 JSON 计算），与该岗位上一次的哈希比较，只有新增或变化的记录进入下游 ETL
  3. `workers/cli.py replay --crawl-run <id>`：用已存的原始记录重放 ETL
  4. `tests/pipelines/test_extract.py`
- **约束**：同全局约束
- **验收标准**：
  1. 同一批原始数据连续采集两次，第二次进入下游 ETL 的记录数为 0
  2. 只改动一个岗位的标题后重新采集，只有这一条进入下游 ETL
  3. 超过 256 KB 的正文存入 MinIO，`raw_records` 中能通过对象键取回原文，内容一致
  4. 每条 `raw_records` 都能关联到 `crawl_runs` 和 `job_sources`
  5. `replay` 对同一次运行重放两次，`jobs` 表结果一致（幂等）
- **验证方式**：
  ```bash
  uv run pytest tests/pipelines/test_extract.py -v
  ```
- **完成证据**：-

#### MVP-ETL-02 公司名与地点标准化

```task
id: MVP-ETL-02
priority: P0
milestone: G2
deps: [MVP-ETL-01]
status: todo
owner: -
lease_until: -
attempts: 0
max_attempts: 3
timebox: 9h
commit: -
verified_by: -
```

- **目标**：同一家公司的不同写法归到同一个 `company_id`；岗位地点拆成国家、城市、办公方式和远程范围，支持按地点和远程筛选。
- **来源**：技术方案 §7（公司 / 地点标准化）、§7.1（`work_mode`、`remote_scope`、`eligible_countries`、`country / city`）、§7.2（公司归一化用字典和实体匹配；地点用地理数据库）
- **输入与依赖**：前置 MVP-ETL-01。规则无法判定的远程范围留给 MVP-ETL-05（LLM 兜底），本任务输出 `unknown`。
- **交付物**：
  1. `pipelines/normalize/company.py`：基于 `company_aliases` 的字典匹配和规范化名称（去掉 Inc.、Ltd.、Labs 等后缀）匹配
  2. `pipelines/normalize/location.py`：基于地理数据库（如 GeoNames 城市表，随仓库提供裁剪后的数据文件）解析国家（ISO 3166-1 alpha-2）、城市；识别 `remote`、`hybrid`、`onsite`；识别「Remote - US」「Remote (EMEA)」这类远程范围写法
  3. `tests/fixtures/locations.csv`：≥ 150 条来自真实数据的地点样本及期望结果
  4. `tests/pipelines/test_normalize_company.py`、`test_normalize_location.py`
- **约束**：同全局约束；无法识别的值存 `null` / `unknown`，不猜测。
- **验收标准**：
  1. 地点样本集上，国家识别准确率 ≥ 95%，办公方式识别准确率 ≥ 95%
  2. 「Remote - US」解析为 `work_mode=remote`、`remote_scope=country_restricted`、`eligible_countries=[US]`；「Remote」「Anywhere」解析为 `remote_scope=worldwide`
  3. 「OpenAI」「OpenAI, Inc.」「openai」归到同一 `company_id`；两个名称相近但不同的公司不会被误合并（样本中至少包含 3 组这样的反例）
  4. 无法识别的地点存 `null`，不报错
- **验证方式**：
  ```bash
  uv run pytest tests/pipelines/test_normalize_company.py tests/pipelines/test_normalize_location.py -v
  ```
- **完成证据**：-

#### MVP-ETL-03 薪资与雇佣类型解析

```task
id: MVP-ETL-03
priority: P1
milestone: G2
deps: [MVP-ETL-01]
status: todo
owner: -
lease_until: -
attempts: 0
max_attempts: 3
timebox: 6h
commit: -
verified_by: -
```

- **目标**：从结构化字段和 JD 文本中提取薪资范围、币种、周期和雇佣类型，支持按薪资筛选。
- **来源**：技术方案 §7.1（`salary_min / salary_max`、`currency / salary_period`、`employment_type`）、§7.2（薪资用正则）
- **输入与依赖**：前置 MVP-ETL-01。
- **交付物**：
  1. `pipelines/normalize/salary.py`：优先使用 ATS 结构化薪资；没有时用正则从 JD 中提取（支持 `$120k–$160k`、`USD 120,000 - 160,000`、`€80.000`、`$60/hr` 等写法）
  2. `pipelines/normalize/employment.py`：标准化为 `Full-time`、`Part-time`、`Contract`、`Internship`、`Unknown`
  3. `tests/fixtures/salaries.csv`：≥ 100 条真实样本及期望结果；测试文件
- **约束**：同全局约束；只提取明确写出的数字，不做估算；股权、Token 激励不计入薪资字段。
- **验收标准**：
  1. 薪资样本集上，提取结果（上下限、币种、周期）完全正确的比例 ≥ 95%
  2. 「$150k」这类单值写法 `salary_min = salary_max = 150000`
  3. 不含薪资的 JD，四个薪资字段全部为 `null`；JD 中的融资额、营收等非薪资数字不被误识别（样本中至少 10 条这样的反例）
  4. 结构化薪资与 JD 文本薪资冲突时，以结构化薪资为准
- **验证方式**：
  ```bash
  uv run pytest tests/pipelines/test_normalize_salary.py tests/pipelines/test_normalize_employment.py -v
  ```
- **完成证据**：-

#### MVP-ETL-04 基于分类体系的规则分类

```task
id: MVP-ETL-04
priority: P0
milestone: G2
deps: [MVP-ETL-02]
status: todo
owner: -
lease_until: -
attempts: 0
max_attempts: 3
timebox: 9h
commit: -
verified_by: -
```

- **目标**：用确定性规则给岗位打上细分赛道、职能、职级、技能和标准标题，规则覆盖不到的交给 LLM 兜底。
- **来源**：技术方案 §7.1（`normalized_title`、`industry / sub_industry`、`job_category`、`seniority`、`skills`）、§7.2（岗位分类、职级、技能采用规则优先、LLM 兜底）、§12（`configs/taxonomy.yaml`）
- **输入与依赖**：前置 MVP-ETL-02；**需要 D-03（分类体系）有结论**。D-03 未决时按降级方案先用草案开发，结论确定后只改 `configs/taxonomy.yaml`。
- **交付物**：
  1. `configs/taxonomy.yaml`：细分赛道、职能、职级、技能词表及每个类别的匹配规则（关键词、正则、排除词）
  2. `pipelines/classify/rules.py`：输出分类结果和置信度，无法判定的标记为待 LLM 处理
  3. `tests/fixtures/classification_dev.csv`：≥ 200 条开发样本；测试文件
- **约束**：同全局约束；行业（AI / Web3）以企业名录为准，岗位级不覆盖。
- **验收标准**：
  1. 开发样本上，规则给出结果的岗位中，职能和职级的准确率 ≥ 95%
  2. 规则覆盖率（给出结果的比例）已记录在完成证据中
  3. 「Senior AI Engineer」得到 `normalized_title=AI Engineer`、`seniority=Senior`
  4. 修改 `taxonomy.yaml` 中的规则后无需改代码即生效
  5. 标题为空或只有符号的岗位标记为待复核，不报错
- **验证方式**：
  ```bash
  uv run pytest tests/pipelines/test_classify_rules.py -v
  uv run python -m pipelines.classify.evaluate --dataset tests/fixtures/classification_dev.csv
  ```
- **完成证据**：-

#### MVP-ETL-05 用 LLM 兜底提取远程范围、签证和规则未覆盖的分类

```task
id: MVP-ETL-05
priority: P1
milestone: G2
deps: [MVP-ETL-04]
status: todo
owner: -
lease_until: -
attempts: 0
max_attempts: 4
timebox: 9h
commit: -
verified_by: -
```

- **目标**：规则处理不了的字段由 LLM 以结构化输出补全，并且成本可控、结果可审计。
- **来源**：技术方案 §7.2（规则优先、LLM 兜底；结构化 JSON 示例；仅处理新增或变化的数据）、§11（LiteLLM、Structured Output）、§14（LLM 月成本 20–200 元）
- **输入与依赖**：前置 MVP-ETL-04；**需要 D-02（LLM 供应商、模型与预算）有结论**，密钥由人工配置。D-02 未决时按降级方案用 mock 提供方开发和测试。
- **交付物**：
  1. `pipelines/enrich/llm.py`：经 LiteLLM 调用，Pydantic 定义输出结构（`work_mode`、`remote_scope`、`eligible_countries`、`visa_sponsorship`、`job_category`、`seniority`、`skills`），校验失败重试 1 次后标记待复核
  2. 只处理 MVP-ETL-01 判定为新增或变化、且规则未给出结果的岗位
  3. 每次调用记录模型、输入输出 Token、费用估算、耗时到 `llm_calls` 表（新增迁移）
  4. 月度预算上限配置：达到上限时停止调用并告警，岗位保留 `unknown`
  5. `tests/pipelines/test_llm_enrich.py`（使用 mock 提供方）
- **约束**：同全局约束；只把 JD 文本和标题发给 LLM，不发送内部 ID 以外的系统信息；JD 中没有依据时输出 `unknown`，不推测。
- **验收标准**：
  1. 技术方案 §7.2 的示例（JD 写明「Candidates must be based in the United States」）输出与方案中的 JSON 一致
  2. JD 未提及签证时 `visa_sponsorship=unknown`
  3. LLM 返回不合法的 JSON 时重试 1 次，仍失败则标记待复核，流水线不中断
  4. 同一岗位内容未变化时重复运行 ETL，不产生新的 LLM 调用
  5. 达到预算上限后不再调用，`llm_calls` 中有对应的告警记录
  6. 在真实提供方上处理 200 条岗位，记录总 Token 和费用，并按当前规模外推月度成本，写入完成证据
- **验证方式**：
  ```bash
  uv run pytest tests/pipelines/test_llm_enrich.py -v
  uv run python -m pipelines.enrich.llm --sample 200 --report /tmp/llm-cost.md
  ```
- **完成证据**：-

#### MVP-ETL-06 实现 L1–L3 去重与多来源关联

```task
id: MVP-ETL-06
priority: P0
milestone: G2
deps: [MVP-ETL-02]
status: todo
owner: -
lease_until: -
attempts: 0
max_attempts: 3
timebox: 9h
commit: -
verified_by: -
```

- **目标**：同一个岗位无论从几个来源采到，在库里都只有一条，并保留所有来源。
- **来源**：技术方案 §8（L1 `source_id + external_job_id`；L2 标准化官方申请 URL；L3 公司 + 岗位 + 地点 + 招聘编号；去重不删除来源；可信度优先级；低优先级来源独有薪资保留并标注来源）
- **输入与依赖**：前置 MVP-ETL-02（依赖公司和地点标准化结果）。
- **交付物**：
  1. `pipelines/deduplicate/rules.py`：依次执行 L1、L2（URL 规范化：去掉跟踪参数、统一协议和末尾斜杠）、L3
  2. 合并逻辑：主字段按来源可信度取值；低优先级来源独有的字段保留并在 `job_sources` 中记录来源
  3. `tests/fixtures/duplicates.csv`：≥ 100 对标注好的「重复 / 不重复」样本；测试文件
- **约束**：同全局约束；合并操作可追溯，`job_versions` 中记录合并事件。
- **验收标准**：
  1. 样本集上，判为重复的结果中误合并（实际不重复）为 0；漏合并率 ≤ 5%（余下由 L4 处理）
  2. URL 只差 `utm_*` 参数的两条记录被合并
  3. 同公司同标题、不同城市的两个岗位不被合并
  4. 合并后 `job_sources` 保留全部来源；官方 ATS 与其他来源冲突时主字段取官方 ATS 的值
  5. 其他来源独有的薪资被保留，并能查到出自哪个来源
- **验证方式**：
  ```bash
  uv run pytest tests/pipelines/test_deduplicate_rules.py -v
  ```
- **完成证据**：-

#### MVP-ETL-07 实现 Embedding 去重与人工复核队列

```task
id: MVP-ETL-07
priority: P1
milestone: G2
deps: [MVP-ETL-06]
status: todo
owner: -
lease_until: -
attempts: 0
max_attempts: 4
timebox: 9h
commit: -
verified_by: -
```

- **目标**：标题写法不同、跨语言的重复岗位也能被识别；拿不准的进人工复核，而不是自动合并。
- **来源**：技术方案 §7.2（跨语言去重使用 Embedding）、§8（L4 JD Embedding + 业务字段；L5 低置信度或冲突人工复核）、§11（pgvector）
- **输入与依赖**：前置 MVP-ETL-06；**需要 D-02 中的 Embedding 模型结论**。
- **交付物**：
  1. `pipelines/deduplicate/embedding.py`：对标题 + JD 摘要生成向量存入 pgvector；只在同一公司内检索候选；结合业务字段（地点、职能）给出相似度
  2. 双阈值：高于高阈值自动合并；介于两个阈值之间写入 `review_queue`；阈值放在配置中
  3. 只对新增或变化的岗位生成向量
  4. `tests/pipelines/test_deduplicate_embedding.py`；阈值调参记录 `docs/reports/dedup-threshold.md`
- **约束**：同全局约束
- **验收标准**：
  1. 在 MVP-ETL-06 的样本集上叠加 L4 后，误合并仍为 0，漏合并率 ≤ 2%
  2. 中英文标题表示同一岗位的样本对（至少 10 对）被识别为重复或进入复核队列
  3. 不同公司的岗位不会进入同一候选集
  4. 内容未变的岗位重复运行时不重新生成向量
  5. 阈值调参报告给出每个阈值下的精确率和召回率
- **验证方式**：
  ```bash
  uv run pytest tests/pipelines/test_deduplicate_embedding.py -v
  uv run python -m pipelines.deduplicate.evaluate --dataset tests/fixtures/duplicates.csv
  ```
- **完成证据**：-

#### MVP-ETL-08 实现岗位生命周期状态机与历史版本

```task
id: MVP-ETL-08
priority: P0
milestone: G2
deps: [MVP-ETL-01]
status: todo
owner: -
lease_until: -
attempts: 0
max_attempts: 3
timebox: 9h
commit: -
verified_by: -
```

- **目标**：岗位状态严格按技术方案 §9 的状态机流转，每次变化都有历史版本可查。
- **来源**：技术方案 §9（状态机与场景规则表；「采集失败不等于岗位关闭」「增量 Feed 移除不等于关闭，必须确认完整同步」）、§10（`job_versions`）、§6（有效性检查每 24 小时）
- **输入与依赖**：前置 MVP-ETL-01。技术方案 §9 中「进一步验证」「结合证据确认关闭」的具体做法未定义，按 D-08 的降级方案实现。
- **交付物**：
  1. `services/job_verification/`：状态机实现，状态为 `Unverified`、`Open`、`Closed`，`verification_status` 为 `Official` / `Unverified`
  2. 每 24 小时的有效性检查任务：对「完整同步连续两次缺失」的岗位请求 `apply_url`，按 D-08 规则判定
  3. 截止日期已过的岗位进入复核或关闭；社区和第三方来源长期未更新的岗位转为待复核
  4. `job_versions`：标题、薪资、地点、状态等关键字段变化时写入一条版本记录（变化前后值、时间、触发的运行）
  5. `last_verified_at` 在每次官方来源确认时更新
  6. `tests/services/test_job_lifecycle.py`：覆盖技术方案 §9 场景表的全部 9 种场景
- **约束**：同全局约束
- **验收标准**：
  1. 技术方案 §9 场景表的 9 种场景各有一条测试且全部通过
  2. 采集失败或来源熔断期间，岗位状态不变
  3. 增量（非完整）同步中缺失的岗位，状态不变
  4. 状态的每一次变化都在 `job_versions` 中有记录，且能追溯到触发它的 `crawl_run`
  5. 不允许的流转（例如 `Closed` 直接变为 `Unverified`）被拒绝并记录错误
- **验证方式**：
  ```bash
  uv run pytest tests/services/test_job_lifecycle.py -v
  ```
- **完成证据**：-

#### MVP-ETL-09 实现入库前的数据质量校验与每日质量报告

```task
id: MVP-ETL-09
priority: P1
milestone: G2
deps: [MVP-ETL-02, MVP-ETL-03]
status: todo
owner: -
lease_until: -
attempts: 0
max_attempts: 3
timebox: 6h
commit: -
verified_by: -
```

- **目标**：字段异常的岗位在入库前被拦下或标记，数据质量每天有一份可看的报告。
- **来源**：技术方案 §5（字段变动 → Schema 校验）、§6（数据质量每天）、§7（质量校验）
- **输入与依赖**：前置 MVP-ETL-02、MVP-ETL-03。
- **交付物**：
  1. `pipelines/validate.py`：Pydantic 模型校验必填字段、枚举值、薪资上下限关系、URL 格式、日期合理性（不晚于当前时间）
  2. 校验失败的岗位写入 `review_queue`，不进入对外数据；某来源单次运行的失败比例超过 20% 时视为来源字段结构变化，触发告警
  3. 每日质量任务输出 `data_quality_reports` 表（新增迁移）：各字段缺失率、异常数、按来源统计
  4. `tests/pipelines/test_validate.py`
- **约束**：同全局约束
- **验收标准**：
  1. `salary_min > salary_max`、`apply_url` 不是合法 URL、`published_at` 晚于当前时间的记录都被拦下并进入复核队列
  2. 模拟某来源返回的字段名整体变化（如 `title` 改名），该次运行触发「字段结构变化」告警，且不会把岗位全部置为异常状态
  3. 每日质量报告包含各字段缺失率，数值与直接用 SQL 统计的结果一致
- **验证方式**：
  ```bash
  uv run pytest tests/pipelines/test_validate.py -v
  uv run python -m workers.cli run-quality-report
  ```
- **完成证据**：-

### 5.4 求职前台

#### MVP-API-01 实现岗位与企业检索接口

```task
id: MVP-API-01
priority: P0
milestone: G3
deps: [MVP-INFRA-01]
status: todo
owner: -
lease_until: -
attempts: 0
max_attempts: 3
timebox: 9h
commit: -
verified_by: -
```

- **目标**：前台和后台都通过 FastAPI 读取数据，支持技术方案 §1「多维检索」。
- **来源**：技术方案 §3（FastAPI）、§11（PostgreSQL FTS、pg_trgm）、§15 第 3 周（检索筛选）
- **输入与依赖**：前置 MVP-INFRA-01。接口契约（OpenAPI）先提交，前端可据此 mock 开发。
- **交付物**：
  1. `apps/api/`：FastAPI 应用，使用只读数据库账号
  2. `GET /api/v1/jobs`：关键词（FTS + pg_trgm 模糊匹配标题和企业名）、`industry`、`sub_industry`、`job_category`、`seniority`、`work_mode`、`remote_scope`、`country`、`salary_min`、`visa_sponsorship`、`employment_type` 筛选；游标或页码分页；只返回 `Open` 状态，可选包含 `Unverified`
  3. `GET /api/v1/jobs/{job_id}`：含全部来源列表和验证状态
  4. `GET /api/v1/companies/{company_id}`：企业信息及其开放岗位
  5. `GET /api/v1/facets`：各筛选项的可选值和计数
  6. `apps/api/openapi.json` 与 `tests/api/`
- **约束**：同全局约束；所有查询参数化；单页最多 50 条。
- **验收标准**：
  1. 每个筛选参数各有一条测试，返回结果都满足该条件
  2. 关键词拼写有一处错误（如 `enginer`）仍能匹配到 `engineer`
  3. `Closed` 岗位默认不返回；不存在的 `job_id` 返回 404；非法参数（如 `seniority=xyz`、`page=-1`）返回 422
  4. 请求 `page_size=1000` 时按上限 50 返回
  5. `openapi.json` 与实际接口一致（由测试生成后比对）
- **验证方式**：
  ```bash
  uv run pytest tests/api -v
  curl -s "$API_URL/api/v1/jobs?q=enginer&industry=Web3&work_mode=remote" | jq '.items | length'
  curl -s -o /dev/null -w '%{http_code}\n' "$API_URL/api/v1/jobs/00000000-0000-0000-0000-000000000000"   # 应为 404
  ```
- **完成证据**：-

#### MVP-WEB-01 前台列表与多维筛选改为调用接口

```task
id: MVP-WEB-01
priority: P0
milestone: G3
deps: [MVP-API-01]
start_with_mock: true # 可按 openapi.json 先 mock 开发；标 done 仍需接口完成
status: todo
owner: -
lease_until: -
attempts: 0
max_attempts: 3
timebox: 9h
commit: -
verified_by: -
```

- **目标**：M0 的首页从直连数据库改为调用 API，并支持 MVP 新增的全部筛选维度。
- **来源**：技术方案 §11（Next.js、TypeScript、Tailwind CSS、shadcn/ui）、§15 第 3 周（列表、检索筛选）
- **输入与依赖**：前置 MVP-API-01（可先按 `openapi.json` mock 开发）。
- **交付物**：
  1. `apps/web/`：首页改为调用 `GET /api/v1/jobs` 与 `/api/v1/facets`；移除前端对数据库的直连和 `DATABASE_URL_READONLY` 配置
  2. 筛选面板：行业、细分赛道、职能、职级、办公方式、远程范围、国家、最低薪资、签证支持、雇佣类型；条件同步到 URL
  3. 列表项显示验证状态标识（官方 / 未验证）
  4. `apps/web/e2e/search.spec.ts` 更新
- **约束**：同全局约束
- **验收标准**：
  1. 每个筛选项选中后，结果与直接调用接口的结果一致
  2. M0 时期分享出去的旧链接（只含 `q`、`industry`、`remote` 参数）打开后仍能正常显示结果
  3. 接口不可用时页面显示错误提示，不出现空白页
  4. 390×844 与 1440×900 两个视口下无页面级横向滚动，筛选面板在手机上可折叠
  5. 在真实浏览器中连真实 API 走通：搜索 → 多个筛选 → 翻页 → 进入详情
- **验证方式**：
  ```bash
  pnpm --dir apps/web build
  ! grep -rq "DATABASE_URL" apps/web --include='*.ts' --include='*.tsx' --exclude-dir=node_modules --exclude-dir=.next
  WEB_URL=http://localhost:3000 pnpm --dir apps/web exec playwright test e2e/search.spec.ts
  ```
- **完成证据**：-

#### MVP-WEB-02 实现岗位详情页与申请跳转

```task
id: MVP-WEB-02
priority: P0
milestone: G3
deps: [MVP-API-01]
start_with_mock: true # 可按 openapi.json 先 mock 开发；标 done 仍需接口完成
status: todo
owner: -
lease_until: -
attempts: 0
max_attempts: 3
timebox: 6h
commit: -
verified_by: -
```

- **目标**：求职者在详情页看到岗位的关键信息、来源和验证状态，再一键跳到官方申请页。
- **来源**：技术方案 §15 第 3 周（详情、申请跳转）、§2.3（社区岗位须标记第三方未验证）、§8（多来源）
- **输入与依赖**：前置 MVP-API-01。JD 正文的展示范围取决于 D-04，未决时按降级方案。
- **交付物**：
  1. `apps/web` 页面 `/jobs/[id]`：标题、企业（链接到企业页）、地点、远程范围、可申请国家、薪资及来源、职能、职级、技能、签证支持、发布时间、最近确认时间、来源列表、验证状态
  2. JD 区域按 D-04 结论展示
  3. 「去申请」按钮跳转到可信度最高来源的 `apply_url`
  4. 页面 `<title>` 和 description 元信息
  5. Playwright 测试
- **约束**：同全局约束
- **验收标准**：
  1. 有多个来源的岗位，来源列表全部显示，「去申请」跳转到官方 ATS 的链接
  2. `Unverified` 岗位显示明显的「未验证」标识
  3. `Closed` 岗位的详情页仍可访问，但显示「已关闭」，申请按钮不可用
  4. 不存在的岗位 ID 返回 404 页面
  5. `published_at` 为空时显示「—」，不显示首次发现时间来代替
- **验证方式**：
  ```bash
  WEB_URL=http://localhost:3000 pnpm --dir apps/web exec playwright test e2e/job-detail.spec.ts
  ```
- **完成证据**：-

#### MVP-WEB-03 实现企业页

```task
id: MVP-WEB-03
priority: P1
milestone: G3
deps: [MVP-API-01]
start_with_mock: true # 可按 openapi.json 先 mock 开发；标 done 仍需接口完成
status: todo
owner: -
lease_until: -
attempts: 0
max_attempts: 3
timebox: 4.5h
commit: -
verified_by: -
```

- **目标**：求职者可以按企业浏览所有开放岗位。
- **来源**：技术方案 §15 第 3 周（企业页）
- **输入与依赖**：前置 MVP-API-01。
- **交付物**：
  1. `apps/web` 页面 `/companies/[id]`：企业名、行业、细分赛道、官网链接、开放岗位数、岗位列表（复用列表组件）
  2. Playwright 测试
- **约束**：同全局约束
- **验收标准**：
  1. 页面显示的开放岗位数与 `GET /api/v1/companies/{id}` 返回的一致
  2. 没有开放岗位的企业显示空状态提示
  3. 不存在的企业 ID 返回 404 页面
  4. 从岗位详情页点击企业名能进入对应企业页
- **验证方式**：
  ```bash
  WEB_URL=http://localhost:3000 pnpm --dir apps/web exec playwright test e2e/company.spec.ts
  ```
- **完成证据**：-

### 5.5 管理后台

#### MVP-ADM-01 实现管理后台鉴权、数据源与企业管理

```task
id: MVP-ADM-01
priority: P1
milestone: G4
deps: [MVP-API-01]
status: todo
owner: -
lease_until: -
attempts: 0
max_attempts: 3
timebox: 9h
commit: -
verified_by: -
```

- **目标**：运营人员在后台就能增删、启停数据源和企业，不用改配置文件再部署。
- **来源**：技术方案 §13（数据源管理：增删、启停、策略；企业管理：行业、网址、ATS）
- **输入与依赖**：前置 MVP-API-01；鉴权方式按 D-05，未决时按降级方案。
- **交付物**：
  1. `apps/admin/`：独立的 Next.js 应用（与前台共享组件库）
  2. 管理接口 `apps/api` 下的 `/api/v1/admin/*`：数据源和企业的增删改查、启停；所有管理接口都要求鉴权
  3. 数据库成为企业与数据源的事实来源；`configs/companies.yaml`、`configs/sources.yaml` 改为初始化导入用，提供导入和导出命令
  4. 管理操作审计日志表 `admin_audit_logs`（新增迁移）
  5. 测试
- **约束**：同全局约束；管理接口使用读写账号，与对外只读接口分开配置。
- **验收标准**：
  1. 未登录访问任一 `/api/v1/admin/*` 返回 401，访问后台页面跳转到登录
  2. 在后台停用某企业后，下一轮调度不再采集它，但它已有的岗位状态不变
  3. 新增一家企业（填写 ATS 和标识）后，可以在后台立即触发一次同步并看到岗位入库
  4. 每次增删改都在审计日志中有记录（操作人、时间、前后值）
  5. 导出的 YAML 再导入到空库，企业和数据源数据一致
- **验证方式**：
  ```bash
  uv run pytest tests/api/admin -v
  curl -s -o /dev/null -w '%{http_code}\n' "$API_URL/api/v1/admin/companies"   # 应为 401
  ADMIN_URL=http://localhost:3001 pnpm --dir apps/admin exec playwright test
  ```
- **完成证据**：-

#### MVP-ADM-02 实现任务管理与采集监控看板

```task
id: MVP-ADM-02
priority: P1
milestone: G4
deps: [MVP-ADM-01, MVP-INFRA-02]
status: todo
owner: -
lease_until: -
attempts: 0
max_attempts: 3
timebox: 9h
commit: -
verified_by: -
```

- **目标**：运营人员能看到采集是否健康，并对失败的任务手动重试。
- **来源**：技术方案 §13（任务管理：手动执行、重试、日志；示意仪表盘：累计岗位、今日新增、成功率、异常来源、近七日新增、来源运行状态）
- **输入与依赖**：前置 MVP-ADM-01、MVP-INFRA-02。
- **交付物**：
  1. 后台首页看板：累计岗位、今日新增、近 24 小时采集成功率、异常来源数、近七日新增趋势、各来源运行状态（岗位数、最近运行结果、是否熔断）
  2. 任务列表页：按来源、企业、状态筛选 `crawl_runs`，查看错误信息
  3. 手动执行与重试：对单个企业、单个来源触发同步
  4. 测试
- **约束**：同全局约束
- **验收标准**：
  1. 看板上的每个数字都与对应的 SQL 统计结果一致（测试中逐项比对）
  2. 对一条失败的运行点击重试，产生新的 `crawl_runs` 记录，页面刷新后可见
  3. 熔断中的来源在看板上显示为异常，并显示冷却结束时间
  4. 手动触发与定时调度同时发生时，同一企业不会并发执行两次
- **验证方式**：
  ```bash
  uv run pytest tests/api/admin/test_dashboard.py -v
  ADMIN_URL=http://localhost:3001 pnpm --dir apps/admin exec playwright test e2e/dashboard.spec.ts
  ```
- **完成证据**：-

#### MVP-ADM-03 实现数据治理复核页面

```task
id: MVP-ADM-03
priority: P2
deps: [MVP-ADM-01, MVP-ETL-07]
status: todo
owner: -
lease_until: -
attempts: 0
max_attempts: 3
timebox: 6h
commit: -
verified_by: -
```

- **目标**：复核队列中的疑似重复、缺失、异常岗位可以在后台逐条处理。
- **来源**：技术方案 §8（L5 人工复核）、§13（数据治理：重复、缺失、异常、复核）
- **输入与依赖**：前置 MVP-ADM-01、MVP-ETL-07。
- **交付物**：
  1. 复核列表页：按类型（疑似重复、校验失败、生命周期待复核）筛选
  2. 疑似重复项并排展示两个岗位，支持「合并」「不是重复」；校验失败项支持「修正后放行」「丢弃」
  3. 复核结果写回，并记入审计日志
- **约束**：同全局约束
- **验收标准**：
  1. 对疑似重复项选择「合并」后，两个岗位合并为一个，`job_sources` 保留双方来源
  2. 选择「不是重复」后，这一对不会再次进入复核队列
  3. 每次复核操作都有审计日志
- **验证方式**：
  ```bash
  uv run pytest tests/api/admin/test_review.py -v
  ```
- **完成证据**：-

### 5.6 验收与上线

#### MVP-QA-01 构建人工标注测试集

```task
id: MVP-QA-01
priority: P1
milestone: G5
deps: [MVP-ETL-01]
status: todo
owner: -
lease_until: -
attempts: 0
max_attempts: 3
timebox: 9h
commit: -
verified_by: -
```

- **目标**：得到一份独立于开发样本的人工标注测试集，用来客观评测分类、去重和状态准确率。
- **来源**：技术方案 §15（准确率及重复率需人工标注测试集验证）
- **输入与依赖**：前置 MVP-ETL-01；**需要 D-06（标注人力）有结论**。分类标签取值来自 D-03 的分类体系。
- **交付物**：
  1. `tests/eval/sample.py`：按来源、行业、ATS 分层随机抽样，固定随机种子
  2. `tests/eval/labeled_jobs.csv`：≥ 300 条岗位，标注 `job_category`、`seniority`、`work_mode`、`remote_scope`、`status`（人工打开申请页确认）
  3. `tests/eval/labeled_duplicates.csv`：≥ 150 对岗位，标注是否重复（含 ≥ 50 对重复）
  4. `docs/reports/labeling-guide.md`：标注规范；每条标注记录标注人
- **约束**：测试集中的岗位不得出现在任何开发样本（`tests/fixtures/`）中；Agent 可以预标注，但每一条都必须由人工复核确认。
- **验收标准**：
  1. 标注数量达到交付物要求，且与开发样本无重叠（脚本校验）
  2. 每条标注都有人工复核记录
  3. 随机抽取 30 条由第二人复核，一致率 ≥ 90%（不一致的条目按标注规范修订）
- **验证方式**：
  ```bash
  uv run python tests/eval/check_dataset.py   # 校验数量、重叠和复核字段
  ```
- **完成证据**：-

#### MVP-QA-02 运行验收指标评测并出具报告

```task
id: MVP-QA-02
priority: P0
milestone: G5
deps: [MVP-QA-01, MVP-ETL-05, MVP-ETL-07, MVP-ETL-08, MVP-COL-06]
status: todo
owner: -
lease_until: -
attempts: 0
max_attempts: 3
timebox: 6h
commit: -
verified_by: -
```

- **目标**：用测试集和线上数据证明技术方案 §15 的验收指标全部达标；不达标的项给出原因和改进任务。
- **来源**：技术方案 §15 验收指标表
- **输入与依赖**：前置 MVP-QA-01、MVP-ETL-05、MVP-ETL-07、MVP-ETL-08、MVP-COL-06。搜索 P95 由 MVP-QA-03 测量，本报告引用其结果。
- **交付物**：
  1. `tests/eval/run_metrics.py`：一条命令输出全部指标；任一硬性指标（下面第 2～6 条）未达标时退出码为 1
  2. `docs/reports/mvp-acceptance.md`：每项指标的口径、实测值、是否达标；不达标项附原因分析，并在本文档追加改进任务
- **约束**：评测只用 MVP-QA-01 的测试集，不用开发样本。
- **验收标准**：
  1. 报告覆盖技术方案 §15 的全部 10 项指标，每项都写明口径和实测值，数值与脚本最新一次输出一致
  2. 分类准确率（职能、职级分别统计）≥ 95%
  3. 重复率 ≤ 1%（口径：测试集中实际重复但未合并的对数 ÷ 开放岗位样本数）
  4. 状态准确率 ≥ 95%（与人工确认的状态比对）
  5. 采集成功率 ≥ 98%（近 7 天 `crawl_runs`）；更新延迟 ≤ 12 小时（开放岗位 `now() - last_seen_at` 的 P95）；来源可追溯 100%（每个开放岗位都有 `job_sources`）
  6. 企业覆盖 ≥ 500 家；ATS 适配器 ≥ 4 个
- **验证方式**：
  ```bash
  uv run python tests/eval/run_metrics.py --report /tmp/metrics.md; echo "exit=$?"   # 应为 exit=0
  cat /tmp/metrics.md   # 与 docs/reports/mvp-acceptance.md 中的数值逐项比对
  ```
- **完成证据**：-

#### MVP-QA-03 搜索性能测试

```task
id: MVP-QA-03
priority: P1
milestone: G5
deps: [MVP-API-01, MVP-COL-06]
status: todo
owner: -
lease_until: -
attempts: 0
max_attempts: 3
timebox: 6h
commit: -
verified_by: -
```

- **目标**：证明在 MVP 规模下搜索 P95 ≤ 500ms，并找出最慢的查询。
- **来源**：技术方案 §15（搜索 P95 ≤ 500ms）、§11（PostgreSQL FTS、pg_trgm；Meilisearch 按需）
- **输入与依赖**：前置 MVP-API-01、MVP-COL-06（需要真实规模的数据）。测量口径按 D-09，未决时按降级方案。
- **交付物**：
  1. `tests/perf/queries.txt`：≥ 50 条有代表性的查询（含关键词、组合筛选、模糊匹配）
  2. `tests/perf/load_test.py`：按 D-09 口径压测 `GET /api/v1/jobs`
  3. `docs/reports/search-performance.md`：P50、P95、P99，最慢 5 条查询的 `EXPLAIN ANALYZE` 和优化措施
- **约束**：在与生产相同规格的环境上测量；数据量不足 10000 条开放岗位时，用真实数据复制扩充到 10000 条再测，并在报告中说明。
- **验收标准**：
  1. 按 D-09 口径，P95 ≤ 500ms
  2. 报告中的最慢查询都有 `EXPLAIN ANALYZE` 输出，不存在对 `jobs` 表的全表顺序扫描
  3. 压测期间接口错误率为 0
- **验证方式**：
  ```bash
  uv run python tests/perf/load_test.py --api "$API_URL" --queries tests/perf/queries.txt --concurrency 5 --requests 500
  ```
- **完成证据**：-

#### MVP-QA-04 异常场景测试

```task
id: MVP-QA-04
priority: P1
milestone: G5
deps: [MVP-COL-02, MVP-ETL-08]
status: todo
owner: -
lease_until: -
attempts: 0
max_attempts: 3
timebox: 6h
commit: -
verified_by: -
```

- **目标**：在模拟的故障下，系统按技术方案 §5、§9 的规则表现：不崩溃、不误关岗位、能自动恢复。
- **来源**：技术方案 §5（问题与对策表）、§9（采集失败不等于关闭）、§15 第 4 周（异常测试）
- **输入与依赖**：前置 MVP-COL-02、MVP-ETL-08。
- **交付物**：
  1. `tests/chaos/`：用模拟服务器复现 429（带 `Retry-After`）、403、超时、5xx、返回字段结构变化、返回空列表、Redis 重启、数据库短暂不可用等场景
  2. `docs/reports/failure-tests.md`：每个场景的预期行为、实际行为、是否通过
- **约束**：只针对本地模拟服务器，不对真实来源制造异常流量。
- **验收标准**：
  1. 技术方案 §5 表中与 ATS 采集相关的每一行（429、403、Timeout / 5xx、字段变动）都有对应场景且通过
  2. 任一场景中都没有开放岗位被误关闭
  3. 某个来源返回空列表（疑似异常）时，岗位不会被批量关闭：单次完整同步中某企业缺失岗位比例超过 50% 时暂停关闭判定并告警
  4. Redis 重启后积压任务继续执行；数据库恢复后 Worker 自动重连
- **验证方式**：
  ```bash
  uv run pytest tests/chaos -v
  ```
- **完成证据**：-

#### MVP-OPS-01 部署到生产服务器

```task
id: MVP-OPS-01
priority: P0
milestone: G5
deps: [MVP-INFRA-02, MVP-API-01, MVP-WEB-01]
status: todo
owner: -
lease_until: -
attempts: 0
max_attempts: 3
timebox: 9h
commit: -
verified_by: -
```

- **目标**：整套服务用 Docker Compose 运行在生产服务器上，数据有备份，可以回滚。
- **来源**：技术方案 §11（Docker Compose、Caddy / Nginx）、§14（4 核 8G 服务器、自建 PostgreSQL / Redis、对象存储）
- **输入与依赖**：前置 MVP-INFRA-02、MVP-API-01、MVP-WEB-01；**需要 D-01（服务器）有结论**，服务器、域名解析和密钥由人工开通与配置。
- **交付物**：
  1. `deploy/docker-compose.prod.yml`、`deploy/Caddyfile`：HTTPS、反向代理到 web、api、admin
  2. PostgreSQL 每日备份到对象存储，保留 7 天；`deploy/restore.md` 恢复步骤
  3. 从 M0 托管数据库迁移数据到生产库的脚本与记录
  4. `docs/deploy-mvp.md`：部署、升级、回滚步骤，以及哪些步骤由人工操作
  5. 迁移完成并确认新调度运行正常后，停用 M0 的 GitHub Actions 定时任务
- **约束**：同全局约束；数据库、Redis 端口不对公网开放。
- **验收标准**：
  1. `curl -sI` 访问前台、API、后台三个地址均返回 200 或预期的 401，证书有效
  2. 从公网扫描服务器，只有 80、443（和人工指定的 SSH 端口）开放
  3. 迁移后生产库的开放岗位数与 M0 库一致（误差为迁移期间的正常增减，需在证据中说明）
  4. 手动执行一次备份并在临时库中恢复成功，岗位数一致
  5. 回滚到上一个镜像版本后服务正常，再升级回来
  6. M0 的 GitHub Actions 定时任务已停用，生产 Celery Beat 至少完成一轮全量同步
- **验证方式**：
  ```bash
  for u in "$WEB_URL" "$API_URL/api/v1/jobs" "$ADMIN_URL"; do curl -sI "$u" | head -1; done
  nmap -Pn --top-ports 1000 <服务器地址>
  ssh <服务器> 'cd /opt/career && ./deploy/backup.sh && ./deploy/restore-test.sh'
  ```
- **完成证据**：-

#### MVP-OPS-02 上线切换与发布检查

```task
id: MVP-OPS-02
priority: P0
milestone: G5
deps: [MVP-OPS-01, MVP-QA-02, MVP-QA-03, MVP-QA-04, MVP-WEB-02]
status: todo
owner: -
lease_until: -
attempts: 0
max_attempts: 2
timebox: 4.5h
commit: -
verified_by: -
```

- **目标**：确认所有验收项在生产环境成立，正式对外发布 MVP。
- **来源**：技术方案 §15 第 4 周（上线）、§17（一期目标：真实、有效、不重复的岗位库）
- **输入与依赖**：前置 MVP-OPS-01、MVP-QA-02、MVP-QA-03、MVP-QA-04、MVP-WEB-02。
- **交付物**：
  1. `docs/reports/mvp-launch-checklist.md`：逐项勾选的发布检查清单（功能、数据、性能、安全、监控、备份、回滚）
  2. 生产域名指向新服务（DNS 由人工切换）
  3. 发布后 24 小时观察记录：采集成功率、错误数、Sentry 事件
- **约束**：同全局约束
- **验收标准**：
  1. 发布检查清单全部勾选，每项附证据（命令输出、截图位置或报告链接）
  2. 在生产环境的真实浏览器中走通：首页搜索 → 筛选 → 详情 → 企业页 → 跳转申请；后台登录 → 看板 → 手动重试一个任务
  3. 发布后 24 小时内采集成功率 ≥ 98%，没有未处理的 Sentry 严重错误
- **验证方式**：
  ```bash
  WEB_URL="$WEB_URL" pnpm --dir apps/web exec playwright test
  ADMIN_URL="$ADMIN_URL" pnpm --dir apps/admin exec playwright test
  psql "$DATABASE_URL" -c "select status, count(*) from crawl_runs where started_at > now() - interval '24 hours' group by status;"
  ```
- **完成证据**：-

---

## 6. 待决策事项

到「最迟解决」日期仍无结论时，受影响任务转为 `blocked`。

| ID | 事项 | 来源 | 受影响任务 | 需谁决策 | 最迟解决 | 状态 | 结论 | 未决时的降级方案 |
|---|---|---|---|---|---|---|---|---|
| D-01 | 生产服务器：云厂商、地域、规格（方案建议 4 核 8G）、对象存储服务 | 技术方案 §11、§14 | MVP-OPS-01、MVP-QA-03 | 项目负责人（含开通与付费） | 2026-12-28 | 待决策 | | 全部开发在本地 Docker Compose 完成；M0 托管环境继续对外服务；QA-03 先在本地等规格容器上测量 |
| D-02 | LLM 与 Embedding：供应商、模型、月度预算上限（方案估算 20–200 元/月） | 技术方案 §7.2、§11、§14 | MVP-ETL-05、MVP-ETL-07 | 项目负责人 | 2026-12-18 | 待决策 | | 经 LiteLLM 抽象层开发，用 mock 提供方完成测试；预算上限默认 200 元/月；未决期间相关字段保持 `unknown`，靠规则覆盖 |
| D-03 | 分类体系：细分赛道、职能、职级、技能的取值清单与定义（方案只给了示例） | 技术方案 §2.4、§7.1、§12 | MVP-ETL-04、MVP-QA-01 | 项目负责人 | 2026-12-17 | 待决策 | 草案已落地：职能 12 类、职级 7 级、技能词表见 `pipelines/enrich.py`（规则版），待项目负责人确认 | Agent 基于技术方案 §2.4 的赛道和常见岗位职能起草 `configs/taxonomy.yaml`，标明「草案」；结论确定后只改这一个文件和受影响的样本标注 |
| D-04 | JD 正文能否在详情页全文展示（取决于再分发授权；M0 D-03 的延续） | 技术方案 §2.1 | MVP-WEB-02 | 项目负责人 | 2026-12-24 | 已决策（2026-12-09） | 展示 JD 全文（项目负责人原话：「库里没有的……要求你抓取这些数据，并且在库里加这些字段，然后也展示啊」） | 详情页只展示结构化字段和 JD 前 300 字摘要，附「查看完整职位描述」链接到官方页面 |
| D-05 | 管理后台鉴权方式（方案未定义） | 技术方案 §13 | MVP-ADM-01 | 项目负责人 | 2026-12-22 | 待决策 | | 单管理员账号：用户名和密码哈希放环境变量，登录后下发 HttpOnly 会话 Cookie；后台只能通过 HTTPS 访问 |
| D-06 | 人工标注由谁完成、能投入多少时间（≥ 300 条岗位 + 150 对去重样本，约 6–8 小时人工） | 技术方案 §15 | MVP-QA-01、MVP-QA-02 | 项目负责人 | 2026-12-24 | 待决策 | | Agent 完成全部预标注，项目负责人只做逐条复核确认；若复核时间不足，把测试集缩小到 200 条岗位 + 100 对，并在验收报告中注明置信区间变宽 |
| D-07 | 招聘平台授权：是否申请 Web3.career、CryptoJobsList 等平台的 API，能接受的费用 | 技术方案 §2.1、§15 第 4 周 | MVP-COL-04、MVP-COL-05 | 项目负责人（对外发送申请） | 2026-12-31 | 待决策 | | 不接入任何招聘平台，MVP-COL-05 转 `dropped`；平台岗位作为二期增量来源 |
| D-08 | 生命周期规则中的「进一步验证」「结合证据确认关闭」具体怎么做，`Unverified → Open` 需要什么条件 | 技术方案 §9 | MVP-ETL-08 | 项目负责人 | 2026-12-20 | 待决策 | | 完整同步连续两次缺失 → 请求 `apply_url`：连续两次 404 / 410 判 `Closed`；仍可访问判 `Unverified`；官方来源再次出现判 `Open` |
| D-09 | 搜索 P95 的测量口径：数据量、并发、查询集、测量位置（方案只给了目标值） | 技术方案 §15 | MVP-QA-03 | 项目负责人 | 2026-12-28 | 待决策 | | 10000 条开放岗位；50 条代表性查询；并发 5，共 500 次请求；在服务器本机测量 API 响应时间（不含公网网络延迟） |

---

## 7. 执行日志（只追加，不修改）

格式：`- 时间 · 执行者 · 任务ID · 状态变化 · 说明`。`claim` 和 `set` 会自动追加；手工记录的决策、范围变化也写在这里，并写明决策人。

- 2026-12-09 11:30 · claude · — · 创建本文档，31 个任务均为 todo；开工前提为 M0 harness 完成
<!-- harness:log:end -->

---

## 附：来源覆盖与自检

### 来源覆盖矩阵

| 来源条目（技术方案章节） | 承接任务 | 本阶段是否覆盖 |
|---|---|---|
| §2.1 招聘平台（授权核实） | MVP-COL-04、MVP-COL-05 | ✅（接入为 P2，取决于 D-07） |
| §2.2 ATS P0 四家 | M0 三家 + MVP-COL-01 | ✅ |
| §2.2 ATS P1、P2 | — | ❌ 列入「本阶段不做」 |
| §2.3 招聘社区 | — | ❌ 列入「本阶段不做」 |
| §2.4 企业名录与持续发现 | MVP-COL-03、MVP-COL-06 | ✅ |
| §3 整体架构（Source Registry / Scheduler / Queue / Worker） | MVP-INFRA-02、MVP-COL-02 | ✅（只启动 API Worker） |
| §4 采集策略优先级与授权检查 | MVP-COL-02、全局约束 | ✅（HTML / Browser Worker 不做） |
| §5 反爬对策表、限流熔断配置 | MVP-COL-02、MVP-QA-04 | ✅ |
| §5 Proxy Manager、IP 池 | — | ❌ 列入「本阶段不做」 |
| §6 任务调度频率 | MVP-INFRA-02、MVP-ETL-08、MVP-ETL-09 | ✅（社区消息、企业发现不做） |
| §7 ETL 流程 | MVP-ETL-01 ～ MVP-ETL-09 | ✅ |
| §7.1 统一岗位结构 | MVP-INFRA-01 | ✅ |
| §7.2 AI 数据增强 | MVP-ETL-04、MVP-ETL-05、MVP-ETL-07 | ✅（社区消息结构化不做） |
| §8 L1–L5 去重与多来源 | MVP-ETL-06、MVP-ETL-07、MVP-ADM-03 | ✅ |
| §9 生命周期 | MVP-ETL-08 | ✅ |
| §10 数据库设计与分层 | MVP-INFRA-01、MVP-ETL-01 | ✅（`job_subscriptions` 二期） |
| §11 技术栈 | MVP-INFRA-01、MVP-INFRA-02、MVP-INFRA-03、MVP-API-01 | ✅（Meilisearch 按需不做） |
| §12 工程目录 | 全部任务 | ✅ |
| §13 管理后台：数据源、企业、任务、数据治理 | MVP-ADM-01、MVP-ADM-02、MVP-ADM-03 | ✅ |
| §13 管理后台：成本统计 | — | ❌ 列入「本阶段不做」，只记录 Token 用量 |
| §14 成本预估 | MVP-ETL-05（LLM 成本实测）、MVP-OPS-01 | ✅ |
| §15 第 1 周 | M0 + MVP-INFRA-01、MVP-INFRA-02、MVP-ETL-01、MVP-COL-01 | ✅ |
| §15 第 2 周 | MVP-ETL-02 ～ MVP-ETL-09 | ✅ |
| §15 第 3 周 | MVP-API-01、MVP-WEB-01 ～ MVP-WEB-03、MVP-ADM-01、MVP-ADM-02 | ✅ |
| §15 第 4 周 | MVP-COL-04 ～ MVP-COL-06、MVP-QA-03、MVP-QA-04、MVP-OPS-01、MVP-OPS-02 | ✅ |
| §15 验收指标（10 项） | MVP-QA-01、MVP-QA-02、MVP-QA-03 | ✅ |
| §16 长期护城河 | — | ❌ 列入「本阶段不做」 |

### 编写自查

| 检查项 | 结果 |
|---|---|
| `harness.mjs check` 零错误 | 通过 |
| 每条来源验收条目都有承接任务，或已列入「本阶段不做」 | 通过 |
| 每张卡的交付物都至少被一条验收标准覆盖 | 通过 |
| 来源里的未定事项都已列入第 6 节，没有被默认解决 | 通过（D-01～D-09） |
| 初始状态全部为 todo，完成证据均为空 | 通过 |
