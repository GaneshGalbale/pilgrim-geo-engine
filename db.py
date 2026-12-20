import os
import psycopg2
from psycopg2.extras import RealDictCursor
from dotenv import load_dotenv

load_dotenv()

def get_conn():
    return psycopg2.connect(os.getenv("DATABASE_URL"), cursor_factory=RealDictCursor)

def init_db():
    conn = get_conn()
    cur = conn.cursor()

    cur.execute("""
    CREATE TABLE IF NOT EXISTS raw_signals (
        id SERIAL PRIMARY KEY,
        url TEXT UNIQUE NOT NULL,
        title TEXT,
        snippet TEXT,
        published_date TEXT,
        group_id INTEGER,
        fetched_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS question_groups (
        group_id SERIAL PRIMARY KEY,
        question TEXT UNIQUE NOT NULL,
        mentions INTEGER DEFAULT 0,
        latest_date TEXT,
        example_urls TEXT
    )
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS sov_runs (
        id SERIAL PRIMARY KEY,
        run_date TEXT NOT NULL,
        model TEXT NOT NULL,
        brand TEXT NOT NULL,
        answers_mentioning INTEGER NOT NULL,
        total_questions INTEGER NOT NULL,
        cited_urls TEXT,
        UNIQUE(run_date, model, brand)
    )
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS content_drafts (
        id SERIAL PRIMARY KEY,
        group_id INTEGER,
        title TEXT,
        markdown_content TEXT,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """)

    conn.commit()
    cur.close()
    conn.close()

if __name__ == "__main__":
    init_db()
    print("Neon Postgres tables initialized successfully!")
