# Web Instance

这是仓库内的纯 Web 单实例入口。

目标是让云服务器只需要拿到 **一个仓库 URL**，就能把当前这整套网页占星工作流拉到本机：

- Web 前端
- 登录保护
- Docker Compose
- HTTPS 反向代理
- 星历 PDF 目录
- 报告输出目录

## 最短思路

服务器只需要：

1. 安装 Git 和 Docker
2. 执行 bootstrap 脚本
3. 填 `.env.local`
4. 放星历 PDF
5. 启动容器

## 用法

如果仓库地址是：

```bash
export REPO_URL="https://github.com/your-org/jhora-operator-pack.git"
```

最稳妥的方式是在服务器执行：

```bash
bash deploy/web-instance/bootstrap.sh "$REPO_URL"
```

如果你的代码托管平台支持原始文件 URL，也可以直接下载 bootstrap 脚本：

```bash
export BOOTSTRAP_URL="https://raw.githubusercontent.com/your-org/jhora-operator-pack/main/deploy/web-instance/bootstrap.sh"
curl -fsSL "$BOOTSTRAP_URL" -o /tmp/jhora-bootstrap.sh
bash /tmp/jhora-bootstrap.sh "$REPO_URL"
```

## bootstrap 做的事

- clone 或更新仓库到 `/opt/jhora-operator-pack`
- 自动创建：
  - `.env.local`
  - `deploy/cloud/ephemeris/`
  - `out/web_app/`
- 检查 Docker / Compose 是否可用
- 输出下一步启动命令

## 下一步

执行完 bootstrap 后，继续看：

- `/opt/jhora-operator-pack/DEPLOY_WEB_ONLY_DOCKER.md`
- `/opt/jhora-operator-pack/SERVER_ACCEPTANCE_CHECKLIST.md`

至少补这些环境变量：

- `READER_API_KEY`
- `WEB_LOGIN_PASSWORD`
- `WEB_SESSION_SECRET`

如果直接挂域名 HTTPS，再补：

- `WEB_DOMAIN`
- `ACME_EMAIL`

## 一条命令启动测试版

如果你只是要最快启动 IP 测试版：

```bash
cd /opt/jhora-operator-pack
docker compose up -d --build
```

## 一条命令启动 HTTPS 正式入口

如果 DNS 和 80/443 都准备好了：

```bash
cd /opt/jhora-operator-pack
docker compose --profile proxy up -d --build
```

## 后续更新

代码合并到远端后，服务器只需要：

```bash
cd /opt/jhora-operator-pack
bash scripts/server_update.sh
```

如果当前实例不走 HTTPS 代理：

```bash
cd /opt/jhora-operator-pack
bash scripts/server_update.sh --no-proxy
```
