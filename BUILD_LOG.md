# Build Log - Pilgrim GEO / AEO Visibility Engine

Live Dashboard: https://pilgrim-geo-engine-ganeshgalbale.streamlit.app

## 1. Architecture Decisions
- Neon Cloud Postgres over SQLite: Local SQLite files reset on ephemeral free-tier deployments like Streamlit Cloud. Neon Postgres gives persistent storage shared across local runs, the deployed dashboard, FastAPI, and GitHub Actions.
- Idempotency and Deduplication: `raw_signals` enforces `UNIQUE(url)` with `ON CONFLICT DO NOTHING`, and `sov_runs` enforces `UNIQUE(run_date, model, brand)` with `ON CONFLICT DO UPDATE`. Re-running the pipeline never duplicates records.
- Hybrid Signal Collection with Fallback: Bright Data handles live Reddit discovery and consumer ChatGPT Search, while Tavily always runs for Practo Consult, Quora, and web-grounded AI answers. Every Bright Data call has a timeout and try/except fallback so an external scraper delay never breaks a run.
- Four-Engine Share of Voice: Tracks `chatgpt-search` (India-localized web search), `tavily-ai-answer` (live search + citations), `claude-haiku-5-5`, and `claude-sonnet-5-5` (standalone parametric memory). Comparing them side by side separates live web visibility from LLM training-data memory.
- Medical Claim Guardrails: Draft generation prompts block clinical claims ("cures hair fall", "treats alopecia", "regrows hair"), stick to cosmetic routine framing ("helps reduce breakage", "supports scalp comfort"), and direct readers to a dermatologist for medical treatments like minoxidil.

## 2. Issues Faced and How They Were Fixed
1. Reddit RSS Feeds (404): Reddit closed public RSS feeds and tightened free API access. Switched initial discovery to Tavily Search API, then added Bright Data's Reddit Posts Scraper when Tavily returned zero dated Reddit results under date filters.
2. Gemini and Groq Free-Tier Rate Limits (429 / 503): Gemini returned `429 RESOURCE_EXHAUSTED` (0 quota on Search Grounding) and `503 UNAVAILABLE`, and Groq hit rate limits mid-loop. Standardized on Anthropic (`claude-haiku-5-5` for clustering/SoV and `claude-sonnet-5-5` for drafting/SoV) with tight token caps.
3. Missing Dates and Off-Topic Forum Results: Broad web queries pulled undated threads and unrelated posts (hair bleach, eyebrows, barber tips). Added strict publish-date parsing (dropping undated posts instead of faking today's date), narrowed Tavily to `practo.com/consult/` and `quora.com`, and added keyword/URL junk filtering.
4. Bright Data Reddit Discovery Timeout: Sending 6 narrow Reddit keywords in one async batch crossed the 180s timeout. Trimmed to 3 focused Indian hair-care keywords and kept the fallback active so runs finish reliably.
5. Clustering Overwrites and Short Group Counts: Earlier clustering allowed the same `post_id` to appear in multiple JSON clusters, causing later updates to empty earlier groups. Added `seen_pids` deduplication and empty-group cleanup to consistently produce 30 clean ranked groups.
6. Local ISP DNS Refusal for Neon Postgres: Local ISP DNS refused the Neon pooler hostname. Resolved by switching Wi-Fi DNS to `8.8.8.8` / `1.1.1.1`.

## 3. Key Findings
- Share of Voice Gap: In live India ChatGPT Search, Pilgrim reaches 40% (4/10 questions), behind Minimalist (50%) and ahead of Mamaearth (20%). On standalone LLMs (Claude Haiku and Sonnet), Pilgrim drops to 10% (1/10) while Minimalist (40%-60%) and Mamaearth (40%-60%) lead. On Tavily AI Answer, Pilgrim sits at 20% (2/10). Pilgrim has decent live-search discoverability, but needs stronger third-party authority and Q&A coverage to build baseline LLM recall.
- Top Shopper Pain Points: Best anti-hairfall shampoo in India, minoxidil 5% vs cosmetic serums, dandruff paired with hair fall, severe hair fall in one's 30s or from B12/D3 deficiency, sulfate-free daily shampoos, and hard-water hair fall.

## Contact
Feel free to contact if you face any issue:
- Email: galbaleganesh@gmail.com
- Phone: 9022337580
