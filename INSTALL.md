# Install Notes

Use [README.md](/Users/tastemaker/deploy/jhora/jhora-operator-pack/README.md) for the shortest path and [RUNBOOK.md](/Users/tastemaker/deploy/jhora/jhora-operator-pack/RUNBOOK.md) for operations.

Main install:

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
