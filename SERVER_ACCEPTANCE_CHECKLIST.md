# Server Acceptance Checklist

这份清单用于云服务器上线后的最小验收，目标是确认：

- 域名与 HTTPS 正常
- 登录保护正常
- Web 提交流程正常
- 后台正式流水线正常
- Gate 通过后可以下载最终 `docx`

以下命令默认在服务器项目目录执行：

```bash
cd /opt/jhora-operator-pack
```

并假设：

```bash
export DOMAIN="astrology.example.com"
export WEB_PASSWORD="替换成你的 WEB_LOGIN_PASSWORD"
```

## 1. 容器状态

```bash
docker compose --profile proxy ps
```

预期：

- `jhora-web` 为 `running`
- `jhora-caddy` 为 `running`

## 2. 端口监听

```bash
ss -ltnp | grep -E ':80 |:443 |:8790 '
```

预期：

- `0.0.0.0:80`
- `0.0.0.0:443`
- `127.0.0.1:8790`

说明：

- 8790 默认只应监听回环地址，不应直接暴露公网

## 3. DNS 与 HTTPS

```bash
getent hosts "$DOMAIN"
```

```bash
curl -I "http://$DOMAIN"
```

```bash
curl -I "https://$DOMAIN"
```

预期：

- 域名能解析到当前服务器公网 IP
- `http://` 会跳转到 `https://`
- `https://` 返回 `200` 或 `302`

## 4. 健康检查

```bash
curl -s "https://$DOMAIN/api/health"
```

预期返回包含：

- `"status":"ok"`

## 5. 未登录访问检查

```bash
curl -s "https://$DOMAIN/api/me"
```

预期返回包含：

- `"authenticated":false`

```bash
curl -i -s "https://$DOMAIN/api/requests"
```

预期：

- HTTP `401 Unauthorized`

## 6. 登录检查

```bash
curl -s \
  -c /tmp/jhora.cookies \
  -H 'Content-Type: application/json' \
  -d "{\"password\":\"$WEB_PASSWORD\"}" \
  "https://$DOMAIN/api/login"
```

预期返回包含：

- `"ok":true`
- `"authenticated":true`

登录后再检查：

```bash
curl -s -b /tmp/jhora.cookies "https://$DOMAIN/api/me"
```

预期返回包含：

- `"authenticated":true`

## 7. 提交一条真实验收请求

```bash
curl -s \
  -b /tmp/jhora.cookies \
  -H 'Content-Type: application/json' \
  -d '{
    "name":"suki",
    "gender":"女",
    "birth_date":"1996-04-01",
    "birth_time":"19:00",
    "timezone":"8",
    "location_name":"江苏南京溧水",
    "priority":"完整分析",
    "report_language":"zh-CN",
    "question":"请做一份完整解读，优先看整体全盘、事业财运与未来三年趋势。"
  }' \
  "https://$DOMAIN/api/requests"
```

预期返回包含：

- `"ok":true`
- `"request_id":"..."`
- `"status_url":"/api/requests/..."`

把 `request_id` 记下来：

```bash
export REQUEST_ID="把上一步返回的 request_id 粘贴到这里"
```

## 8. 轮询状态

```bash
watch -n 10 "curl -s -b /tmp/jhora.cookies https://$DOMAIN/api/requests/$REQUEST_ID"
```

你关心的字段：

- `"status":"running"` -> 正在处理
- `"reading_state"` -> 当前卷宗阶段
- `"status":"completed"` -> 已完成
- `"quality_gate_ok":true` -> Gate 通过
- `"download_urls"` -> 可下载成品

如果不想用 `watch`：

```bash
curl -s -b /tmp/jhora.cookies "https://$DOMAIN/api/requests/$REQUEST_ID"
```

## 9. 服务器侧落盘检查

```bash
ls -lah "out/web_app/requests/$REQUEST_ID"
```

```bash
ls -lah "out/web_app/requests/$REQUEST_ID/pipeline_output"
```

预期至少应看到：

- `openclaw_handoff_receipt.json`
- `pipeline_receipt.json`
- `reading_state.json`
- `report_user_visible.md`
- `report_user_visible.docx`
- `e2e_acceptance_report.md`

## 10. Gate 报告检查

```bash
sed -n '1,120p' "out/web_app/requests/$REQUEST_ID/pipeline_output/e2e_acceptance_report.md"
```

预期：

- 分数满足要求
- `Passed` 为全部通过
- 没有长度不足、模板占位、priority 冲突、封面缺失等失败项

## 11. 下载最终 DOCX

```bash
curl -L \
  -b /tmp/jhora.cookies \
  -o /tmp/report_user_visible.docx \
  "https://$DOMAIN/artifacts/$REQUEST_ID/pipeline_output/report_user_visible.docx"
```

```bash
ls -lh /tmp/report_user_visible.docx
```

预期：

- 文件下载成功
- 文件大小大于 `0`

## 12. 最近请求列表检查

```bash
curl -s -b /tmp/jhora.cookies "https://$DOMAIN/api/requests"
```

预期：

- 最新请求出现在列表中
- `status=completed`
- `quality_gate_ok=true`

## 13. 退出登录检查

```bash
curl -s -b /tmp/jhora.cookies -c /tmp/jhora.cookies -X POST "https://$DOMAIN/api/logout"
```

```bash
curl -i -s -b /tmp/jhora.cookies "https://$DOMAIN/api/requests"
```

预期：

- 再次访问受保护接口时回到 `401`

## 14. 故障排查入口

Web 服务日志：

```bash
docker compose logs --tail=200 jhora-web
```

Caddy 日志：

```bash
docker compose logs --tail=200 caddy
```

查看单条请求目录：

```bash
find "out/web_app/requests/$REQUEST_ID" -maxdepth 3 -type f | sort
```

## 15. 通过标准

只有同时满足以下条件，才算服务器上线验收通过：

- `https://$DOMAIN` 可访问
- 未登录时受保护接口返回 `401`
- 登录后可以提交请求
- 请求状态最终为 `completed`
- `quality_gate_ok=true`
- `report_user_visible.docx` 可以通过下载接口拿到
- 服务器本地落盘完整
