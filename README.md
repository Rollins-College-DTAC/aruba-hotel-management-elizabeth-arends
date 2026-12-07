# Aruba Turnover & Gap Pulse — Data Analytics with AI Final Project

**Case Study:** Elizabeth Arends manages **44 Airbnb vacation rentals** near **Eagle Beach** and **Superfood** in Oranjestad, Aruba (Studios, 1-Bedrooms, Apartments, and Paradise Villa) with cleaners **Jose** and **Miguel**. Same-day turnovers must finish inside the tight 4-hour **11:00 AM check-out → 3:00 PM check-in AST** window. Late turnovers and unspotted guest complaints hurt 4.9★ ratings and force discounted 1–3 night gap fills.

- **GitHub Repository:** https://github.com/Rollins-College-DTAC/aruba-hotel-management-elizabeth-arends
- **Live Streamlit Cloud App:** https://aruba-hotel-management.streamlit.app
- **Requirements Bingo Card:** [BINGO.md](BINGO.md) · [bingo.html](bingo.html)

---

## End-to-End Agentic ETL Pipeline

```mermaid
flowchart LR
  G["1. Generate<br/>Messy Aruba CSV<br/>(every 60s)"] --> E["2. Extract<br/>TinyDB raw + files<br/>(filename logged)"]
  E --> C["3. Clean<br/>Scrub outliers<br/>Haiku tags notes"]
  C --> L["4. Load<br/>SQLite clean.sqlite<br/>(<= 2,000 rows)"]
  L --> A["5. Analyze<br/>Mean · Trend · Z-score"]
  A --> J{"6. Jev (System 1)<br/>p_yes >= 0.90?"}
  J -- "yes (autonomous)" --> X["7. Action<br/>Opus drafts alert<br/>DISPATCH_BACKUP_CREW"]
  J -- "no (human gate)" --> H["7. Action<br/>Opus drafts alert<br/>ESCALATE_TO_HOST"]
  A -- "|z| <= 2.0" --> OK["No action needed"]
  L & A & X & H --> S["Live Streamlit Dashboard<br/>Graphviz · SQL · LaTeX · MoE"]
```

> **Architecture notes**
> - **App-level Mixture of Experts (MoE):** `src/moe_router.py` is an application-level router that dispatches each task to the cheapest fit Claude model (`Haiku` for bulk free-text tagging, `Sonnet` for plain-English stat summaries, `Opus` for high-stakes operational wording) — not an internal model-level MoE.
> - **System 1 vs. System 2:** **Jev** (by TypeSafe AI) handles fast, typed System 1 decisions (`Choice` for routing, `Noul` yes/no with calibrated confidence `p_yes`). **Claude** handles slow System 2 reasoning. When `JEV_API_KEY` is unset (waitlist), `src/jev_client.py` falls back to Claude Haiku with the same JSON contract (uncalibrated confidence) or deterministic dry-run mode when `ANTHROPIC_API_KEY` is also unset.

---

## Live Dashboard Preview

![Aruba Turnover & Gap Pulse Dashboard](docs/dashboard-overview.png)

---

## Step-by-Step Visual Documentation

### Step 1 — Messy Data Generation (`src/generate_fake_data.py`)

```mermaid
flowchart TD
  CSV["airbnb_listings.csv<br/>(44 real Aruba units)"] --> GEN["generate_fake_data.py"]
  GEN --> M1["3 mixed date formats"]
  GEN --> M2["Unit, zone & cleaner casing typos"]
  GEN --> M3["'95 min' strings, blanks & 420–600 min outliers"]
  GEN --> M4["Free-text Aruba guest notes + ~18% crunch spikes"]
  M1 & M2 & M3 & M4 --> OUT["data/incoming/turnovers_YYYYMMDD_HHMMSS.csv"]
```

### Step 2 — File Ingestion & Raw Storage in TinyDB (`src/extract.py`)

```mermaid
flowchart LR
  INC["data/incoming/*.csv"] --> CHK{"Filename already<br/>in TinyDB files?"}
  CHK -- "No" --> RAW["TinyDB raw table<br/>(schema-free raw rows)"]
  RAW --> LOG["TinyDB files table<br/>+ pipeline_runs.filename"]
  LOG --> MOV["Move to data/processed/<br/>(keep last 50 files)"]
  CHK -- "Yes" --> SKIP["Skip duplicate"]
```

### Step 3 — Cleaning & Haiku Free-Text Tagging (`src/transform.py`)

```mermaid
flowchart LR
  TDB["TinyDB _cleaned == False"] --> NORM["Normalize dates,<br/>units, zones, cleaners"]
  NORM --> SCRUB["Scrub outliers<br/>(>240m or <20m -> NaN)<br/>before median fill"]
  SCRUB --> DEDUP["Drop invalid ts<br/>& duplicates"]
  DEDUP --> HAIKU["System 2: Claude Haiku<br/>tag sentiment + Aruba topic"]
  HAIKU --> DF["Clean DataFrame"]
```

### Step 4 — Typed SQLite Load (`src/load.py`, `src/runlog.py`)

```mermaid
erDiagram
  records {
    TEXT ts
    TEXT unit
    TEXT zone
    TEXT cleaner
    REAL turnover_min
    REAL nightly_rate
    TEXT guest_note
    TEXT sentiment
    TEXT topic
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

Batches are ordered by load order (`ORDER BY MIN(rowid)`), never by minute-truncated `ts`, so the z-score always evaluates the true latest batch:

1. **Method 1 — Descriptive:** batch mean $\bar{x}$, sample standard deviation $s$, and median $\tilde{x}$.
2. **Method 2 — Trend:** ordinary least-squares slope $\beta_1$ across load-ordered batches (`np.polyfit`).
3. **Method 3 — Anomaly:** z-score $z = (x_{\text{latest}} - \bar{x}_{\text{hist}}) / s_{\text{hist}}$ of the latest batch vs. prior history.

Every metric, SQL query, and LaTeX formula is stored in `stats` and displayed directly in Streamlit.

### Step 6 — System 1 (Jev) Decisions & System 2 (Claude MoE) Actions (`src/jev_client.py`, `src/moe_router.py`, `src/actions.py`)

```mermaid
flowchart LR
  Z["|z_latest| > 2.0"] --> CAND["Candidate action:<br/>DISPATCH_BACKUP_CREW<br/>or OFFER_EARLY_CHECKIN_GAP_PROMO"]
  CAND --> JEV["Jev System 1 (Noul)<br/>returns calibrated p_yes"]
  JEV -- "p_yes >= 0.90" --> AUTO["Autonomous Action"]
  JEV -- "p_yes < 0.90" --> ESC["ESCALATE_TO_HOST<br/>(Elizabeth Arends)"]
  AUTO & ESC --> OPUS["System 2: Claude Opus<br/>drafts 2-line WhatsApp alert"]
  OPUS --> ACT["Insert into actions table<br/>+ Coral alert banner"]
```

### Step 7 — Automation & Cloud Hosting (`.github/workflows/etl.yml`, `docs/ROUTINE.md`, `app/streamlit_app.py`)

- **GitHub Actions (`.github/workflows/etl.yml`):** fires every 5 minutes (`*/5 * * * *`) and runs `python -m src.agent --iterations 5 --interval 60`, then updates `BINGO.md` / `bingo.html` and commits `db/clean.sqlite` back to the repo.
- **Streamlit Community Cloud:** runs `app/streamlit_app.py` (with `packages.txt` installing `graphviz`) and refreshes `db/clean.sqlite` from `raw.githubusercontent.com` via the `DB_URL` secret every 60 seconds (`@st.fragment(run_every=60)`).
- **Claude Routine:** documented in [docs/ROUTINE.md](docs/ROUTINE.md) to deliver a daily 07:00 AST summary PR.
- **30-Second Video:** Claude Motion storyboard ready in [video/CLAUDE_MOTION_PROMPT.md](video/CLAUDE_MOTION_PROMPT.md) (export to `video/overview.mp4`).

---

## Quick Start

```bash
# 1. Create virtual environment and install dependencies
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # optional: add ANTHROPIC_API_KEY and JEV_API_KEY (works in dry-run without keys)

# 2. Run the agentic ETL pipeline
python -m src.agent --iterations 5 --interval 60   # or --iterations 1 --spike to force an anomaly

# 3. Launch the live Streamlit analytics dashboard
streamlit run app/streamlit_app.py

# 4. Run the requirements Bingo Card checker
python scripts/bingo_check.py .

# 5. (Bonus) Original Rental Manager calendar/cleaner web app still works standalone:
python3 app.py         # http://localhost:8000
python3 -m unittest -v # 23 unit tests
```
