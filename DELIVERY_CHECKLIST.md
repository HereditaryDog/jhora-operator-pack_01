# Delivery Checklist

## Entry Scripts

- `./run_e2e.sh`
- `./run_chart.sh`
- `python3 pipeline_runner.py`
- `python3 run_operator.py`
- `python3 reader_runner.py`

## Cold-Start Install

```bash
cd /Users/tastemaker/deploy/jhora/jhora-operator-pack
python3 -m venv .venv
source .venv/bin/activate
pip install -U pip
pip install -r requirements.txt
```

## Minimal Environment

Gemini-compatible run:

```bash
export GEMINI_API_KEY="..."
```

Optional aliases if using env-driven reader config instead of CLI flags:

```bash
export OPENAI_BASE_URL="https://generativelanguage.googleapis.com/v1beta/openai"
export OPENAI_API_KEY="$GEMINI_API_KEY"
export OPENAI_MODEL="gemini-3-flash-preview"
```

## One-Command E2E

```bash
./run_e2e.sh \
  --input tests/li_jingran_19991117_043000.json \
  --out out/li_jingran_quality_gate_rerun_v2 \
  --reader-mode all \
  --base-url https://generativelanguage.googleapis.com/v1beta/openai \
  --api-key "$GEMINI_API_KEY" \
  --model gemini-3-flash-preview \
  --max-tokens 1200
```

## Validation Commands

```bash
./.venv/bin/python -m engine.smoke_test
./.venv/bin/pytest -q tests/test_compute_smoke.py tests/test_reader_smoke.py tests/test_quality_gate.py
python3 quality_gate.py \
  --out out/li_jingran_quality_gate_rerun_v2 \
  --readings out/li_jingran_quality_gate_rerun_v2/reading \
  --write-report out/li_jingran_quality_gate_rerun_v2/e2e_acceptance_report.md
```

## Preserved Sample Output

- Source run: `out/li_jingran_quality_gate_rerun_v2`
- Archived copy: `out/archive/v1.0-e2e-pass/li_jingran_quality_gate_rerun_v2`

## Output Directory Structure

```text
out/<run-name>/
  chart.json
  chart.txt
  reader_payload.md
  reading_state.json
  pipeline_receipt.json
  e2e_acceptance_report.md
  reading/
    reading_summary.md
    reading_summary.meta.json
    reading_volume_1.md
    reading_volume_1.meta.json
    reading_volume_2.md
    reading_volume_2.meta.json
    reading_volume_3.md
    reading_volume_3.meta.json
    reading_follow_up.md
    reading_follow_up.meta.json
```

## Rollback Targets

- Commit rollback: `git revert <release-commit>`
- Tag reference: `v1.0-e2e-pass`
- Archived sample output: `out/archive/v1.0-e2e-pass/li_jingran_quality_gate_rerun_v2`
