# Build Log - Pilgrim GEO / AEO Visibility Engine

Live Dashboard: https://pilgrim-geo-engine-ganeshgalbale.streamlit.app

## 1. Architecture Decisions
- Neon Cloud Postgres over SQLite: Local SQLite files reset on ephemeral free-tier deployments like Streamlit Cloud. Neon Postgres gives persistent storage shared across local runs, the deployed dashboard, FastAPI, and GitHub Actions.
- Idempotency and Deduplication: `raw_signals` enforces `UNIQUE(url)` with `ON CONFLICT DO NOTHING`, and `sov_runs` enforces `UNIQUE(run_date, model, brand)` with `ON CONFLICT DO UPDATE`. Re-running the pipeline never duplicates records.
- Live Answer Engines vs. No-Search Baselines: Share of Voice tracks four models grouped into two types. `chatgpt-search` (India-localized consumer ChatGPT with web search) and `tavily-ai-answer` measure live web-grounded answer visibility with cited URLs. `claude-haiku-5-5` and `claude-sonnet-5-5` run without web search as a parametric memory baseline. Comparing both separates web-citation visibility from baseline training-data recall.
- Brand Matching and Counting Rule: A brand scores 1 mention on a question if its canonical name or known alias appears at least once in that engine's answer. Matching uses word-boundary regexes and alias rules (`BRAND_ALIASES` in `pipeline.py`) so words like "plump" or "plum oil" do not trigger false hits for Plum, and variants like "Derma Co" or "DermaCo" count for The Derma Co.
- Endpoint Security: Public visitors can browse all three dashboard tabs and read endpoints freely, while `POST /api/run-pipeline` (via `X-API-Key` header) and the Streamlit "Run Pipeline Now" button require `PIPELINE_SECRET` so bots or random visitors cannot trigger paid API calls.
- Medical Claim Guardrails and Linter: Draft generation prompts restrict copy to cosmetic routines and direct readers to dermatologists for clinical treatments like minoxidil. As a second deterministic check, `compliance_check.py` scans `output/content/*.md` for unhedged claims like "cure", "guaranteed", "treats alopecia", or "regrows hair".

## 2. Data Sourcing and Compliance
- Reddit closed public RSS feeds and gated free API access behind manual review. To stay within practical limits for this build, Tavily Search API handles Practo Consult and Quora discovery, while Bright Data's managed Reddit Posts Scraper handles dated Indian Reddit threads (`r/IndianSkincareAddicts`, `r/IndianHaircare`, etc.) and consumer ChatGPT Search.
- Every Bright Data call runs inside a timeout and try/except fallback so the pipeline finishes cleanly with Tavily if Bright Data is unavailable.
- Planned production change: migrate Reddit collection directly to the official Reddit Data API once app credentials are approved, and rely on publisher-permitted search/syndication sources for Q&A coverage.

## 3. Issues Faced and How They Were Fixed
1. Reddit RSS Feeds (404): Switched initial discovery to Tavily Search API, then added Bright Data's Reddit Posts Scraper when Tavily returned zero dated Reddit results under date filters.
2. Gemini and Groq Free-Tier Rate Limits (429 / 503): Gemini returned `429 RESOURCE_EXHAUSTED` (0 quota on Search Grounding) and `503 UNAVAILABLE`, and Groq hit rate limits mid-loop. Standardized on Anthropic (`claude-haiku-5-5` for clustering/SoV and `claude-sonnet-5-5` for drafting/SoV) with tight token caps.
3. Missing Dates and Off-Topic Forum Results: Broad web queries pulled undated threads and unrelated posts (hair bleach, eyebrows, barber tips). Added strict publish-date parsing (dropping undated posts instead of faking today's date), narrowed Tavily to `practo.com/consult/` and `quora.com`, and added keyword/URL junk filtering.
4. Bright Data Reddit Discovery Timeout: Sending 6 narrow Reddit keywords in one async batch crossed the 180s timeout. Trimmed to 3 focused Indian hair-care keywords and kept the fallback active so runs finish reliably.
5. Clustering Overwrites and Short Group Counts: Earlier clustering allowed the same `post_id` to appear in multiple JSON clusters, causing later updates to empty earlier groups. Added `seen_pids` deduplication and empty-group cleanup to consistently produce 30 clean ranked groups.
6. Local ISP DNS Refusal for Neon Postgres: Local ISP DNS refused the Neon pooler hostname. Resolved by switching Wi-Fi DNS to `8.8.8.8` / `1.1.1.1`.

## 4. Key Findings, Limitations, and Cost
- Share of Voice Gap: In live India ChatGPT Search, Pilgrim reaches 40% (4/10 questions), behind Minimalist (50%) and ahead of Mamaearth (20%). On the no-search LLM baselines (Claude Haiku and Sonnet), Pilgrim drops to 10% (1/10) while Minimalist (40%-60%) and Mamaearth (40%-60%) lead. On Tavily AI Answer, Pilgrim sits at 20% (2/10). Pilgrim has decent live-search discoverability, but needs stronger third-party authority and Q&A coverage to build baseline LLM recall.
- Top Shopper Pain Points: Best anti-hairfall shampoo in India, minoxidil 5% vs cosmetic serums, dandruff paired with hair fall, severe hair fall in one's 30s or from B12/D3 deficiency, sulfate-free daily shampoos, and hard-water hair fall.
- Sample-Size Limitation: The current benchmark uses 10 fixed buyer questions run once per engine per run date. Single runs on 10 questions have noticeable variance; the planned next step is expanding to 25-30 fixed questions and averaging across 2-3 runs per engine.
- Estimated Cost Per Run: Roughly $0.02-$0.04 per weekly run in Anthropic API tokens (Haiku clustering/SoV + Sonnet drafting/SoV). Bright Data's free tier (5,000 monthly credits; ~40-50 used per run) and Tavily's free tier (1,000 monthly credits; ~40 used per run) keep current usage near zero outside Anthropic. At standard pay-as-you-go rates without free tiers, a full weekly run would cost roughly $0.15.

## Contact
Feel free to reach out if you face any issue:
- Email: galbaleganesh@gmail.com
