# Operator Flow Spec v1 (Replica-Ready)

## Decision Locked for v1
Version 1 uses **PyJHora as the computation engine**.

That means:
- JHora desktop parity is a target, not the runtime dependency
- the replica does **not** need GUI automation to deliver the MVP
- the operator flow is text-first, local, and reproducible

GUI-driven JHora automation is explicitly a phase-2 track.

---

## Goal
Make a replica behave like a stable human astrology operator:
1. collect birth data
2. validate what is missing
3. compute chart facts locally
4. generate a factual prompt bundle
5. hand the bundle to a reader model
6. deliver reading in staged volumes

---

## System Components

### 1) Operator
The conversational front end.
Responsible for:
- asking for required birth data
- detecting ambiguity
- confirming assumptions before computation
- choosing reading mode
- deciding whether output can proceed

### 2) Compute Engine
Current engine: **PyJHora 4.7.0**
Responsible for:
- natal chart computation
- divisional chart computation
- Vimshottari dasha output
- shadbala output when available
- emitting `chart.json` and `chart.txt`

### 3) Reader
LLM or internal prompt consumer.
Responsible for:
- converting chart facts into long-form reading
- never fabricating positions
- handling summary / volume_1 / volume_2 / volume_3 / follow_up modes

### 4) State Tracker
Responsible for:
- remembering what has been confirmed
- tracking current reading volume
- carrying user questions forward
- recording warnings such as uncertain birth time

---

## Input Contract

### Required to Start Computation
These fields are required before the operator may run the engine:
1. `birth.date` — format `YYYY-MM-DD`
2. `birth.time` — format `HH:MM:SS` in 24-hour time
3. `birth.timezone` — numeric UTC offset for computation input
4. `birth.location.name`
5. `birth.location.lat`
6. `birth.location.lon`

### Optional But Useful
1. `name`
2. `birth.location.alt_m`
3. `meta.time_confidence` — `exact | approximate | unknown`
4. `meta.source` — hospital record / family memory / approximate / unknown
5. `operator.focus`
6. `operator.user_question`
7. `settings.ayanamsa_mode`
8. `settings.use_true_nodes`
9. `settings.include_western_planets`

---

## Human Collection Rules

### Ask in This Order
1. Name (optional)
2. Birth date
3. Birth time
4. Birth place
5. Time confidence

### Follow-Up Rules
If date missing → must ask again
If time missing → must ask again
If place missing → must ask again
If timezone cannot be derived from supplied structured location → must ask again or operator must set it manually
If user says “around noon / afternoon / before sunrise / late night” → do **not** run immediately as exact data

### Ambiguous Time Policy
If user gives vague time:
- mark `meta.time_confidence = approximate`
- ask for best narrower estimate
- explain that ascendant, houses, and divisional accuracy may shift
- only proceed if user confirms they want an approximate reading

### Place Policy
Preferred operator behavior:
- accept city + country from the user
- convert to lat/lon/timezone before compute
- if multiple candidate locations exist, ask user to disambiguate

For v1, the compute runner expects structured location data already resolved.
That means geocoding can exist outside the engine or be added later.

---

## When Running Is Allowed
The operator may run computation only if all of the following are true:
1. date is valid
2. time is valid `HH:MM:SS`
3. timezone is numeric
4. location has name + lat + lon
5. user has confirmed approximation if time confidence is not exact

If any of these fail, keep asking questions.
Do not “just guess” hidden chart facts.

---

## Default Settings for v1
Unless explicitly overridden:
- `ayanamsa_mode = LAHIRI`
- `use_true_nodes = true`
- `include_western_planets = false`

Known compatibility note:
- if `ayanamsa_mode = TRUE_PUSHYA`, runtime patching may switch node-related flags to MOSEPH for stability

---

## Output Contract

### Compute Output
Each run produces:
1. `chart.json` — structured machine-readable facts
2. `chart.txt` — factual prompt feed for reader use
3. `reading_state.json` — operator state for the reading session

### First Reply to User
Default first reply after compute should be:
- `summary`
- not the full mega-reading immediately

Reason:
- gives the user an interpretable first result
- reduces risk of giant unreadable wall of text
- creates a natural multi-volume flow

### Recommended Delivery Sequence
1. Summary
2. Volume 1 — personality / life architecture
3. Volume 2 — relationship / work / money / public role
4. Volume 3 — timing / dasha / remedies / next chapter
5. Follow-up replies for user questions

---

## Length Targets
1. `summary` → 800-1500 words
2. `volume_1` → 1800-3500 words
3. `volume_2` → 1800-3500 words
4. `volume_3` → 1800-3500 words
5. `follow_up` → 500-1500 words by default

---

## State File Contract
Minimum fields:
- `reading_id`
- `created_at`
- `input_hash`
- `status`
- `time_confidence`
- `current_mode`
- `completed_modes`
- `user_questions`
- `assumptions`
- `warnings`
- `artifacts.chart_json`
- `artifacts.chart_txt`

Purpose:
- allow replica continuity
- allow next volume generation without losing context
- make handoff safe if session resets

---

## Error Handling Policy

### Validation Errors
Examples:
- bad date format
- bad time format
- missing coordinates
- missing timezone

Behavior:
- do not run compute
- return a plain-language message telling the operator exactly what is missing

### Compute Errors
Examples:
- PyJHora exception
- dependency import failure
- ayanamsa compatibility issue

Behavior:
- record the error in state
- tell the operator the run failed
- preserve the input for retry
- do not silently output a reading from partial facts

---

## Replica SOP

### Before Running
1. confirm user identity fields if needed
2. collect birth data
3. repeat back the birth data in one compact confirmation block
4. state whether the time is exact or approximate
5. ask for final confirmation if approximation exists

### After Running
1. deliver summary first
2. ask whether to continue to Volume 1
3. carry user questions into later volumes
4. remind user if uncertain birth time weakens house-sensitive analysis

---

## Scope Boundary

### Included in v1
- local chart computation
- clean input contract
- prompt-ready output
- multi-volume reading structure
- state tracking
- one-command runner

### Not Included in v1
- driving JHora GUI
- scraping JHora right panel directly
- OCR or screenshot parsing
- exact 1:1 GUI parity guarantees
- automatic geocoding from raw place strings inside core engine

---

## Hard Truth
The bottleneck is not chart math.
The bottleneck is operator discipline.

If the replica cannot collect, validate, confirm, and stage output like a reliable human operator, the system will feel broken even when the math is correct.

That is why v1 prioritizes:
- clear input rules
- clear run rules
- clear output sequencing
- clear state

Over fancy GUI automation.