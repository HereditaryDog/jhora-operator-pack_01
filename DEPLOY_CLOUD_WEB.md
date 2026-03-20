# Cloud Deploy Guide

这份仓库现在支持两条云上入口：

1. 网页入口：`web_app.py`
2. Feishu webhook：`feishu_webhook_server.py`

推荐的最小线上结构：

```text
Browser -> Caddy(443) -> web_app.py:8790
Feishu -> Caddy(443) -> feishu_webhook_server.py:8787
web_app.py / feishu_webhook_server.py -> openclaw_astrology_handoff.py
openclaw_astrology_handoff.py -> pipeline_runner.py -> report_user_visible.docx
```

## 1. 服务器准备

建议系统：

- Ubuntu 24.04 LTS
- Debian 12

安装运行依赖：

```bash
sudo apt update
sudo apt install -y python3 python3-venv python3-pip poppler-utils caddy
```

说明：

- `poppler-utils` 提供 `pdftoppm`，云服务器上流年星历 PDF 转页图依赖它。
- 这一步是为了替代 macOS 上的 `sips`。

## 2. 部署代码

```bash
sudo mkdir -p /opt/jhora-operator-pack
sudo chown -R "$USER":"$USER" /opt/jhora-operator-pack
git clone <your-repo-url> /opt/jhora-operator-pack
cd /opt/jhora-operator-pack
python3 -m venv .venv
source .venv/bin/activate
pip install -U pip
pip install -r requirements.txt
chmod +x scripts/run_web_app.sh scripts/run_feishu_real.sh
```

## 3. 准备环境变量

复制模板：

```bash
cp deploy/cloud/.env.cloud.example .env.local
```

至少要补齐这些值：

- `READER_API_KEY`
- `READER_MODEL=gemini-3.1-pro-preview`
- `TRANSIT_EPHEMERIS_DIR`
- `WEB_PUBLIC_BASE_URL`
- Feishu 要上线时再补：
  - `FEISHU_APP_ID`
  - `FEISHU_APP_SECRET`
  - `FEISHU_VERIFY_TOKEN`
  - `FEISHU_PUBLIC_BASE_URL`

如果云上先只跑网页，不跑 Feishu，可以暂时不填 Feishu 那组。

## 4. 上传流年星历 PDF

把你的星历 PDF 放到：

```text
$TRANSIT_EPHEMERIS_DIR
```

文件名必须保持这种格式：

```text
1950_1954.pdf
1955_1959.pdf
...
2045_2050.pdf
```

## 5. 本机先验启动

启动网页：

```bash
./scripts/run_web_app.sh --env-file .env.local
```

启动 Feishu webhook：

```bash
./scripts/run_feishu_real.sh --env-file .env.local
```

默认端口：

- Web: `8790`
- Feishu webhook: `8787`

## 6. 配置 Caddy

复制并修改：

```bash
sudo cp deploy/cloud/Caddyfile.example /etc/caddy/Caddyfile
sudo systemctl reload caddy
```

路由逻辑：

- `/` 和网页 API -> `127.0.0.1:8790`
- `/feishu/webhook` -> `127.0.0.1:8787`

## 7. 配置 systemd

创建运行用户：

```bash
sudo useradd -r -s /usr/sbin/nologin jhora || true
sudo chown -R jhora:jhora /opt/jhora-operator-pack
```

安装服务：

```bash
sudo cp deploy/cloud/systemd/jhora-web.service /etc/systemd/system/
sudo cp deploy/cloud/systemd/jhora-feishu.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now jhora-web
sudo systemctl enable --now jhora-feishu
```

查看状态：

```bash
sudo systemctl status jhora-web
sudo systemctl status jhora-feishu
journalctl -u jhora-web -f
journalctl -u jhora-feishu -f
```

## 8. 最小网页工作流

网页会提供：

- 提交姓名、出生日期、出生时间、出生地、问题
- 后台异步跑 `openclaw_astrology_handoff.py`
- 轮询请求状态
- gate 通过后提供 `docx` 下载

关键路径：

- Web 提交目录：
  - `out/web_app/requests/<request_id>/`
- 最终 docx：
  - `out/web_app/requests/<request_id>/pipeline_output/report_user_visible.docx`

## 9. 最小上线检查

网页健康检查：

```bash
curl -s http://127.0.0.1:8790/api/health
```

Feishu webhook 健康检查：

```bash
curl -s http://127.0.0.1:8787/feishu/webhook \
  -H 'Content-Type: application/json' \
  -d '{"type":"url_verification","challenge":"probe"}'
```

网页提交测试：

```bash
curl -s http://127.0.0.1:8790/api/requests \
  -H 'Content-Type: application/json' \
  -d '{
    "name":"cloud-smoke",
    "gender":"女",
    "birth_date":"1996-04-01",
    "birth_time":"19:00",
    "timezone":"8",
    "location_name":"江苏南京溧水",
    "priority":"完整分析",
    "question":"请先做一份完整解读"
  }'
```

## 10. 当前最简部署建议

如果你要最快上线：

1. 先只部署 `web_app.py`
2. 确认 Gemini + JHora + docx 下载全通
3. 再接 `feishu_webhook_server.py`
4. 最后再把域名 webhook 地址填回 Feishu 后台

这样排障最短，问题也更容易定位。
