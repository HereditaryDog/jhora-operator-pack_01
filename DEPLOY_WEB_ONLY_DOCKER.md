# Web-Only Docker Deploy

这份说明只保留网页入口，完全不接 Feishu。

目标结构：

```text
Browser -> web_app.py -> openclaw_astrology_handoff.py -> pipeline_runner.py -> report_user_visible.docx
```

## 仓库内单实例入口

如果你希望云服务器只靠一个仓库 URL 获取整套实例，直接看：

- `deploy/web-instance/README.md`
- `deploy/web-instance/bootstrap.sh`

## 1. 服务器要求

建议：

- Ubuntu 24.04 / Debian 12
- Docker Engine
- Docker Compose Plugin

如果服务器还没装 Docker，可参考官方文档：

- [Docker Engine on Ubuntu](https://docs.docker.com/engine/install/ubuntu/)

## 2. 准备目录

```bash
git clone <your-repo-url> /opt/jhora-operator-pack
cd /opt/jhora-operator-pack
cp .env.web.example .env.local
mkdir -p deploy/cloud/ephemeris
mkdir -p out/web_app
```

## 3. 填环境变量

至少要改这些：

- `READER_API_KEY`
- `WEB_PUBLIC_BASE_URL`
- `WEB_LOGIN_PASSWORD`
- `WEB_SESSION_SECRET`
- `WEB_DOMAIN`
- `ACME_EMAIL`

如果你想改端口，再改：

- `WEB_EXPOSE_PORT`

默认建议保持：

- `WEB_BIND_HOST=127.0.0.1`

这样应用只监听本机回环，公网只暴露 Caddy 的 `80/443`。

## 4. 放入流年星历 PDF

把这些 PDF 放到：

```text
deploy/cloud/ephemeris/
```

并保持命名格式：

```text
1950_1954.pdf
1955_1959.pdf
...
2045_2050.pdf
```

## 5. DNS 与 HTTPS 前置

```bash
WEB_DOMAIN=astrology.example.com
```

把 `WEB_DOMAIN` 解析到当前云服务器公网 IP。DNS 生效后，再启动带 HTTPS 的反向代理 profile。

## 6. 一条命令启动 HTTPS 站点

```bash
docker compose --profile proxy up -d --build
```

启动后网页入口就是：

```text
https://<your-domain>
```

应用本身仍在：

```text
http://127.0.0.1:<WEB_EXPOSE_PORT>
```

默认不会裸露到公网，因为 compose 现在默认把 Web 端口绑到 `127.0.0.1`。

默认启用了最小登录保护：

- 所有请求提交
- 最近请求列表
- 报告下载

都必须先输入 `WEB_LOGIN_PASSWORD`。

## 7. 健康检查

```bash
curl -s http://127.0.0.1:8790/api/health
```

预期应返回：

```json
{"status":"ok", ...}
```

认证检查：

```bash
curl -s https://<your-domain>/api/me
```

未登录时应返回：

```json
{"ok":true,"authenticated":false,...}
```

如果证书迟迟不签发，先检查：

- `WEB_DOMAIN` 的 DNS 是否已经指向本机
- 云安全组是否放行 `80` 和 `443`
- 本机防火墙是否放行 `80` 和 `443`

## 8. 查看日志

```bash
docker compose logs -f
```

只看网页服务：

```bash
docker compose logs -f jhora-web
```

只看 HTTPS 反向代理：

```bash
docker compose logs -f caddy
```

## 9. 停止与更新

停止：

```bash
docker compose down
```

如果启用了 `proxy` profile，也建议这样停：

```bash
docker compose --profile proxy down
```

代码更新后重建：

```bash
bash scripts/server_update.sh
```

## 10. 数据落盘位置

网页提交的请求会落在：

```text
out/web_app/requests/<request_id>/
```

最终报告文件：

```text
out/web_app/requests/<request_id>/pipeline_output/report_user_visible.docx
```

## 11. 最小上线建议

如果你要最小公网可用版本：

1. `WEB_BIND_HOST` 保持 `127.0.0.1`
2. 设置 `WEB_DOMAIN` 和 `ACME_EMAIL`
3. 运行 `docker compose --profile proxy up -d --build`
4. 访问 `https://<your-domain>`
5. 用网页登录
6. 确认提交、轮询、下载 `docx` 全通

这样可以完全绕开 Feishu，把网页当成唯一沟通入口，同时避免 8790 裸奔在公网。

## 12. 上线后验收清单

完整命令清单见：

- `SERVER_ACCEPTANCE_CHECKLIST.md`
