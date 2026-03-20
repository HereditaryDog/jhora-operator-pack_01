# Feishu Real UAT

## 场景 A：私聊完整输入

### 测试消息模板

```text
Name: Li Jingran
Birth Date: 1999-11-17
Birth Time: 04:30
Timezone: 8
Location: Kunming
Question: 请给我一份完整占星解读
Focus: full-life
```

### 预期行为

- 机器人识别为新请求
- 本地 OpenClaw agent 被调用
- 完整报告回到同一私聊
- 本地生成完整请求审计链路

### 需要保存的证据路径

- `out/feishu_real/webhook_events/<event_id>.json`
- `out/feishu_real/requests/<request_id>/request_context.json`
- `out/feishu_real/requests/<request_id>/delivery_history/`
- `out/feishu_real/requests/<request_id>/delivery_receipt.json`
- `out/feishu_real/requests/<request_id>/sender_receipt.json`
- `out/feishu_real/requests/<request_id>/pipeline_output/pipeline_receipt.json`
- `out/feishu_real/requests/<request_id>/report_user_visible.md`

### 判定成功标准

- Feishu 私聊窗口能看到完整报告
- `sender_receipt.json` 标记投递成功
- `pipeline_receipt.json` 中 `compute_ok=true` 且 `reader_ok=true`

## 场景 B：群聊 @机器人 完整输入

### 测试消息模板

```text
@机器人
Name: Li Jingran
Birth Date: 1999-11-17
Birth Time: 04:30
Timezone: 8
Location: Kunming
Question: 请在群里直接返回完整解读
Focus: full-life
```

### 预期行为

- 系统识别群聊并要求必须 `@机器人`
- 本地 OpenClaw agent 被调用
- 完整报告真实回到同一群
- 请求证据落盘到新的 `request_id` 目录

### 需要保存的证据路径

- `out/feishu_real/webhook_events/<event_id>.json`
- `out/feishu_real/requests/<request_id>/request_context.json`
- `out/feishu_real/requests/<request_id>/delivery_history/`
- `out/feishu_real/requests/<request_id>/delivery_receipt.json`
- `out/feishu_real/requests/<request_id>/sender_receipt.json`
- `out/feishu_real/requests/<request_id>/pipeline_output/pipeline_receipt.json`
- `out/feishu_real/requests/<request_id>/report_user_visible.md`

### 判定成功标准

- 群内能看到完整报告
- 没有被错误忽略为“未 @ 机器人”
- `request_context.json` 中 `chat_type=group`
- `sender_receipt.json` 中 `chat_id` 指向目标群
