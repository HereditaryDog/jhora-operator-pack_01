# Frontend MVP Brief

## 1. 这是什么

这是一个 **纯 Web 的吠陀占星报告生成系统**，不是普通聊天机器人，也不是泛化 AI 助手。

用户在网页里通过对话提交自己的出生信息和关注点，系统在后台完成以下流程：

1. 结构化收集用户资料
2. 调用本地 `PyJHora / JHora` 计算命盘事实
3. 将命盘事实、分盘、Shadbala、Vimsottari Dasa、星历 PDF 页图一起交给 Gemini
4. 生成多卷完整报告
5. 通过质量门校验
6. 输出最终 `report_user_visible.docx`

前端的职责不是“做一个表单壳子”，而是把这个复杂、长耗时、强约束的后台工作流包装成一个 **黑色深空风格、标准大模型对话框形态** 的 MVP。

## 2. 它不是什么

- 不是 open-ended chatbot
- 不是通用知识问答产品
- 不是 streaming token-first 的 LLM playground
- 不是 Feishu 机器人前端
- 不是一次短回复就结束的轻量占卜工具

本系统的核心是：**一条对话驱动一个正式报告生成任务**。

## 3. 产品目标

做一个最小可用前端，让用户感觉像在和一个专业占星研究 agent 对话，但实际上前端主要承担：

- 对话式收集必要字段
- 展示后台阶段进度
- 展示任务状态和质量门结果
- 提供最终 `docx` 下载

## 4. 参考交互：借鉴 atypica.ai，但不要照抄视觉

这次参考 `atypica.ai` 的重点不是配色，而是 **交互结构**。

可参考的交互原则：

1. **统一对话入口**
   - 用户不是进入多页表单流程
   - 用户只需要在一个聊天界面开始
   - 整个研究/生成流程在后台自动展开

2. **单聊天驱动复杂后台工作流**
   - 类似 `atypica.ai` 从一句问题触发完整研究流程
   - 我们这里是从一段出生信息和关注点触发完整命盘解读流程

3. **透明的执行感**
   - `atypica.ai` 在 changelog 中提到过 unified conversational UI，以及左聊天 / 右 console 的 split-screen 透明执行模式
   - 我们也应该让用户看到“系统正在做什么”，而不是只有一个转圈

4. **结果不是一条聊天气泡，而是正式报告**
   - 重点交付物是 `docx`
   - 聊天只是工作流入口和状态载体

参考来源：
- [atypica.ai 首页](https://atypica.ai/)
- [atypica changelog: Unified Conversational UI / split-screen](https://atypica.ai/changelog)

## 5. 视觉方向：黑色深空 MVP

前端视觉不要沿用当前浅米色页面。

### 视觉关键词

- black deep space
- restrained cinematic
- high-trust
- quiet, premium, technical
- not gamer neon
- not tarot cliché
- not faux mystical purple sludge

### 建议风格

- 背景：近黑深空底色，带非常轻的星云渐变或噪点
- 主色：冷白 + 微蓝灰 + 一点点琥珀/星金作为强调
- 卡片：半透明暗面板，带低强度 blur
- 边框：极细弱对比边界
- 文本：高可读性，不追求花哨字体
- 动效：克制，重点用于“任务进入新阶段”

### 不要做的事

- 不要大面积紫色
- 不要荧光赛博朋克
- 不要做成“算命小程序”
- 不要做成营销 landing page
- 不要把每个状态都做成巨型卡片瀑布

## 6. 目标用户体验

用户打开页面后，应该看到的是：

1. 一个干净的主对话区
2. 一个标准 AI 输入框
3. 一个简洁的右侧执行状态面板，或桌面端右侧 / 移动端底部抽屉
4. 登录后即可开始输入

用户应该可以直接发：

```text
我叫 suki，女，1996 年 4 月 1 日晚上 7 点，出生在江苏南京溧水。请做一份完整解读，优先看整体全盘、事业财运和未来三年趋势。
```

系统前端随后要表现为：

- 识别已收集字段
- 若缺字段，则在聊天里追问
- 字段齐全后，进入正式生成
- 按阶段显示：summary -> volume_1 -> volume_2 -> volume_3 -> assembling -> gate -> docx ready
- 最终出现下载按钮

## 7. 当前系统已经具备的后端能力

### Web 服务

文件：
- [web_app.py](/Users/tastemaker/deploy/jhora/jhora-operator-pack/web_app.py)

已有能力：
- 登录 cookie 会话
- 提交新请求
- 获取请求列表
- 获取单请求状态
- 下载最终产物

### 当前已有前端

文件：
- [web/static/index.html](/Users/tastemaker/deploy/jhora/jhora-operator-pack/web/static/index.html)

当前问题：
- 是表单思维，不是 chat-first
- 浅色，不符合目标审美
- 没有真正的“大模型对话框”感
- 执行过程表达过于工程化，不够产品化

### 报告生成主链路

文件：
- [tools/openclaw_astrology_handoff.py](/Users/tastemaker/deploy/jhora/jhora-operator-pack/tools/openclaw_astrology_handoff.py)
- [pipeline_runner.py](/Users/tastemaker/deploy/jhora/jhora-operator-pack/pipeline_runner.py)
- [report_assembler.py](/Users/tastemaker/deploy/jhora/jhora-operator-pack/report_assembler.py)
- [quality_gate.py](/Users/tastemaker/deploy/jhora/jhora-operator-pack/quality_gate.py)

真实含义：
- 请求提交后不是即时回复
- 后台会起一个正式 job
- 多个阶段产物会先生成
- 只有在 `quality_gate_ok=true` 且 `docx` 存在时，才算完成

### 星历约束

不是让 AI 自己推天文星体。

系统已经要求：
- 流年相关判断必须参考星历 PDF 页图
- 这些 PDF 位于 `deploy/cloud/ephemeris/`

这对前端的影响是：
- 前端不需要自己处理 PDF
- 但要把系统定位说清楚：这是“带星历参考的正式占星报告系统”，不是随便生成的 horoscope chat

## 8. 核心 API 契约

### 8.1 登录状态

`GET /api/me`

返回示例：

```json
{
  "ok": true,
  "authenticated": true,
  "auth_enabled": true,
  "title": "JHora Astrology Portal"
}
```

### 8.2 登录

`POST /api/login`

请求：

```json
{
  "password": "..."
}
```

### 8.3 登出

`POST /api/logout`

### 8.4 提交请求

`POST /api/requests`

当前后端接受的字段：

```json
{
  "name": "suki",
  "gender": "女",
  "birth_date": "1996-04-01",
  "birth_time": "19:00",
  "timezone": "8",
  "location_name": "江苏南京溧水",
  "priority": "完整分析",
  "report_language": "zh-CN",
  "question": "请做一份完整解读，优先看整体全盘、事业财运和未来三年趋势。"
}
```

最小必填：
- `name`
- `birth_date`
- `birth_time`
- `location_name`

### 8.5 请求列表

`GET /api/requests`

### 8.6 单请求状态

`GET /api/requests/:request_id`

关键返回字段：

- `status`
- `reading_state.current_mode`
- `quality_gate_ok`
- `quality_gate_score`
- `download_urls.docx`
- `download_urls.markdown`
- `download_urls.acceptance_report`

### 8.7 下载产物

`GET /artifacts/:request_id/pipeline_output/report_user_visible.docx`

## 9. 状态机：前端必须理解的任务生命周期

不是简单的 `loading -> done`。

### 状态大致分为

1. `queued`
2. `running`
3. `completed`
4. `failed`
5. `unknown`

### `running` 阶段内部还会有：

- `summary`
- `volume_1`
- `volume_2`
- `volume_3`
- 之后进入最终装配与 gate

### 前端应该如何表现

推荐在右侧执行面板中展示：

- Intake complete
- Chart facts computed
- Summary generated
- Volume 1 generating / done
- Volume 2 generating / done
- Volume 3 generating / done
- Final report assembling
- Quality gate validating
- DOCX ready

## 10. 什么叫“完成”

对前端来说，**只有以下条件同时满足才叫完成**：

- `status = completed`
- `quality_gate_ok = true`
- `download_urls.docx` 存在

如果只是有 markdown 或者 summary，不算最终完成。

## 11. 什么叫“失败”

以下都应作为失败或异常态处理：

- `status = failed`
- `quality_gate_ok = false`
- `status = unknown`
- 轮询长时间不前进

前端不要把失败伪装成“快好了”。

## 12. 前端 MVP 的推荐信息架构

### 桌面端

**左侧：主聊天区**
- 欢迎消息
- 用户消息
- 系统消息
- 字段确认消息
- 生成进度消息
- 最终交付卡片

**右侧：执行面板**
- 当前请求 ID
- 已确认资料卡
- 当前阶段
- 卷宗阶段进度
- Gate 状态
- 下载入口

### 移动端

- 主聊天区全宽
- 执行面板变成底部抽屉 / tabs

## 13. MVP 组件清单

前端 agent 至少需要这些组件：

1. `AppShell`
2. `AuthGate`
3. `ChatLayout`
4. `MessageList`
5. `MessageBubble`
6. `Composer`
7. `ExecutionPanel`
8. `FieldSummaryCard`
9. `StageTimeline`
10. `ArtifactCard`
11. `RequestHistoryDrawer`

## 14. 关键交互设计

### 14.1 首屏

不是表单，不是 marketing hero。

首屏要像一个标准 AI 产品：
- 一句清晰定位
- 一个对话输入框
- 一条简短解释：输入出生资料和你最关心的问题，系统将生成正式多卷报告

### 14.2 输入框

标准大模型对话框：
- 多行 textarea
- Enter / Cmd+Enter 行为明确
- 支持 placeholder 提示示例

placeholder 建议：

```text
输入你的姓名、性别、出生日期、出生时间、出生地，以及最想优先看的问题…
```

### 14.3 对话行为

前端第一期可以是“chat-like shell + backend structured submit”，不必真的做复杂 agent parsing。

可行 MVP 方案：
- 用户发一条自然语言
- 前端先本地/后端解析出结构字段
- 如果缺字段，前端在聊天中继续追问
- 收齐后再调用 `/api/requests`

### 14.4 结果交付

最终交付不应只是文字气泡。

应出现一个正式交付卡片，至少包含：
- 报告已完成
- 质量门通过
- 下载 `DOCX`
- 查看 Markdown
- 查看 Gate 报告

## 15. 推荐的黑色深空 MVP 页面文案

### 标题

`你的命盘，不该是一段随口生成的回答。`

### 副标题

`输入出生信息与关注点，系统会生成一份经过质量校验的正式占星报告。`

### 空态提示

`你可以直接输入一整段自然语言资料，例如：我叫... 出生于... 我想先看事业财运...`

## 16. 与当前系统对接时，前端 agent 必须知道的限制

1. 后端当前是“任务制”，不是 token streaming
2. 真正完成往往需要几分钟，不是一两秒
3. 结果文件是 `docx`，这才是最终交付物
4. 质量门不过，不应该显示“完成”
5. 系统是强约束生成，不是自由聊天
6. 星历 PDF 是后台硬依赖之一
7. 这是中文深度报告系统，但支持报告语言切换

## 17. 前端第一版最合理的实现策略

### 不要做

- 不要一开始就做多会话复杂历史系统
- 不要一开始就做模型切换
- 不要先做多人协作
- 不要先做 prompt playground

### 应该先做

1. 登录保护
2. 单会话 chat UI
3. 一个正在运行的任务面板
4. 请求历史列表
5. `docx` 下载

## 18. 推荐给前端 agent 的实现目标

请把当前浅色表单式页面，改造成一个：

- 黑色深空视觉
- 标准大模型聊天框
- 左 chat / 右 execution panel 的双栏结构
- 移动端可折叠
- 不依赖 Feishu
- 以 `docx` 交付为终点

参考 `atypica.ai` 的地方是：

- 单对话驱动复杂流程
- 后台执行透明化
- 报告型结果交付

不要参考它的地方是：

- 配色
- 研究 persona 的业务语义

## 19. 可以直接抄给前端 agent 的一句话任务定义

请基于当前 `JHora Operator Pack` 的 Web API，设计并实现一个 **黑色深空风格的 chat-first MVP 前端**。它应该看起来像一个高质量大模型对话产品，但本质上服务于“正式占星报告生成”任务：用户在聊天框输入出生资料与问题，系统在右侧执行面板中展示 `summary -> volume_1 -> volume_2 -> volume_3 -> gate -> docx` 的后台进度，最终以 `docx` 下载卡片完成交付。界面交互结构参考 `atypica.ai` 的 unified conversational UI / split-screen transparency，但视觉必须是深色、克制、可信、高端的 deep-space 风格，而不是浅色研究产品。
