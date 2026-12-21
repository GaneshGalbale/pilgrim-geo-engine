# Pilgrim GEO / AEO Visibility Engine

An automated weekly monitoring and content-generation pipeline for Pilgrim (`discoverpilgrim.com`) in the Indian Hair Fall & Hair Growth category.

Live Dashboard: https://pilgrim-geo-engine-ganeshgalbale.streamlit.app

## What It Does
- Tracks recurring Indian shopper questions about hair fall, thinning, dandruff, and hair growth from Reddit, Practo Consult, and Quora.
- Measures Pilgrim's AI Share of Voice against key D2C competitors (Minimalist, Mamaearth, Plum, The Derma Co, WOW Skin Science) across four engines.
- Generates compliant, non-medical content drafts targeted at the top shopper pain points.

## Architecture
- Database (`db.py`): Neon PostgreSQL with `UNIQUE` constraints and `ON CONFLICT` deduplication so re-runs stay idempotent.
- Signal Collection (`pipeline.py`, `brightdata_client.py`): Hybrid setup using Bright Data's Reddit Posts Scraper for dated Indian Reddit threads (`r/IndianSkincareAddicts`, `r/IndianHaircare`, etc.) alongside Tavily Search API for Practo Consult and Quora. If Bright Data times out or is unavailable, the pipeline logs a warning and finishes cleanly with Tavily.
- AI Share of Voice (`pipeline.py`): Runs 10 fixed buyer questions across `chatgpt-search` (India-targeted consumer ChatGPT with web search via Bright Data), `claude-haiku-5-5`, `claude-sonnet-5-5`, and `tavily-ai-answer` (live web search with cited URLs).
- Clustering & Content Drafts (`pipeline.py`): Claude Haiku 5.5 clusters raw posts into the top 30 recurring questions; Claude Sonnet 5.5 writes 3 cosmetic-focused drafts for the top pain points without making medical claims.
- Backend API (`api.py`): FastAPI service exposing `/health`, `/api/questions`, `/api/sov`, `/api/drafts`, and `POST /api/run-pipeline`.
- Dashboard (`dashboard.py`): Streamlit app with 3 tabs (Top Shopper Questions, AI Share of Voice + Citations, Content Drafts) and a manual pipeline refresh button.
- Scheduler (`.github/workflows/weekly.yml`): GitHub Actions cron job running every Monday at 9:30 AM IST.

## Outputs
- `output/questions.csv` - Top 30 ranked shopper question groups with mention counts, latest post dates, and source URLs.
- `output/share_of_voice.csv` - Brand mention counts per engine and run date.
- `output/content/draft_1.md` to `draft_3.md` - Ready-to-edit drafts mapped to the top 3 shopper questions.

## Quickstart

    python3 -m venv .venv
    source .venv/bin/activate
    pip install -r requirements.txt
    cp .env.example .env
    python3 db.py
    python3 pipeline.py
    streamlit run dashboard.py

Required environment variables: `DATABASE_URL`, `TAVILY_API_KEY`, and `ANTHROPIC_API_KEY`. `BRIGHTDATA_API_KEY` is optional; if omitted or rate-limited, the pipeline automatically falls back to Tavily and Claude.

## Contact
Feel free to contact if you face any issue:
- Email: galbaleganesh@gmail.com
- Phone: 9022337580
