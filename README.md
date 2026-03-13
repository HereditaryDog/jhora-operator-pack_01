# JHora Operator Pack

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
