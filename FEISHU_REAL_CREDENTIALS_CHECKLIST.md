# Feishu Real Credentials Checklist

## 外部必须提供的变量

- `FEISHU_APP_ID`
- `FEISHU_APP_SECRET`
- `FEISHU_VERIFY_TOKEN`
- `FEISHU_ENCRYPT_KEY`
- `FEISHU_PUBLIC_BASE_URL`
- `OPENCLAW_AGENT_COMMAND`
- `FEISHU_READER_BASE_URL`
- `FEISHU_READER_API_KEY`
- `FEISHU_READER_MODEL`

## Feishu 后台必须开启的能力 / 权限

- 机器人能力已启用
- 事件订阅已启用
- 允许机器人发送消息到私聊 / 群聊
- 允许获取租户访问令牌
- 目标群对机器人可见
- 目标群允许 `@机器人`

## 事件订阅配置项

- 回调 URL：`<FEISHU_PUBLIC_BASE_URL><FEISHU_WEBHOOK_PATH>`
- Verification Token：与 `.env.local` 中 `FEISHU_VERIFY_TOKEN` 一致
- Encrypt Key：与 `.env.local` 中 `FEISHU_ENCRYPT_KEY` 一致
- 事件至少覆盖：
  - 私聊消息接收
  - 群聊消息接收
  - `@机器人` 场景可见的消息事件

## 群聊可见性 / @机器人要求

- 机器人必须已加入目标群
- 群内成员必须能 `@` 到该机器人
- `FEISHU_REQUIRE_GROUP_MENTION=true` 时，群聊消息只有在 `@机器人` 后才会进入流水线

## URL 验证 / 回调说明

- 外网回调地址必须能访问本机 `scripts/run_feishu_real.sh` 启动出来的 webhook server
- 先在 Feishu 后台通过 URL verification
- 再发送一条真实私聊消息和一条真实群聊 `@机器人` 消息
- 本地证据目录应生成：
  - `out/feishu_real/webhook_events/`
  - `out/feishu_real/requests/<request_id>/`

## 最终启动命令

```bash
cd /Users/tastemaker/deploy/jhora/jhora-operator-pack
cp .env.local.template .env.local
# 填完真实值后
./scripts/run_feishu_real.sh
```

## 联调成功判据

- 私聊消息进入机器人后，完整报告真实回到原私聊
- 群聊 `@机器人` 消息进入机器人后，完整报告真实回到原群
- 每个请求都有以下落盘证据：
  - `request_context.json`
  - `delivery_history/`
  - `delivery_receipt.json`
  - `sender_receipt.json`
  - `pipeline_output/pipeline_receipt.json`
  - `report_user_visible.md`

## 常见失败排查入口

- 凭证缺失：`.env.local`
- 本地自检：`out/feishu_selfcheck_real/selfcheck.json`
- Webhook 接入：`out/feishu_real/webhook_events/`
- OpenClaw handoff：`out/feishu_real/requests/<request_id>/openclaw_command_receipt.json`
- 回投结果：`out/feishu_real/requests/<request_id>/sender_receipt.json`
