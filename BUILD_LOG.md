# Build Log — Pilgrim GEO / AEO Visibility Engine

## 1. Architecture Decisions
- **Neon Cloud Postgres over SQLite:** Local SQLite files are wiped on ephemeral free-tier deployments (Streamlit Cloud / Render). Neon Postgres provides persistent storage shared across local dev, the deployed dashboard, FastAPI backend, and GitHub Actions cron job.
- **Idempotency & Deduplication:** `raw_signals` enforces `UNIQUE(url)` with `ON CONFLICT DO NOTHING`. `sov_runs` enforces `UNIQUE(run_date, model, brand)` with `ON CONFLICT DO UPDATE`. Re-running the pipeline never creates duplicate rows.
- **Two-Model Share of Voice:** Compares **Claude Haiku 5.5** (isolated parametric memory, zero context bleed) against **Tavily AI Answer** (live web search + cited URLs). This separates training-data gaps from live-web citation gaps.
- **Medical Claim Guardrails:** Content draft prompts explicitly forbid medical claims ("cures hair fall", "treats alopecia", "regrows hair") and enforce cosmetic phrasing ("helps reduce breakage", "supports scalp health").

## 2. What Did Not Work & How It Was Fixed
1. **Reddit Public RSS Feeds (404):** Reddit shut down public RSS feeds and restricted free API access. **Fix:** Switched signal collection to Tavily official Search API with `include_domains=["reddit.com", "quora.com"]`.
2. **Gemini & Groq Free-Tier Rate Limits (429 / 503):** Gemini returned `429 RESOURCE_EXHAUSTED` (0 quota on Search Grounding) and `503 UNAVAILABLE`; Groq hit `429 Too Many Requests` mid-loop. **Fix:** Standardized on `claude-haiku-5-5` with `thinking={"type": "disabled"}` and tight `max_tokens` caps (<$0.003 per full run) + `tavily-ai-answer` for live web citations.
3. **Weak Initial Clustering (`mentions = 1`):** Mapping posts one-by-one produced near-duplicate questions and off-topic URLs. **Fix:** Restricted Tavily to `reddit.com` and `quora.com`, and flipped the Claude clustering schema to `[{"question": "...", "post_ids": [...]}]`, producing clean ranked themes (e.g., rosemary oil: 9 mentions, hair growth serums: 7 mentions).
4. **ISP DNS Refusal for Neon Postgres:** Local ISP DNS refused the Neon pooler hostname. **Fix:** Switched Wi-Fi DNS to `8.8.8.8` / `1.1.1.1`.

## 3. Key Findings (Initial Run)
- **Share of Voice:** Minimalist (30%–50%) and Mamaearth (30%) lead AI recommendations across both models, while Pilgrim appears in 10% (Claude) to 20% (Tavily live search) of answers.
- **Top Shopper Pain Points:** Rosemary oil efficacy, Redensyl/hair growth serum comparisons, onion oil brand comparisons, SLS/paraben-free anti-dandruff shampoos, and hard-water hair fall.
