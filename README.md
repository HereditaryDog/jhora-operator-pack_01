# JHora Operator Pack (PyJHora Engine)

This pack runs a full local pipeline:
1) Take birth data (date/time/place)
2) Compute structured chart outputs via **PyJHora**
3) Produce a **prompt-ready** text bundle that a “reader” agent can expand into long-form analysis.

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
```

## Notes
- Engine default is set to match JHora as closely as possible (PyJHora defaults may change across versions).
- PyJHora 4.7.0 has an issue with `TRUE_PUSHYA` sidereal mode + Swiss Ephemeris flags for nodes.
  This pack patches the flags to use **MOSEPH** when TRUE_PUSHYA is used.

