# Pilgrim GEO / AEO Visibility Engine

An automated weekly monitoring and content-generation system for **Pilgrim** (`discoverpilgrim.com`) in the Indian **Hair Fall & Hair Growth** category.

## Architecture
- **Database:** Neon PostgreSQL (`db.py`) with `UNIQUE` constraints and `ON CONFLICT` deduplication.
- **Data Pipeline:** Python (`pipeline.py`) using **Tavily Search API** (official API, no scraping) for forum signal collection + live-web AI answers, and **Claude Haiku 5.5** (`anthropic`) for clustering, standalone LLM Share of Voice, and compliant content drafting.
- **Backend API:** FastAPI (`api.py`) exposing `/health`, `/api/questions`, `/api/sov`, `/api/drafts`, and `POST /api/run-pipeline`.
- **Dashboard:** Streamlit (`dashboard.py`) with 3 tabs (Top Shopper Questions, AI Share of Voice + Citations, Content Drafts) and a manual refresh trigger.
- **Scheduler:** GitHub Actions (`.github/workflows/weekly.yml`) running weekly every Monday at 9:30 AM IST.

## Quickstart
    python3 -m venv .venv && source .venv/bin/activate
    pip install -r requirements.txt
    # Set DATABASE_URL, TAVILY_API_KEY, and ANTHROPIC_API_KEY in .env
    python3 db.py
    python3 pipeline.py
    streamlit run dashboard.py
