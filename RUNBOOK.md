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
