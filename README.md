# Aruba Stays · Cleaners, Gap Pricing & Revenue — Data Analytics with AI Final Project

**Case Study:** Elizabeth Arends manages **44 Airbnb vacation rentals** near **Eagle Beach** and **Superfood** in Oranjestad, Aruba (Studios, 1-Bedrooms, Apartments, and Paradise Villa). Reservation data arrives **directly from Airbnb** via iCal calendar export feeds (`.ics`). Because Airbnb's iCal export only provides dates and confirmation URLs (no prices, no cleaner routing, no gap pricing), the host faces **three core operational problems**:

1. **Cleaner assignment:** fairly assigning every check-in/check-out job to one of the two cleaners (**Jose** or **Miguel**) without overloading either person on busy days.
2. **1–3 night gap pricing:** spotting short 1–3 night empty stretches between bookings and calculating discounted fill rates (**−25% for 1 night, −20% for 2 nights, −15% for 3 nights**).
3. **Revenue figures:** estimating monthly **Revenue, ADR, and RevPAR** from Airbnb iCal stays (which omit prices) using each unit's base rate (`base_rate × nights`) until confirmed totals are entered.

- **GitHub Repository:** https://github.com/Rollins-College-DTAC/aruba-hotel-management-elizabeth-arends
- **Live Streamlit Cloud App:** https://aruba-hotel-management.streamlit.app
- **Requirements Bingo Card:** [BINGO.md](BINGO.md) · [bingo.html](bingo.html)

---

## End-to-End Agentic ETL Pipeline

```mermaid
flowchart LR
  G["1. Airbnb iCal<br/>Feed Pull (.ics)<br/>(44 Eagle Beach units)"] --> E["2. Extract<br/>TinyDB raw + files<br/>(filename logged)"]
  E --> C["3. Solve 3 Jobs<br/>Assign Jose/Miguel<br/>Price 1-3n Gaps<br/>Estimate Revenue + Haiku"]
  C --> L["4. Load<br/>SQLite clean.sqlite<br/>(<= 2,000 rows)"]
  L --> A["5. Analyze<br/>Mean · Trend · Z-score<br/>(1-3n Gap Value $)"]
  A --> J{"6. Jev (System 1)<br/>p_yes >= 0.90?"}
  J -- "yes (autonomous)" --> X["7. Action<br/>Opus drafts alert<br/>PUBLISH_GAP_DISCOUNTS"]
  J -- "no (human gate)" --> H["7. Action<br/>Opus drafts alert<br/>ESCALATE_TO_HOST"]
  A -- "|z| <= 2.0" --> OK["Within ±2σ baseline"]
  L & A & X & H --> S["Live Streamlit Dashboard<br/>Graphviz · SQL · LaTeX · MoE"]
```

> **Architecture notes**
> - **Direct Airbnb data:** Data comes straight from Airbnb iCal export feeds (`PRODID:-//Airbnb Inc//Hosting Calendar 1.0//EN`) and the 44 real listings in `airbnb_listings.csv` — not artificial messy CSVs.
> - **App-level Mixture of Experts (MoE):** `src/moe_router.py` routes each task to the best-fit Claude model (`Haiku` extracts listing amenity focus, `Sonnet` writes 3-sentence portfolio summaries, `Opus` drafts operational host alerts) — not an internal model-level MoE.
> - **System 1 vs. System 2:** **Jev** (by TypeSafe AI) handles fast, typed System 1 decisions (`Choice` for expert routing, `Noul` yes/no with calibrated `p_yes`). **Claude** handles slow System 2 reasoning. When `JEV_API_KEY` is unset (waitlist), `src/jev_client.py` falls back to Claude Haiku with the same JSON contract (uncalibrated confidence) or dry-run mode when `ANTHROPIC_API_KEY` is also unset.

---

## Live Dashboard Preview

![Aruba Stays Dashboard](docs/dashboard-overview.png)

---

## Step-by-Step Visual Documentation

### Step 1 — Airbnb iCal Feed Pull (`src/generate_fake_data.py`)

```mermaid
flowchart TD
  CSV["airbnb_listings.csv<br/>(44 real Aruba listings)"] --> ICS["generate_fake_data.py<br/>(Airbnb RFC 5545 .ics export)"]
  ICS --> E1["SUMMARY:Reserved + folded DESCRIPTION URL (HM...)"]
  ICS --> E2["SUMMARY:Airbnb (Not available) owner blocks"]
  ICS --> E3["Adjacent 1-3 night gaps between stays"]
  E1 & E2 & E3 --> OUT["data/incoming/airbnb_ical_YYYYMMDD_HHMMSS.ics"]
```

### Step 2 — Raw iCal Extraction into TinyDB (`src/extract.py`)

```mermaid
flowchart LR
  INC["data/incoming/*.ics"] --> CHK{"Filename already<br/>in TinyDB files?"}
  CHK -- "No" --> RAW["TinyDB raw table<br/>(unfolded VEVENT dicts)"]
  RAW --> LOG["TinyDB files table<br/>+ pipeline_runs.filename"]
  LOG --> MOV["Move to data/processed/<br/>(keep last 50 feeds)"]
  CHK -- "Yes" --> SKIP["Skip duplicate"]
```

### Step 3 — Cleaner Assignment, Gap Pricing & Revenue (`src/transform.py`)

```mermaid
flowchart LR
  TDB["TinyDB _cleaned == False"] --> FLT["Filter Airbnb owner blocks<br/>('Not available') & dedupe UID"]
  FLT --> P1["Problem 1: Assign Jose or Miguel<br/>(fewest daily jobs, then batch load)"]
  FLT --> P2["Problem 2: Price 1-3n gaps<br/>(-25% / -20% / -15% off base_rate)"]
  FLT --> P3["Problem 3: Estimate Revenue<br/>(base_rate × nights)"]
  P1 & P2 & P3 --> HAIKU["System 2: Claude Haiku<br/>tag amenity_focus from Airbnb title"]
  HAIKU --> DF["Typed DataFrame"]
```

### Step 4 — Typed SQLite Load (`src/load.py`, `src/runlog.py`)

```mermaid
erDiagram
  records {
    TEXT ts
    TEXT listing_id
    TEXT unit
    TEXT unit_type
    TEXT zone
    TEXT cleaner
    TEXT reservation_code
    TEXT check_in
    TEXT check_out
    INT nights
    REAL base_rate
    REAL est_revenue
    INT gap_nights
    REAL gap_discount
    REAL gap_suggested_rate
    REAL gap_value_usd
    TEXT amenity_focus
    TEXT source_file
    TEXT run_id
  }
  pipeline_runs {
    TEXT run_id
    TEXT step
    TEXT status
    TEXT filename
    TEXT sql
    TEXT finished_at
  }
  stats {
    TEXT ts
    TEXT run_id
    TEXT method
    REAL value
    TEXT formula
  }
  actions {
    TEXT ts
    TEXT run_id
    TEXT metric
    REAL z
    REAL jev_p_yes
    TEXT action
    TEXT message
  }
  model_calls {
    TEXT ts
    TEXT run_id
    TEXT task
    TEXT model
    TEXT system_tier
    INT input_tokens
    INT output_tokens
    REAL latency_s
    INT dry_run
  }
```

### Step 5 — Three Statistical Methods (`src/analytics.py`)

Batches are ordered by load order (`ORDER BY MIN(rowid)`), never by minute-truncated `ts`:

1. **Method 1 — Descriptive:** mean 1–3n gap value $\bar{x}$, sample std dev $s$, and median $\tilde{x}$.
2. **Method 2 — Trend:** OLS slope $\beta_1$ across load-ordered Airbnb sync batches (`np.polyfit`).
3. **Method 3 — Anomaly:** z-score $z = (x_{\text{latest}} - \bar{x}_{\text{hist}}) / s_{\text{hist}}$.

### Step 6 — System 1 (Jev) Decisions & System 2 (Claude MoE) Actions (`src/jev_client.py`, `src/actions.py`)

```mermaid
flowchart LR
  Z["|z_latest| > 2.0"] --> CAND["Candidate:<br/>PUBLISH_GAP_DISCOUNTS (gap surge)<br/>or REBALANCE_CREW_AND_AUDIT_RATES"]
  CAND --> JEV["Jev System 1 (Noul)<br/>calibrated p_yes"]
  JEV -- "p_yes >= 0.90" --> AUTO["Autonomous Action"]
  JEV -- "p_yes < 0.90" --> ESC["ESCALATE_TO_HOST<br/>(Elizabeth Arends)"]
  AUTO & ESC --> OPUS["System 2: Claude Opus<br/>drafts 2-line host & crew alert"]
  OPUS --> ACT["Insert into actions table<br/>+ Coral alert banner"]
```

### Step 7 — Automation & Cloud Hosting

- **GitHub Actions (`.github/workflows/etl.yml`):** fires every 5 minutes (`*/5 * * * *`) running `python -m src.agent --iterations 5 --interval 60`, updates `BINGO.md` / `bingo.html`, and commits `db/clean.sqlite`.
- **Streamlit Community Cloud:** runs `app/streamlit_app.py` (with `packages.txt` installing `graphviz`) and pulls `db/clean.sqlite` via `DB_URL` every 60 seconds (`@st.fragment(run_every=60)`).
- **Claude Routine:** documented in [docs/ROUTINE.md](docs/ROUTINE.md) for daily 07:00 AST portfolio briefs.
- **30-Second Video:** Claude Motion storyboard in [video/CLAUDE_MOTION_PROMPT.md](video/CLAUDE_MOTION_PROMPT.md).

---

## Quick Start

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env

python -m src.agent --iterations 5 --interval 60   # run Airbnb iCal ETL loop
streamlit run app/streamlit_app.py                 # live analytics dashboard
python scripts/bingo_check.py .                    # verify requirements bingo card

# Original Aruba Stays calendar/cleaner web app:
python3 app.py                                     # http://localhost:8000
python3 -m unittest -v                             # 23 unit tests
```
