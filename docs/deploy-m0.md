# M0 部署手册（Vercel + Neon + GitHub Actions）

> 平台由项目负责人确认（harness D-01）：网站放 Vercel，数据库用 Neon 免费版 Postgres，定时同步用 GitHub Actions。jdy-server 上另有一个备用的自建数据库容器（`deploy/jdy-server/docker-compose.yml`），M0 不使用，留给 4 周 MVP 评估。

## 线上环境

| 组件 | 位置 | 说明 |
|---|---|---|
| 网站 | https://ai-web3-career-platform.vercel.app/ | Vercel 项目，Root Directory 为 `apps/web`，推送 `master` 自动部署 |
| 健康检查 | `/api/health` | 数据库不可用时返回 503；同时检查整轮同步结果和企业覆盖率，过期或低于阈值返回 503 |
| 数据库 | Neon 项目，区域 us-east-2 | 读写账号 `neondb_owner`；只读账号 `career_readonly`（仅 `SELECT`） |
| 定时同步 | GitHub Actions 工作流 `sync-jobs` | 每 2 小时一次（UTC 偶数小时的第 17 分钟），可手动触发；成功率低于 90% 时运行失败 |

## 密钥放在哪里

| 位置 | 名称 | 值 | 谁能看到 |
|---|---|---|---|
| 本机 `.env.prod`（权限 600，被 git 忽略） | `DATABASE_URL`、`CAREER_READONLY_PASSWORD`、`DATABASE_URL_READONLY` | 读写连接串、只读密码、只读连接串 | 仅本机 |
| GitHub → Settings → Secrets and variables → Actions | `DATABASE_URL` | **读写**连接串 | 仅工作流运行时 |
| Vercel → Project → Settings → Environment Variables | `DATABASE_URL_READONLY` | **只读**连接串 | 仅网站服务端 |

`.env.prod` 的值里含有 `&`，不能用 `source` 加载，要按行读取：

```bash
export DATABASE_URL="$(sed -n 's/^DATABASE_URL=//p' .env.prod)"
```

## 表结构变更上线（先迁移，再推代码）

网站代码依赖新字段时，必须先迁移生产库，再推送触发 Vercel 部署，否则新页面查询会报错。迁移只做加列、加表、放宽约束，可重复执行。

```bash
export DATABASE_URL="$(sed -n 's/^DATABASE_URL=//p' .env.prod)" CAREER_READONLY_PASSWORD="$(sed -n 's/^CAREER_READONLY_PASSWORD=//p' .env.prod)"
uv run python -m database.migrate        # 加列：职能、职级、签证、远程范围、技能、JD 纯文本、国家；新表 job_sources；放宽 ATS 取值
uv run python -m pipelines.enrich        # 回填存量职位（约 1～3 分钟，跨洋写入更久）
uv run python -m workers.community       # 首次抓取 Hacker News，之后由定时任务每 2 小时跑一次
```

## 识别规则变更上线

改了 `pipelines/enrich.py` 的分类、技能等规则后，定时同步只会处理新职位，存量职位要手动全量重跑一次：

```bash
export DATABASE_URL="$(sed -n 's/^DATABASE_URL=//p' .env.prod)"
uv run python -m pipelines.enrich --all  # 重算全部职位（约 1.7 万行，跨洋写入需数分钟）
```

## 已关闭岗位的清理

定时同步的最后一步会运行 `pipelines/retention.py`：关闭满 30 天的岗位清空 JD 和原始数据（保留标题、公司、职能、技能、薪资、日期），关闭满 1 年的删除。开放和未确认的岗位不受影响。手动查看会处理多少条：

```bash
export DATABASE_URL="$(sed -n 's/^DATABASE_URL=//p' .env.prod)"
uv run python -m pipelines.retention --dry-run
```

## 从零搭建（灾备或换账号时）

1. 在 https://console.neon.tech 新建项目，把读写连接串写入 `.env.prod`：`umask 077 && printf 'DATABASE_URL=%s\n' "$DATABASE_URL" > .env.prod`
2. 生成只读密码并建表：
   ```bash
   printf "CAREER_READONLY_PASSWORD=%s\n" "$(openssl rand -hex 24)" >> .env.prod
   export DATABASE_URL="$(sed -n 's/^DATABASE_URL=//p' .env.prod)" CAREER_READONLY_PASSWORD="$(sed -n 's/^CAREER_READONLY_PASSWORD=//p' .env.prod)"
   uv run python -m database.migrate                  # 远程库未设置只读密码时会拒绝执行
   make sql FILE=tests/sql/unique_and_readonly_check.sql
   ```
3. 只读连接串与读写连接串只差账号和密码：把 `neondb_owner:<密码>` 换成 `career_readonly:<只读密码>`，写入 `.env.prod` 的 `DATABASE_URL_READONLY`。
4. 首次全量同步：`uv run python -m workers.sync --all`（本机跨洋写入约 8～9 分钟；也可以直接手动触发 GitHub Actions，约 3 分钟）。
5. 设置 GitHub Secret：`gh secret set DATABASE_URL --body "$(sed -n 's/^DATABASE_URL=//p' .env.prod)"`
6. 在 Vercel 导入仓库，Root Directory 选 `apps/web`，环境变量只加 `DATABASE_URL_READONLY`（复制：`sed -n 's/^DATABASE_URL_READONLY=//p' .env.prod | tr -d '\n' | pbcopy`）。

## 验证

```bash
export WEB_URL=https://ai-web3-career-platform.vercel.app
curl -sI "$WEB_URL" | head -1                           # HTTP/2 200
curl -s "$WEB_URL/api/health"                           # ok=true，database_ok=true，sync.coverage ≥ 0.9，最近完整同步在 4 小时内
WEB_URL="$WEB_URL" make web-e2e
gh workflow run sync.yml && gh run watch "$(gh run list --workflow=sync.yml -L1 --json databaseId -q '.[0].databaseId')" --exit-status
uv run python collectors/tools/smoke_check.py --sample 50 --report /tmp/smoke.md --web-url "$WEB_URL" --known-issues docs/reports/m0-known-issues.md
```

## 定时同步失败排查

1. 打开失败的运行：`gh run list --workflow=sync.yml -L5`，再 `gh run view <id> --log | grep -E "FAIL|companies:"`，看是哪几家企业失败、失败原因是什么。
2. 按原因处理：

| 日志里的原因 | 含义 | 处理 |
|---|---|---|
| `HTTP 404` | 企业换了 ATS 或改了看板标识 | 在 `configs/companies.yaml` 中修正 `ats` 和 `ats_slug`（旧 ATS 下的岗位会在新 ATS 连续两次完整同步后自动关闭），或设为 `enabled: false` 并写明 `note` |
| `HTTP 403` | 来源限制访问 | 不要绕过；把该企业设为 `enabled: false`，记录原因，等 MVP 的授权评估 |
| `HTTP 429 ... gave up` | 被限流且重试后仍失败 | 偶发可忽略，下一轮会自动重试；连续出现时降低频率 |
| `Timeout` / `ConnectError` | 来源或网络暂时不可用 | 偶发可忽略；同一来源大面积超时时查看对方状态页 |
| `load failed` | 写库失败 | 查看 Neon 控制台是否超出免费额度或处于维护中 |

3. 成功率低于 90% 时整次运行会标红，但成功的企业已经正常入库，失败企业的岗位状态不会被改动，不需要回滚数据。
4. 处理完后手动触发一次：`gh workflow run sync.yml`，并确认 `/api/health` 的 `last_success_age_hours` 回到 6 以内。

## 回滚

| 场景 | 操作 | 操作者 |
|---|---|---|
| 新版本网站有问题 | Vercel → Deployments → 上一个正常版本 → ⋯ → **Instant Rollback**；修复后在新版本上 **Promote** | 项目负责人（控制台）或已连接 Vercel MCP 的 Agent |
| 同步任务写坏了数据 | GitHub → Actions → `sync-jobs` → **Disable workflow**，修复后再启用。同步失败不会改动岗位状态（采集失败 ≠ 岗位关闭） | 项目负责人或 Agent（`gh workflow disable sync.yml`） |
| 数据库需要恢复 | Neon 控制台 → Branches → 从历史时间点恢复（免费版保留时长以 Neon 官网为准） | 项目负责人 |

## 密码轮换

上线过程中 `neondb_owner` 的密码在终端里显示过一次，建议重置：Neon 控制台 → Roles → `neondb_owner` → Reset password，然后更新 `.env.prod` 的 `DATABASE_URL` 并重新执行第 5 步。只读账号的密码不受影响。


## 同步可靠性与发布顺序

2026-12-14 起，官方岗位唯一键改为 `(company_id, source, external_job_id)`，社区与平台保留全局来源 ID 唯一约束。迁移保留岗位 UUID 和已有来源关联。上线这次变更时，先暂停定时同步，执行 `python -m database.migrate`，再发布新版 worker 和网站，最后恢复工作流并运行一次全量同步。旧 worker 使用旧的冲突键，不能在迁移后继续运行。

`sync_batches` 记录每轮全量同步的目标数、成功数、失败数和部分同步数。`crawl_runs.is_full_sync` 区分完整结果与部分结果。历史记录不会回填为完整同步，因此迁移后健康检查需等待首次新版全量同步。

`/api/health` 的 `database_ok` 表示数据库查询可用，`ok` 同时要求同步健康。至少 90% 的启用企业须在 4 小时内有完整成功同步，最近企业失败率不得超过 10%，最近完成的整轮同步须成功且不超过 4 小时，最近一轮运行超过 1 小时仍未完成会返回 503。每 2 小时调度保留一轮容错窗口。

企业设为 `enabled: false` 后，下轮同步会关闭其官方开放岗位，保留历史记录和社区岗位。重新启用后再次抓到的岗位会自动恢复开放。

网站概览、公司建议名单及全站技能基线缓存 120 秒。搜索列表仍实时查询。翻译最长接受 12000 字符，单次上游请求最多 8 秒，整篇翻译最多 20 秒。每个服务进程最多同时翻译 2 篇、每分钟最多启动 20 篇，相同内容的进行中请求共享结果，上游失败冷却 60 秒。成功结果持久缓存，失败结果通过 Next.js 数据缓存短暂共享。并发上限按服务进程计算，多实例部署没有跨实例的严格总配额。

`ci.yml` 在 push 和 pull request 时使用独立 PostgreSQL 运行全部 Python 测试、迁移重复执行与只读权限检查，并运行前端单元测试、类型检查、生产构建和 Chromium 端到端测试，不使用生产密钥。
