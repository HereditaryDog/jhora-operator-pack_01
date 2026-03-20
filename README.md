# JHora Operator Pack

Current version: `1.1.0`

This repository is the hardened local pipeline for:
1. computing chart artifacts with PyJHora
2. generating `reader_payload.md`
3. running the reader model through a formal script path
4. writing a structured `pipeline_receipt.json`

The main runtime does not depend on JHora GUI automation. Old GUI/JHora notes remain only as legacy references.

## Installation

```bash
cd /Users/tastemaker/deploy/jhora/jhora-operator-pack
python3 -m venv .venv
source .venv/bin/activate
pip install -U pip
pip install -r requirements.txt
```

Optional legacy GUI extras:

```bash
pip install -r requirements-legacy-gui.txt
```

## Cloud + Web Deploy

最小云部署和网页入口说明见：

- `DEPLOY_CLOUD_WEB.md`
- `DEPLOY_WEB_ONLY_DOCKER.md`
- `GIT_COLLAB_WORKFLOW.md`

新增的网页入口文件：

- `web_app.py`
- `web/static/index.html`
- `scripts/run_web_app.sh`
- `Dockerfile`
- `docker-compose.yml`
- `deploy/web-instance/README.md`
- `deploy/web-instance/bootstrap.sh`
- `scripts/server_update.sh`
- `scripts/repo_safety_check.sh`

如果你现在只想保留网页入口、完全不用 Feishu：

```bash
cp .env.web.example .env.local
docker compose up -d --build
```

上线前至少补齐：

- `WEB_LOGIN_PASSWORD`
- `WEB_SESSION_SECRET`

如果要直接挂域名和 HTTPS：

- 设置 `WEB_DOMAIN`
- 设置 `ACME_EMAIL`
- 保持 `WEB_BIND_HOST=127.0.0.1`
- 用 `docker compose --profile proxy up -d --build`

如果后面改成真正的 Git 协作更新链路：

```bash
bash scripts/server_update.sh
```

## Versioning

This repository is now Git-first.

- Source of truth: Git `main`
- Current version: see `VERSION`
- Release notes: see `CHANGELOG.md`

Rule:
- every releasable update must bump `VERSION`
- every releasable update must append a changelog entry
- `.tgz` bundles are transport artifacts only, not the source of truth

## Environment Variables

Reader credentials can be provided with either the canonical `READER_*` names or the compatible `OPENAI_*` names.

- `READER_BASE_URL` or `OPENAI_BASE_URL`: model gateway base URL
- `READER_API_KEY` or `OPENAI_API_KEY`: API key
- `READER_BEARER_TOKEN` or `OPENAI_BEARER_TOKEN`: explicit OAuth bearer token
- `READER_TOKEN_FILE` or `OPENAI_TOKEN_FILE`: path to a file containing a bearer token or token JSON
- `READER_TOKEN_COMMAND` or `OPENAI_TOKEN_COMMAND`: shell command that prints a bearer token or token JSON
- `READER_TOKEN_JSON_PATH` or `OPENAI_TOKEN_JSON_PATH`: comma-separated JSON paths used to extract the token from file/command output
- `READER_MODEL` or `OPENAI_MODEL`: primary reader model
- `READER_FALLBACK_MODELS`: optional comma-separated fallback models
- `READER_MAX_TOKENS`: optional, default `2800`
- `READER_TEMPERATURE`: optional, default `0.6`
- `READER_TIMEOUT`: optional, default `90`
- `READER_RETRIES`: optional, default `1`
- `READER_BACKOFF`: optional, default `1.3`
- `PROJECT_ROOT`: optional override for the repo root
- `OPENCLAW_WORKSPACE`: optional workspace alias; defaults to `PROJECT_ROOT`
- `PYTHON_BIN`: optional Python interpreter override for the shell wrappers

If `.env.local` exists in the repo root, `pipeline_runner.py` will read it automatically.

Token-file example:

```bash
OPENAI_BASE_URL="https://api.openai.com/v1"
OPENAI_MODEL="gpt-5.4"
OPENAI_TOKEN_FILE="$HOME/.codex/auth.json"
OPENAI_TOKEN_JSON_PATH="tokens.access_token"
```

Token-command example:

```bash
OPENAI_BASE_URL="https://api.openai.com/v1"
OPENAI_MODEL="gpt-5.4"
OPENAI_TOKEN_COMMAND="python3 tools/print_codex_access_token.py"
```

## One-Command Run

Compute + reader + receipt + acceptance report:

```bash
./run_e2e.sh --input tests/li_jingran_19991117_043000.json --out out/li_jingran_e2e --model gpt-5
```

Gemini OpenAI-compatible example:

```bash
./run_e2e.sh \
  --input tests/li_jingran_19991117_043000.json \
  --out out/li_jingran_all_gemini \
  --reader-mode all \
  --base-url https://generativelanguage.googleapis.com/v1beta/openai \
  --api-key "$GEMINI_API_KEY" \
  --model gemini-3-flash-preview \
  --max-tokens 1200
```

Compute only:

```bash
./run_chart.sh --input tests/sample_input.json --out out/sample_compute
```

## Automated Validation

```bash
./.venv/bin/python -m engine.smoke_test
./.venv/bin/pytest tests/test_compute_smoke.py tests/test_reader_smoke.py
```

## Feishu Ready For Creds

Copy the template and fill the Feishu section:

```bash
cd /Users/tastemaker/deploy/jhora/jhora-operator-pack
cp .env.example .env.local
```

Real credentials prep documents:

- `FEISHU_REAL_CREDENTIALS_CHECKLIST.md`
- `FEISHU_REAL_UAT.md`
- `scripts/run_feishu_real.sh`

Minimum Feishu env vars:

- `FEISHU_APP_ID`
- `FEISHU_APP_SECRET`
- `FEISHU_VERIFY_TOKEN`
- `FEISHU_BASE_URL` default is `https://open.feishu.cn/open-apis`
- `FEISHU_WEBHOOK_HOST`
- `FEISHU_WEBHOOK_PORT`
- `FEISHU_WEBHOOK_PATH`
- `FEISHU_WORK_ROOT`
- `FEISHU_DRY_RUN_SENDER`
- `FEISHU_AGENT_MODE`
- `OPENCLAW_AGENT_COMMAND`
- `OPENCLAW_AGENT_TIMEOUT`
- `FEISHU_READER_BASE_URL`
- `FEISHU_READER_API_KEY`
- `FEISHU_READER_MODEL`

Default ingress-to-agent path:

```text
Feishu webhook -> feishu_webhook_server.py -> feishu_real_mode.py ->
feishu_openclaw_adapter.py -> local OpenClaw agent command ->
request output dir -> feishu_sender.py
```

Local selfcheck without real credentials:

```bash
python3 feishu_selfcheck.py --env-file .env.example --work-root out/feishu_selfcheck_ready
```

Local webhook dry-run server:

```bash
python3 feishu_webhook_server.py \
  --env-file .env.example \
  --work-root out/feishu_webhook_ready \
  --dry-run-sender \
  --run-openclaw-agent
```

Dry-run URL verification:

```bash
curl -sS -X POST http://127.0.0.1:8787/feishu/webhook \
  -H 'Content-Type: application/json' \
  -d '{"type":"url_verification","challenge":"ready-for-creds"}'
```

Dry-run event callback:

```bash
curl -sS -X POST http://127.0.0.1:8787/feishu/webhook \
  -H 'Content-Type: application/json' \
  --data @tests/fixtures/feishu_private_complete_event.json
```

The default `.env.example` points `OPENCLAW_AGENT_COMMAND` to:

```bash
python3 $PROJECT_ROOT/tools/mock_openclaw_agent.py --input {input_path} --out {output_dir} --request-context {request_context_path}
```

Replace it with the real target-machine local OpenClaw agent entrypoint when available.

Real-mode webhook steps after credentials are ready:

1. Create a Feishu custom app and enable bot capability.
2. Add event subscriptions for message receive and URL verification.
3. Point the callback URL to `http://<host>:<port><path>` from `.env.local`.
4. Grant message send permission and tenant access token permission.
5. Invite the bot into the target group and allow `@bot`.
6. Set `FEISHU_DRY_RUN_SENDER=false`.
7. Replace `OPENCLAW_AGENT_COMMAND` with the real local OpenClaw agent command.
8. Start `./scripts/run_feishu_real.sh`.

Feishu request artifacts land under:

```text
out/feishu_real/
  webhook_events/
  threads/
  requests/<request_id>/
    incoming_events/
    pipeline_input.json
    request_context.json
    delivery_outbox.json
    delivery_receipt.json
    sender_receipt.json
    report_user_visible.md
    openclaw_command_receipt.json
    pipeline_output/
      pipeline_receipt.json
```

## Output Artifacts

A successful full run writes:

- `chart.json`
- `chart.txt`
- `reader_payload.md`
- `reading_state.json`
- `reading/reading_*.md`
- `reading/reading_*.meta.json`
- `pipeline_receipt.json`
- `e2e_acceptance_report.md` when reader mode is `all`

`reading_state.json` now advances from `computed` to `reading` to `completed` as each reader mode finishes.

## Common Errors And Fixes

- `Missing reader configuration`
  Fix: set `READER_*` or `OPENAI_*` env vars, or put them in `.env.local`.

- `INPUT_VALIDATION_FAILED`
  Fix: fill in `birth.date`, `birth.time`, `birth.timezone`, `birth.location.name`, `birth.location.lat`, `birth.location.lon`.

- Reader gets `404` on one endpoint
  Fix: usually none. `reader_runner.py` auto-probes multiple endpoint shapes before failing.

- Gemini-compatible provider returns `Missing or invalid Authorization header`
  Fix: use `--api-key` / `READER_API_KEY`. The runner sends it as a bearer token for OpenAI-compatible calls.

- `gpt-5.2` or `gpt-5.4` times out on an OpenAI-compatible gateway
  Fix: pass `--model gpt-5`, or set `READER_FALLBACK_MODELS=gpt-5,gpt-5.1`.

- OAuth bearer is present but the run still fails
  Fix: check the receipt. Common causes are missing scopes or `insufficient_quota`. Token-file / token-command support fixes injection, not provider billing or scope limits.

- `outside Moshier planet range`
  Fix: keep the runtime patch in place. `run_operator.py` already applies the PyJHora compatibility patch automatically.

- PyQt-related install issues
  Fix: skip `requirements-legacy-gui.txt` unless you are explicitly working on legacy GUI notes.

- `FEISHU_APP_ID` or `FEISHU_APP_SECRET` is missing
  Fix: leave `FEISHU_DRY_RUN_SENDER=true` for local validation; add the real app credentials before private/group live tests.

- Feishu URL verification fails
  Fix: make sure the callback path in Feishu exactly matches `FEISHU_WEBHOOK_PATH`, and test locally with `curl` against `feishu_webhook_server.py`.

- Feishu bot receives private messages but not group mentions
  Fix: confirm the bot is in the group, has group visibility, and the group event payload includes a bot mention. Keep `FEISHU_REQUIRE_GROUP_MENTION=true`.

- Feishu sender initializes but cannot deliver
  Fix: verify bot send-message permission and tenant token scope. Run `python3 feishu_selfcheck.py --env-file .env.local` first, then inspect `sender_receipt.json`.

- Feishu webhook receives events but local agent never runs
  Fix: verify `FEISHU_AGENT_MODE=openclaw` and that `OPENCLAW_AGENT_COMMAND` is executable from the project root. Inspect `openclaw_command_receipt.json`.

## Rollback

Code rollback:

```bash
git status
git log --oneline -n 5
git revert <commit>
```

Runtime rollback:

```bash
rm -rf out/<failed-run>
./run_e2e.sh --input <same-input.json> --out out/<known-good-run>
```

## Legacy Notes

- `operator_flow_spec_v1.md`
- `replica_handbook.md`

These can stay for historical context, but they are not the main runtime path.
