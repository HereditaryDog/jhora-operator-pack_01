# Runbook

## Install

```bash
cd /Users/tastemaker/deploy/jhora/jhora-operator-pack
python3 -m venv .venv
source .venv/bin/activate
pip install -U pip
pip install -r requirements.txt
```

Optional legacy GUI notes only:

```bash
pip install -r requirements-legacy-gui.txt
```

## Environment

Canonical reader env vars:

- `READER_BASE_URL`
- `READER_API_KEY`
- `READER_MODEL`
- `READER_BEARER_TOKEN`
- `READER_TOKEN_FILE`
- `READER_TOKEN_COMMAND`
- `READER_TOKEN_JSON_PATH`

Compatible aliases:

- `OPENAI_BASE_URL`
- `OPENAI_API_KEY`
- `OPENAI_MODEL`
- `OPENAI_BEARER_TOKEN`
- `OPENAI_TOKEN_FILE`
- `OPENAI_TOKEN_COMMAND`
- `OPENAI_TOKEN_JSON_PATH`

Operational vars:

- `READER_FALLBACK_MODELS`
- `READER_MAX_TOKENS`
- `READER_TEMPERATURE`
- `READER_TIMEOUT`
- `READER_RETRIES`
- `READER_BACKOFF`
- `PROJECT_ROOT`
- `OPENCLAW_WORKSPACE`
- `PYTHON_BIN`

`pipeline_runner.py` also auto-loads `.env.local` from the project root when present.

Built-in token-command helper:

```bash
python3 tools/print_codex_access_token.py
```

## Single Command

```bash
./run_e2e.sh --input tests/li_jingran_19991117_043000.json --out out/li_jingran_e2e --model gpt-5
```

Gemini-compatible path:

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

This command:

1. runs compute
2. runs reader
3. writes `pipeline_receipt.json`
4. writes `e2e_acceptance_report.md` when reader mode is `all`
5. updates `reading_state.json` as each reader mode completes

## Validation Commands

```bash
./.venv/bin/python -m engine.smoke_test
./.venv/bin/pytest tests/test_compute_smoke.py tests/test_reader_smoke.py
```

## Feishu Setup

Reference files:

- `FEISHU_REAL_CREDENTIALS_CHECKLIST.md`
- `FEISHU_REAL_UAT.md`
- `scripts/run_feishu_real.sh`

1. Copy `.env.example` to `.env.local`.
2. Fill `FEISHU_APP_ID`, `FEISHU_APP_SECRET`, `FEISHU_VERIFY_TOKEN`.
3. Keep `FEISHU_DRY_RUN_SENDER=true` until you are ready for real outbound delivery.
4. Set `FEISHU_WEBHOOK_HOST`, `FEISHU_WEBHOOK_PORT`, `FEISHU_WEBHOOK_PATH`.
5. Set reader env vars for the model provider used by the bot.
6. Set `FEISHU_AGENT_MODE=openclaw`.
7. Set `OPENCLAW_AGENT_COMMAND` to the target-machine local OpenClaw agent entrypoint.
8. In Feishu developer console:
   - enable bot capability
   - enable event subscription
   - add the message receive event
   - set the callback URL to `http://<host>:<port><path>`
   - grant send-message permission
   - ensure the bot is visible in the target chat/group

## Feishu Selfcheck

```bash
python3 feishu_selfcheck.py --env-file .env.example --work-root out/feishu_selfcheck_ready
```

This writes:

- `out/feishu_selfcheck_ready/selfcheck.json`
- `out/feishu_real/requests/<request_id>/request_context.json`
- `out/feishu_real/requests/<request_id>/delivery_history/...`
- `out/feishu_real/requests/<request_id>/sender_receipt.json`

## Feishu Webhook Dry-Run

Start the server:

```bash
python3 feishu_webhook_server.py \
  --env-file .env.example \
  --work-root out/feishu_webhook_ready \
  --dry-run-sender \
  --run-openclaw-agent
```

Run URL verification:

```bash
curl -sS -X POST http://127.0.0.1:8787/feishu/webhook \
  -H 'Content-Type: application/json' \
  -d '{"type":"url_verification","challenge":"ready-for-creds"}'
```

Run a private-message callback:

```bash
curl -sS -X POST http://127.0.0.1:8787/feishu/webhook \
  -H 'Content-Type: application/json' \
  --data @tests/fixtures/feishu_private_complete_event.json
```

Expected artifacts:

- `out/feishu_webhook_ready/webhook_events/<event_id>.json`
- `out/feishu_webhook_ready/requests/<request_id>/request_context.json`
- `out/feishu_webhook_ready/requests/<request_id>/delivery_receipt.json`
- `out/feishu_webhook_ready/requests/<request_id>/sender_receipt.json`
- `out/feishu_webhook_ready/requests/<request_id>/report_user_visible.md`

## Feishu Real Mode

Once credentials and permissions are ready:

```bash
./scripts/run_feishu_real.sh
```

For live pipeline execution instead of mock report:

```bash
python3 feishu_webhook_server.py --env-file .env.local --run-live-pipeline
```

The target default path is:

```text
Feishu webhook -> request parser -> local OpenClaw agent command -> report_user_visible.md -> Feishu sender
```

## Common Errors And Fixes

- `Missing reader configuration`
  Add `READER_*` or `OPENAI_*` values to your shell or `.env.local`.

- `INPUT_VALIDATION_FAILED`
  Fix the missing structured fields in the input JSON and rerun.

- Reader probe returns `404`
  This is often expected on the first probe. The runner will continue to the next supported endpoint.

- Gemini-compatible provider says `Missing or invalid Authorization header`
  Use `--api-key` or `READER_API_KEY`. The runner maps API-key auth to bearer-token style requests for OpenAI-compatible gateways.

- `gpt-5.2` or `gpt-5.4` stalls on a compatible gateway
  Override with `--model gpt-5`, or export `READER_FALLBACK_MODELS=gpt-5,gpt-5.1`.

- OAuth token seems updated but the old key is still being used
  `.env.local` now takes precedence over inherited shell env vars.

- OAuth token is accepted but the request still fails
  This usually means missing scopes or provider-side quota. Check `pipeline_receipt.json` for the exact upstream error.

- `outside Moshier planet range`
  Keep the runtime patch active. The compute path already applies it when needed.

- Missing `pipeline_receipt.json`
  Run through `./run_e2e.sh` or `python pipeline_runner.py`, not a manual multi-step sequence.

- Feishu selfcheck says `missing_required_for_real`
  Fill `FEISHU_APP_ID` and `FEISHU_APP_SECRET`. Local dry-run can still proceed with `FEISHU_DRY_RUN_SENDER=true`.

- Webhook callback reaches the server but no message is sent
  Inspect `sender_receipt.json` and `delivery_receipt.json`. If sender mode is `dry_run`, switch `FEISHU_DRY_RUN_SENDER=false` only after credentials and permissions are ready.

- Group callback is ignored
  Confirm the bot was `@` mentioned, or temporarily disable `FEISHU_REQUIRE_GROUP_MENTION` only for controlled debugging.

- URL verification fails in Feishu console
  Make sure the Feishu console callback path exactly equals `FEISHU_WEBHOOK_PATH` and that the callback host/port is reachable from Feishu.

- OpenClaw handoff fails
  Check `OPENCLAW_AGENT_COMMAND`, `openclaw_command_receipt.json`, and `report_user_visible.md`. The Feishu layer is only responsible for ingress, handoff, and delivery.

## Rollback

Code rollback:

```bash
git revert <commit>
```

Artifact rollback:

```bash
rm -rf out/<bad-run>
./run_e2e.sh --input <same-input.json> --out out/<replacement-run>
```

Dependency rollback:

```bash
source .venv/bin/activate
pip install -r requirements.txt
```

## Primary Runtime Path

- `pipeline_runner.py`
- `run_e2e.sh`
- `run_operator.py`
- `reader_runner.py`

Legacy notes such as `operator_flow_spec_v1.md` and `replica_handbook.md` are allowed to remain, but they are not runtime dependencies.
