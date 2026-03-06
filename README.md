# JHora Operator Pack (PyJHora Engine)

This pack runs a full local pipeline:
1) Take birth data (date/time/place)
2) Compute structured chart outputs via **PyJHora**
3) Produce a **prompt-ready** text bundle that a “reader” agent can expand into long-form analysis.
4) Track reading state for multi-volume delivery.

## Quick start

```bash
cd jhora-operator-pack
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# Run a quick smoke test
python -m engine.smoke_test

# Generate chart outputs (JSON + prompt text)
python -m engine.compute_chart --input tests/sample_input.json --out out

# Run the full operator flow (validation + compute + state)
python run_operator.py --input tests/sample_input.json --out out/sample-run --mode summary
```

## Core files
- `prompts/reader_prompt.md` — formal reader prompt for long-form interpretation
- `operator_flow_spec_v1.md` — replica-ready operating spec
- `run_operator.py` — control entrypoint for validation + compute + state
- `state/reading_state.template.json` — reading state template
- `replica_handbook.md` — operator dialogue and handoff SOP

## Output artifacts (run_operator)
A successful run writes:
- `chart.json`
- `chart.txt`
- `reader_payload.md` (ready-to-send payload for reader model)
- `reading_state.json`

## Notes
- Engine default is set to match JHora as closely as possible (PyJHora defaults may change across versions).
- PyJHora 4.7.0 has an issue with `TRUE_PUSHYA` sidereal mode + Swiss Ephemeris flags for nodes.
  This pack patches the flags to use **MOSEPH** when TRUE_PUSHYA is used.

