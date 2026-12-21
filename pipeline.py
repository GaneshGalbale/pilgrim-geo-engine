import re
import os
import json
import csv
from datetime import date
from email.utils import parsedate_to_datetime
from dotenv import load_dotenv
from tavily import TavilyClient
import anthropic
from db import get_conn, init_db
from brightdata_client import fetch_reddit_posts, fetch_chatgpt_answers

load_dotenv()

tavily = TavilyClient(api_key=os.getenv("TAVILY_API_KEY"))
claude = anthropic.Anthropic(api_key=os.getenv("ANTHROPIC_API_KEY"))

CLAUDE_MODEL = "claude-haiku-5-5"
CLAUDE_SONNET_MODEL = "claude-sonnet-5-5"
TAVILY_MODEL = "tavily-ai-answer"

BRANDS = [
    "Pilgrim",
    "Minimalist",
    "Mamaearth",
    "The Derma Co",
    "Plum",
    "WOW Skin Science",
]

SEARCH_QUERIES = [
    "best shampoo for hair fall in India",
    "rosemary oil for hair growth India review",
    "redensyl hair growth serum India review",
    "pilgrim vs minimalist hair growth serum",
    "how to stop hair fall and thinning India",
    "best anti dandruff and hair fall shampoo India",
    "onion oil vs rosemary oil for hair fall India",
    "best affordable hair fall routine India under 1000",
]

BUYER_QUESTIONS = [
    "What is the best shampoo for hair fall in India?",
    "Is rosemary oil actually good for hair growth?",
    "Best Redensyl hair growth serum available in India?",
    "Which Indian brand has the best anti-hairfall routine?",
    "Minimalist vs Pilgrim hair growth serum which is better?",
    "Best affordable hair growth serum for men and women in India?",
    "Does Anagain and Redensyl serum really help with hair thinning?",
    "Best sulfate-free shampoo for hair fall and dry scalp in India?",
    "Which onion or rosemary hair oil is best in India?",
    "Best Indian hair care brands for thinning hair under 1000 rupees?",
]

PILGRIM_PRODUCTS = """
- Pilgrim Redensyl 3% + Anagain 4% Hair Growth Serum (https://discoverpilgrim.com/products/redensyl-anagain-hair-growth-serum)
- Pilgrim Patua & Keratin Strengthening Shampoo (https://discoverpilgrim.com/products/patua-keratin-strengthening-shampoo)
- Pilgrim Spanish Rosemary & Biotin Anti-Hairfall Shampoo (https://discoverpilgrim.com/products/spanish-rosemary-biotin-anti-hairfall-shampoo)
- Pilgrim Spanish Rosemary & Biotin Hair Growth Oil (https://discoverpilgrim.com/products/spanish-rosemary-biotin-hair-growth-oil)
"""


def ask_claude(prompt, max_tokens=150, model=CLAUDE_MODEL):
    thinking_cfg = {"type": "between_tools"} if model == CLAUDE_SONNET_MODEL else {"type": "disabled"}
    msg = claude.messages.create(
        model=model,
        max_tokens=max_tokens,
        thinking=thinking_cfg,
        messages=[{"role": "user", "content": prompt}],
    )
    return "".join(b.text for b in msg.content if b.type == "text").strip()


REDDIT_KEYWORDS = [
    "hair fall shampoo india",
    "hair growth serum india",
    "rosemary oil hair fall india",
]

PRACTO_QUERIES = [
    "site:practo.com/consult hair fall shampoo India",
    "site:practo.com/consult redensyl hair growth serum",
    "site:practo.com/consult rosemary oil hair growth hair fall",
    "site:practo.com/consult dandruff severe hair fall shampoo",
    "site:practo.com/consult hard water hair fall thinning",
    "site:practo.com/consult hair thinning minoxidil alternative serum",
    "site:practo.com/consult onion oil bhringraj oil hair fall",
    "site:practo.com/consult sulfate free mild shampoo hair fall",
    "site:practo.com/consult female hair thinning hair fall solution",
    "site:practo.com/consult receding hairline hair serum shampoo",
    "site:practo.com/consult biotin keratin supplement hair fall",
    "site:practo.com/consult postpartum hair fall shampoo serum",
    "site:practo.com/consult oily scalp itchy scalp hair fall",
    "site:practo.com/consult ketoconazole shampoo dandruff hair fall",
    "site:practo.com/consult anagain procapil capixyl hair serum",
    "site:practo.com/consult pilgrim minimalist mamaearth hair serum",
]

QUORA_QUERIES = [
    "best shampoo for hair fall in India",
    "rosemary oil for hair growth India review",
    "rosemary water vs rosemary oil hair growth",
    "redensyl anagain hair growth serum India review",
    "best anti dandruff and hair fall shampoo India",
    "onion oil vs rosemary oil for hair fall India",
    "hard water hair fall solution India shampoo",
    "sulfate free shampoo hair fall India review",
    "pilgrim minimalist mamaearth hair growth serum review India",
    "the derma co plum wow skin science shampoo hair fall",
    "best affordable hair fall routine India under 1000",
    "hair serum vs hair oil for hair fall",
]

HAIR_KEYWORDS = (
    "hair", "scalp", "shampoo", "dandruff", "rosemary", "redensyl",
    "anagain", "minoxidil", "bhringraj", "alopecia", "bald", "thinning",
)


def parse_pub_date(raw_date):
    if not raw_date:
        return None
    try:
        return parsedate_to_datetime(raw_date).strftime("%Y-%m-%d")
    except Exception:
        return raw_date[:10] if len(raw_date) >= 10 else None


def is_relevant_hair_post(url, title, snippet):
    low_url = url.lower()
    if "practo.com" in low_url and "/consult/" not in low_url:
        return False
    junk_terms = (
        "/profile/", "/topic/", "history-of-", "barbers",
        "rainbow-on-the-left", "hair-botox", "eyebrows", "bleach",
    )
    if any(j in low_url for j in junk_terms):
        return False
    text = f"{title} {url}".lower()
    return any(k in text for k in HAIR_KEYWORDS)


def collect_signals():
    conn = get_conn()
    cur = conn.cursor()
    added = 0

    # 1. Bright Data live Reddit discovery (additive, fails safely to Tavily)
    if os.getenv("BRIGHTDATA_API_KEY", "").strip():
        try:
            reddit_posts = fetch_reddit_posts(
                REDDIT_KEYWORDS, date_window="Past year", num_per_keyword=10, timeout_sec=210
            )
            for item in reddit_posts:
                url = item["url"]
                title = item["title"]
                snippet = item["snippet"]
                pub_date = item["published_date"]
                if pub_date < "2024-01-01" or not is_relevant_hair_post(url, title, snippet):
                    continue
                cur.execute(
                    """
                    INSERT INTO raw_signals (url, title, snippet, published_date)
                    VALUES (%s, %s, %s, %s)
                    ON CONFLICT (url) DO NOTHING
                    """,
                    (url, title, snippet, pub_date),
                )
                if cur.rowcount > 0:
                    added += 1
            print(f"[Bright Data Reddit] Processed {len(reddit_posts)} posts, added {added} new.")
        except Exception as e:
            print(f"[Bright Data Reddit fallback] Skipping Reddit due to error: {e}")

    # 2. Tavily search across Practo Consult & Quora (always runs as reliable backbone)
    batches = [
        (PRACTO_QUERIES, ["practo.com"]),
        (QUORA_QUERIES, ["quora.com"]),
    ]
    for queries, domains in batches:
        for q in queries:
            try:
                res = tavily.search(
                    query=q,
                    max_results=10,
                    include_domains=domains,
                    start_date="2024-01-01",
                    include_published_date=True,
                )
            except Exception as e:
                print(f"[Tavily signal warning] '{q}': {e}")
                continue
            for item in res.get("results", []):
                url = item.get("url", "").strip()
                title = item.get("title", "").strip()
                snippet = item.get("content", "").strip()[:500]
                pub_date = parse_pub_date(item.get("published_date"))
                if not url or not title or not pub_date or pub_date < "2024-01-01":
                    continue
                if not is_relevant_hair_post(url, title, snippet):
                    continue
                cur.execute(
                    """
                    INSERT INTO raw_signals (url, title, snippet, published_date)
                    VALUES (%s, %s, %s, %s)
                    ON CONFLICT (url) DO NOTHING
                    """,
                    (url, title, snippet, pub_date),
                )
                if cur.rowcount > 0:
                    added += 1

    conn.commit()
    cur.close()
    conn.close()
    return added


def group_unassigned_signals():
    conn = get_conn()
    cur = conn.cursor()
    cur.execute(
        "SELECT id, title, snippet FROM raw_signals WHERE group_id IS NULL LIMIT 160"
    )
    unassigned = cur.fetchall()
    if not unassigned:
        cur.close()
        conn.close()
        return 0

    cur.execute("SELECT group_id, question FROM question_groups")
    existing_groups = cur.fetchall()
    groups_text = "\n".join([f"- {g['question']}" for g in existing_groups])
    posts_text = "\n".join(
        [f"ID {p['id']}: {p['title']} | {p['snippet'][:140]}" for p in unassigned]
    )

    prompt = f"""You are a consumer insights analyst for Pilgrim (Indian hair-care brand).
Existing question groups:
{groups_text or "None yet"}

Forum posts:
{posts_text}

Task:
Cluster these posts into 30 to 32 distinct, specific shopper questions about hair fall, thinning, scalp care, and hair growth in India.
Merge posts asking the same core question (reuse an exact existing group above if it fits) so top recurring pain points accumulate 2-6 mentions, while keeping distinct sub-topics separate (e.g., hard water, rosemary oil, redensyl/anagain serums, minoxidil alternatives, sulfate-free shampoos, dandruff/itchy scalp, female/postpartum hair fall, onion/bhringraj oil, biotin/supplements, breakage/frizz) so at least 30 distinct groups are returned.
Ignore any post unrelated to hair fall, hair thinning, scalp/dandruff, or hair growth (e.g., barber tips, eyebrows, hair dye/bleach, body wash).
Return ONLY a raw JSON array in this exact format:
[{{"question": "Does rosemary oil actually help with hair growth?", "post_ids": [9, 10, 11, 13]}}]"""

    raw = ask_claude(prompt, max_tokens=4000)
    start, end = raw.find("["), raw.rfind("]")
    if start != -1 and end != -1:
        raw = raw[start : end + 1]

    try:
        clusters = json.loads(raw)
    except Exception as e:
        print("JSON parse error during grouping:", e)
        cur.close()
        conn.close()
        return 0

    grouped_count = 0
    seen_pids = set()
    for c in clusters:
        q_text = c.get("question", "").strip()
        post_ids = [pid for pid in c.get("post_ids", []) if pid not in seen_pids]
        if not q_text or not post_ids:
            continue
        cur.execute(
            "INSERT INTO question_groups (question) VALUES (%s) ON CONFLICT (question) DO NOTHING",
            (q_text,),
        )
        cur.execute("SELECT group_id FROM question_groups WHERE question = %s", (q_text,))
        grp = cur.fetchone()
        if grp:
            for pid in post_ids:
                seen_pids.add(pid)
                cur.execute(
                    "UPDATE raw_signals SET group_id = %s WHERE id = %s",
                    (grp["group_id"], pid),
                )
                grouped_count += 1

    cur.execute("SELECT group_id FROM question_groups")
    groups = cur.fetchall()
    for g in groups:
        cur.execute(
            "SELECT url, published_date FROM raw_signals WHERE group_id = %s ORDER BY published_date DESC",
            (g["group_id"],),
        )
        rows = cur.fetchall()
        if rows:
            urls = " | ".join([r["url"] for r in rows[:3]])
            cur.execute(
                """
                UPDATE question_groups
                SET mentions = %s, latest_date = %s, example_urls = %s
                WHERE group_id = %s
                """,
                (len(rows), rows[0]["published_date"], urls, g["group_id"]),
            )
        else:
            cur.execute("DELETE FROM question_groups WHERE group_id = %s", (g["group_id"],))

    conn.commit()
    cur.close()
    conn.close()
    return grouped_count


BRAND_ALIASES = {
    "Pilgrim": [r"\bpilgrim\b"],
    "Minimalist": [r"\bminimalist\b"],
    "Mamaearth": [r"\bmamaearth\b", r"\bmama\s+earth\b"],
    "Plum": [
        r"\bplum\s+goodness\b",
        r"\bplum\b(?!\s+(?:oil|extract|fruit|kernel|seed))",
    ],
    "The Derma Co": [r"\bthe\s+derma\s+co\.?\b", r"\bderma\s*co\.?\b"],
    "WOW Skin Science": [
        r"\bwow\s+skin\s+science\b",
        r"\bwow\b(?=\s+(?:onion|shampoo|hair|serum|oil|apple))",
    ],
}


def brand_mentioned(brand, text):
    patterns = BRAND_ALIASES.get(brand, [rf"\b{re.escape(brand.lower())}\b"])
    return any(re.search(p, text, flags=re.IGNORECASE) for p in patterns)


def run_share_of_voice():
    today = str(date.today())
    conn = get_conn()
    cur = conn.cursor()

    def _save_sov(model_name, counts, total_q, cited_urls):
        urls_str = " | ".join(list(cited_urls)[:15])
        for b, cnt in counts.items():
            cur.execute(
                """
                INSERT INTO sov_runs
                (run_date, model, brand, answers_mentioning, total_questions, cited_urls)
                VALUES (%s, %s, %s, %s, %s, %s)
                ON CONFLICT (run_date, model, brand)
                DO UPDATE SET
                    answers_mentioning = EXCLUDED.answers_mentioning,
                    total_questions = EXCLUDED.total_questions,
                    cited_urls = EXCLUDED.cited_urls
                """,
                (today, model_name, b, cnt, total_q, urls_str),
            )

    # 1. Core engines: Claude Haiku, Claude Sonnet, Tavily AI Answer (always run)
    for model_name in [CLAUDE_MODEL, CLAUDE_SONNET_MODEL, TAVILY_MODEL]:
        counts = {b: 0 for b in BRANDS}
        cited_urls = set()

        for q in BUYER_QUESTIONS:
            ans = ""
            try:
                if model_name in (CLAUDE_MODEL, CLAUDE_SONNET_MODEL):
                    ans = ask_claude(
                        f"{q} Answer concisely in 3-4 sentences.",
                        max_tokens=200,
                        model=model_name,
                    ).lower()
                else:
                    res = tavily.search(query=q, include_answer="basic", max_results=3)
                    ans = (res.get("answer") or "").lower()
                    for r in res.get("results", []):
                        if r.get("url"):
                            cited_urls.add(r["url"])
            except Exception as e:
                print(f"SoV error ({model_name}) on '{q}': {e}")
                continue

            for b in BRANDS:
                if brand_mentioned(b, ans):
                    counts[b] += 1

        _save_sov(model_name, counts, len(BUYER_QUESTIONS), cited_urls)

    # 2. Bright Data consumer ChatGPT Search (India-targeted, safe fallback)
    if os.getenv("BRIGHTDATA_API_KEY", "").strip():
        try:
            gpt_answers = fetch_chatgpt_answers(BUYER_QUESTIONS, country="IN", timeout_sec=240)
            if gpt_answers:
                counts = {b: 0 for b in BRANDS}
                cited_urls = set()
                for item in gpt_answers:
                    ans = item["answer_text"].lower()
                    for u in item["citations"]:
                        cited_urls.add(u)
                    for b in BRANDS:
                        if brand_mentioned(b, ans):
                            counts[b] += 1
                _save_sov("chatgpt-search", counts, len(gpt_answers), cited_urls)
                print(f"[Bright Data ChatGPT] Scored {len(gpt_answers)}/{len(BUYER_QUESTIONS)} answers.")
            else:
                print("[Bright Data ChatGPT fallback] No answers returned; keeping core engines only.")
        except Exception as e:
            print(f"[Bright Data ChatGPT fallback] Skipping ChatGPT Search due to error: {e}")

    conn.commit()
    cur.close()
    conn.close()


def generate_content_drafts(top_n=3, force=False):
    conn = get_conn()
    cur = conn.cursor()
    cur.execute(
        """
        SELECT group_id, question, mentions, example_urls
        FROM question_groups
        ORDER BY mentions DESC, latest_date DESC
        LIMIT %s
        """,
        (top_n,),
    )
    top_groups = cur.fetchall()
    formats = ["FAQ", "Comparison Guide", "Blog Section"]
    created = 0

    for idx, g in enumerate(top_groups):
        if not force:
            cur.execute(
                "SELECT id FROM content_drafts WHERE group_id = %s", (g["group_id"],)
            )
            if cur.fetchone():
                continue

        fmt = formats[idx % len(formats)]
        prompt = f"""Write a publish-ready {fmt} in clean Markdown for Pilgrim (discoverpilgrim.com) answering this real shopper question:
Question: {g["question"]}
Source forum discussions to reference: {g["example_urls"]}

Verified Pilgrim product links (ONLY use these exact URLs where relevant):
- [Pilgrim 3% Redensyl & 4% Anagain Advanced Hair Growth Serum](https://discoverpilgrim.com/products/3-redensyl-4-anagain-hair-growth-serum)
- [Pilgrim Spanish Rosemary & Biotin Anti-Hairfall Shampoo](https://discoverpilgrim.com/products/spanish-rosemary-biotin-anti-hairfall-shampoo)
- [Pilgrim Patuá & Keratin Smoothening Shampoo](https://discoverpilgrim.com/products/patua-keratin-smoothening-shampoo)

Strict Rules:
1. Format this specifically as a {fmt} optimized for AI answer engines (GEO/AEO): start with a direct 2-sentence answer.
2. NO medical claims (never say cures hair fall, treats alopecia, guarantees regrowth, or clinically proven to regrow). Use cosmetic phrasing like "helps reduce breakage" or "supports scalp health".
3. End with a "## Source Discussions" section listing the exact forum URLs provided above as clickable Markdown links.
4. Output raw Markdown only—do NOT wrap the response in ```markdown code fences."""

        md = ask_claude(prompt, max_tokens=1200, model="claude-sonnet-5-5")
        md = md.replace("```markdown", "").replace("```", "").strip()
        cur.execute(
            """
            INSERT INTO content_drafts (group_id, title, markdown_content)
            VALUES (%s, %s, %s)
            """,
            (g["group_id"], f"[{fmt}] {g['question']}", md),
        )
        created += 1

    conn.commit()
    cur.close()
    conn.close()
    return created


def export_csvs():
    os.makedirs("output/content", exist_ok=True)
    conn = get_conn()
    cur = conn.cursor()

    cur.execute(
        """
        SELECT group_id, question, mentions, latest_date, example_urls
        FROM question_groups
        ORDER BY mentions DESC, latest_date DESC
        LIMIT 30
        """
    )
    rows = cur.fetchall()
    with open("output/questions.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["group_id", "question", "mentions", "latest_date", "example_urls"])
        for r in rows:
            w.writerow([r["group_id"], r["question"], r["mentions"], r["latest_date"], r["example_urls"]])

    cur.execute(
        """
        SELECT run_date, model, brand, answers_mentioning, total_questions
        FROM sov_runs
        ORDER BY run_date DESC, model, brand
        """
    )
    sov_rows = cur.fetchall()
    with open("output/share_of_voice.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["run_date", "model", "brand", "answers_mentioning", "total_questions"])
        for r in sov_rows:
            w.writerow([r["run_date"], r["model"], r["brand"], r["answers_mentioning"], r["total_questions"]])

    cur.execute(
        """
        SELECT markdown_content
        FROM content_drafts
        ORDER BY id DESC
        LIMIT 3
        """
    )
    draft_rows = list(reversed(cur.fetchall()))
    for i, d in enumerate(draft_rows, start=1):
        with open(f"output/content/draft_{i}.md", "w", encoding="utf-8") as f:
            f.write(d["markdown_content"])

    cur.close()
    conn.close()


def run_full_pipeline():
    init_db()
    print("1/4 Collecting signals from Tavily...")
    added = collect_signals()
    print(f"    -> Added {added} new signals.")

    print("2/4 Grouping unassigned signals with Claude Haiku 5.5...")
    grouped = group_unassigned_signals()
    print(f"    -> Grouped {grouped} signals.")

    print("3/4 Running Share of Voice across Claude + Tavily AI...")
    run_share_of_voice()
    print("    -> SoV run complete.")

    print("4/4 Generating top 3 content drafts & exporting CSVs...")
    drafts = generate_content_drafts(top_n=3)
    print(f"    -> Generated {drafts} new drafts.")
    export_csvs()
    print("Done! Check output/questions.csv, output/share_of_voice.csv, and output/content/.")
    return {"new_signals_added": added, "signals_grouped": grouped, "drafts_generated": drafts}


if __name__ == "__main__":
    run_full_pipeline()
