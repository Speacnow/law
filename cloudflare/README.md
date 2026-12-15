# Cloudflare 同步触发服务

页面上的「同步更新」按钮不直接抓数据，只触发 GitHub Actions 的 `sync.yml`。
业务代码在 `worker.js`：`POST /api/update` 和 `GET /api/health`，同一份代码同时用于：

- **Worker**：`law-sync`，带每日 `22:07 UTC`（北京时间 06:07）的兜底 cron。
- **Pages Function**：`speacnow-law-sync`，提供页面按钮使用的 `pages.dev` 接口。当前网络访问 `workers.dev` 会超时，所以页面指向 Pages 地址。

## 已部署地址

- 按钮接口：`https://speacnow-law-sync.pages.dev/api/update`
- 健康检查：`https://speacnow-law-sync.pages.dev/api/health`
- Worker（cron 兜底）：`https://law-sync.369613002.workers.dev`（部分网络不可直连，权限正常时 cron 仍会执行）

## 重新部署

需要先在本机安装 Node.js，并在 `cloudflare/` 目录执行：

```powershell
# 登录（首次）
npx wrangler login

# Worker（cron）
npx wrangler deploy

# 如果 GITHUB_TOKEN 没设置过：
# npx wrangler secret put GITHUB_TOKEN

# Pages Function（按钮接口）
npx wrangler pages deploy pages --project-name speacnow-law-sync --branch main
# 如果 GITHUB_TOKEN 没设置过（设置后需要重新 deploy 一次）：
# npx wrangler pages secret put GITHUB_TOKEN --project-name speacnow-law-sync
```

`GITHUB_TOKEN` 只保存在 Cloudflare 的 secret 里，不能写进仓库或前端。当前使用本机已有的 GitHub OAuth 凭据（权限包含 `repo`、`workflow`）作为 secret；如需更严格的隔离，可换成只对 `Speacnow/law` 仓库、仅需 `Actions: Read and write`（`Contents: read` 可选）的细粒度 PAT。

部署后验证：

```powershell
curl https://speacnow-law-sync.pages.dev/api/health
curl -X POST https://speacnow-law-sync.pages.dev/api/update
```

第二条应返回 `{"ok":true,"async":true,...}`，同时 GitHub Actions 里出现一次 `workflow_dispatch` 运行。
