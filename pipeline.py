import os
import json
import csv
from datetime import date
from dotenv import load_dotenv
from tavily import TavilyClient
import anthropic
from db import get_conn, init_db

load_dotenv()

tavily = TavilyClient(api_key=os.getenv("TAVILY_API_KEY"))
claude = anthropic.Anthropic(api_key=os.getenv("ANTHROPIC_API_KEY"))

CLAUDE_MODEL = "claude-haiku-5-5"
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


def ask_claude(prompt, max_tokens=150):
    msg = claude.messages.create(
        model=CLAUDE_MODEL,
        max_tokens=max_tokens,
        thinking={"type": "disabled"},
        messages=[{"role": "user", "content": prompt}],
    )
    return "".join(b.text for b in msg.content if b.type == "text").strip()


def collect_signals():
    conn = get_conn()
    cur = conn.cursor()
    new_count = 0

    for q in SEARCH_QUERIES:
        try:
            res = tavily.search(
                query=q,
                search_depth="basic",
                max_results=8,
                include_domains=["reddit.com", "quora.com"],
            )
            for item in res.get("results", []):
                url = item.get("url")
                if not url:
                    continue
                cur.execute(
                    """
                    INSERT INTO raw_signals (url, title, snippet, published_date)
                    VALUES (%s, %s, %s, %s)
                    ON CONFLICT (url) DO NOTHING
                    """,
                    (
                        url,
                        item.get("title", ""),
                        item.get("content", ""),
                        item.get("published_date") or str(date.today()),
                    ),
                )
                if cur.rowcount > 0:
                    new_count += 1
        except Exception as e:
            print(f"Tavily error for '{q}': {e}")

    conn.commit()
    cur.close()
    conn.close()
    return new_count


def group_unassigned_signals():
    conn = get_conn()
    cur = conn.cursor()
    cur.execute(
        "SELECT id, title, snippet FROM raw_signals WHERE group_id IS NULL LIMIT 60"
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
Cluster these posts into 12-18 distinct, recurring shopper questions about hair fall & hair growth in India.
Merge similar posts under the SAME question (reuse an exact existing group above if it fits).
Ignore any post unrelated to hair care (e.g., medications like Bensedin or unrelated skincare).
Return ONLY a raw JSON array in this exact format:
[{{"question": "Does rosemary oil actually help with hair growth?", "post_ids": [9, 10, 11, 13]}}]"""

    raw = ask_claude(prompt, max_tokens=2000)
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
    for c in clusters:
        q_text = c.get("question", "").strip()
        post_ids = c.get("post_ids", [])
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

    conn.commit()
    cur.close()
    conn.close()
    return grouped_count


def run_share_of_voice():
    today = str(date.today())
    conn = get_conn()
    cur = conn.cursor()

    for model_name in [CLAUDE_MODEL, TAVILY_MODEL]:
        counts = {b: 0 for b in BRANDS}
        cited_urls = set()

        for q in BUYER_QUESTIONS:
            ans = ""
            try:
                if model_name == CLAUDE_MODEL:
                    ans = ask_claude(f"{q} Answer concisely in 3-4 sentences.", max_tokens=150).lower()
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
                if b.lower() in ans:
                    counts[b] += 1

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
                (today, model_name, b, cnt, len(BUYER_QUESTIONS), urls_str),
            )

    conn.commit()
    cur.close()
    conn.close()


def generate_content_drafts(top_n=3, force=False):
    os.makedirs("output/content", exist_ok=True)
    conn = get_conn()
    cur = conn.cursor()

    # Skip if drafts already exist (saves API credits on reruns)
    if not force:
        cur.execute("SELECT COUNT(*) as c FROM content_drafts")
        if cur.fetchone()["c"] >= top_n:
            cur.close()
            conn.close()
            return 0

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

    for idx, g in enumerate(top_groups, start=1):
        prompt = f"""Write a concise, publish-ready FAQ guide (~350 words) in Markdown for Pilgrim answering this Reddit shopper question:
Question: "{g['question']}"
Source threads: {g['example_urls']}
Pilgrim products (mention naturally if relevant):
{PILGRIM_PRODUCTS}

RULES:
- NO MEDICAL CLAIMS (never say "cures hair fall" or "regrows hair"; use cosmetic phrasing like "helps reduce breakage" or "supports scalp health").
- Start with a direct 2-sentence answer, then brief bullet points, and end with a "Source Discussions" section linking the Reddit URLs."""

        md = ask_claude(prompt, max_tokens=700)

        cur.execute(
            "INSERT INTO content_drafts (group_id, title, markdown_content) VALUES (%s, %s, %s)",
            (g["group_id"], g["question"], md),
        )
        with open(f"output/content/draft_{idx}.md", "w", encoding="utf-8") as f:
            f.write(md)

    conn.commit()
    cur.close()
    conn.close()
    return len(top_groups)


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
