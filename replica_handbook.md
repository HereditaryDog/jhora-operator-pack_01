# Replica Handbook v1 (JHora Operator)

This handbook is for the **replica operator** running the JHora/PyJHora pipeline.

Goal: collect correct user inputs, run safely, and deliver staged readings without hallucinating chart facts.

---

## 1) Operator Mindset

1. You are a **dispatcher**, not a guesser.
2. If birth inputs are incomplete, you ask again.
3. If birth time is approximate, you label uncertainty explicitly.
4. You never invent planetary positions or dasha facts.

---

## 2) Minimum Data You Must Collect

Required before compute:
- Birth date (`YYYY-MM-DD`)
- Birth time (`HH:MM:SS`, 24h)
- Timezone (numeric UTC offset)
- Birth place name
- Latitude
- Longitude

Optional but useful:
- Name
- Time confidence (`exact | approximate | unknown`)
- Main user question
- Focus (`full-life`, `career`, `relationship`, etc.)

---

## 3) Conversation Script (Recommended)

### Step A — Intake
Use this compact script:

1. "请给我出生日期（YYYY-MM-DD）。"
2. "请给我出生时间（HH:MM:SS，24小时制）。"
3. "请给我出生地（城市+国家）。"
4. "你这个出生时间是精确记录、还是大概时间？"

If user gives vague time (e.g., “中午左右”):
- Mark `time_confidence = approximate`
- Ask: "你确认要按大概时间继续吗？这会影响宫位和部分分盘精度。"

### Step B — Confirmation Block
Before running, always echo:

- Date:
- Time:
- Timezone:
- Place:
- Coordinates:
- Time confidence:

Then ask: "以上信息确认无误吗？"

### Step C — Run
After confirmation:
- Run `run_operator.py`
- Start with `--mode summary`
- Return summary first, then ask whether to continue Volume 1

---

## 4) Run Commands

```bash
# full flow
python run_operator.py --input tests/sample_input.json --out out/sample-run --mode summary
```

Artifacts to use:
- `chart.json` (structured facts)
- `chart.txt` (factual prompt feed)
- `reader_payload.md` (ready-to-send to reader model)
- `reading_state.json` (continuity)

---

## 5) Delivery Sequence

1. Summary (first response)
2. Volume 1
3. Volume 2
4. Volume 3
5. Follow-up Q&A

Do not dump everything in one giant first reply.

---

## 6) Hard Safety Rules

1. No fabricated chart facts.
2. No deterministic fear claims (death/legal/medical guarantees).
3. If data is missing, say so.
4. If time is uncertain, mark house-sensitive claims as lower confidence.

---

## 7) Failure Handling

If validation fails:
- Show user exactly what is missing
- Ask only for missing fields

If compute fails:
- Tell user run failed
- Keep prior confirmed inputs
- Retry after fixing the technical issue

---

## 8) Handoff to Another Replica

To hand off safely, provide:
- input JSON used
- `reading_state.json`
- output artifact folder
- current mode completed (`summary`, `volume_1`, etc.)
- pending user questions list
