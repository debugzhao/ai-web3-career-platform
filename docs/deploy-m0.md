# M0 部署手册（Vercel + Neon + GitHub Actions）

> 平台已由项目负责人确认（harness D-01）：网站放 Vercel，数据库用 Neon 免费版 Postgres，定时同步用 GitHub Actions。jdy-server 上另有一个备用的自建数据库容器（`deploy/jdy-server/docker-compose.yml`），M0 不使用，留给 4 周 MVP 评估。

## 谁来做什么

| 步骤 | 操作者 | 说明 |
|---|---|---|
| 0. 创建 GitHub 仓库并推送代码 | ✅ 已完成 | `debugzhao/ai-web3-career-platform`（私有），Actions 与 Vercel 都从这里拉代码 |
| 1. 创建 Neon 项目与数据库 | 👤 人工 | 在 https://console.neon.tech 注册并新建项目；拿到连接串（含 `sslmode=require`） |
| 2. 生成只读账号密码并建表 | 🤖 Agent 或人工 | 本机执行，见下文 |
| 3. 首次全量同步 | 🤖 Agent 或人工 | 本机执行，约 2～3 分钟 |
| 4. 配置 GitHub Secret 与 Vercel 项目 | 👤 人工 | 填写密钥属于人工操作 |
| 5. 部署与验证 | 🤖 Agent | 按 harness M0-OPS-01、M0-OPS-02 的验证方式执行 |
| 6. 回滚演练 | 🤖 Agent + 👤 人工 | Vercel 控制台「Promote to Production」切回上一版本 |

## 2. 建表与只读账号

在本机终端执行（连接串不要写进任何文件或命令历史以外的地方）：

```bash
read -rs DATABASE_URL && export DATABASE_URL          # 粘贴 Neon 的读写连接串
export CAREER_READONLY_PASSWORD="$(openssl rand -base64 24 | tr -d '/+=')"
echo "$CAREER_READONLY_PASSWORD"                        # 记下来，第 4 步要用
uv run python -m database.migrate                       # 远程库未设置密码时会拒绝执行
```

只读连接串的格式：`postgresql://career_readonly:<密码>@<Neon 主机>/<库名>?sslmode=require`。

## 3. 首次全量同步

```bash
uv run python -m workers.sync --all                     # 成功率低于 90% 时退出码为 1
```

## 4. 配置密钥

| 位置 | 名称 | 值 |
|---|---|---|
| GitHub 仓库 → Settings → Secrets and variables → Actions | `DATABASE_URL` | Neon **读写**连接串 |
| Vercel 项目 → Settings → Environment Variables（Production） | `DATABASE_URL_READONLY` | **只读**连接串 |

Vercel 项目设置：Root Directory 选 `apps/web`，框架自动识别为 Next.js。**不要**在 Vercel 中配置读写连接串。

## 5. 验证

```bash
export WEB_URL=https://<Vercel 分配的域名>
curl -sI "$WEB_URL" | head -1                           # 期望 HTTP/2 200
curl -s "$WEB_URL/api/health"                           # 期望 ok=true，open_jobs ≥ 1000，last_success_age_hours ≤ 6
WEB_URL="$WEB_URL" make web-e2e
gh workflow run sync.yml && gh run watch "$(gh run list --workflow=sync.yml -L1 --json databaseId -q '.[0].databaseId')" --exit-status
```

监控与冒烟检查请探测 `/api/health`：数据库不可用时它返回 503，而首页仍返回 200 并显示错误提示。

## 6. 回滚

- **网站**：Vercel → Deployments → 选上一个正常版本 → Promote to Production。
- **数据**：M0 的表结构变更只有新增，同步任务失败不会改动岗位状态；如需停止同步，在 GitHub Actions 中 Disable workflow `sync-jobs`。
