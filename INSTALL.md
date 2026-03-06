# Installation (Replica Mac mini)

## 1) Copy the folder
Copy `jhora-operator-pack/` to the new Mac mini.

## 2) Create venv + install
```bash
cd jhora-operator-pack
python3 -m venv .venv
source .venv/bin/activate
pip install -U pip
pip install -r requirements.txt
```

## 3) Smoke test
```bash
python -m engine.smoke_test
```

## 4) Run chart computation
```bash
python -m engine.compute_chart --input tests/sample_input.json --out out
```

Outputs:
- `out/chart.json` structured data
- `out/chart.txt` prompt-ready factual feed

## Ayanamsa / node-note
If you use `TRUE_PUSHYA`, PyJHora 4.7.0 may error when using SWIEPH for node calculations.
This pack patches `drik.PLANET_FLAGS` to use `MOSEPH` under TRUE_PUSHYA.

