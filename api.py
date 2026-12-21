import hmac
import os
from fastapi import FastAPI, Header, HTTPException
from db import get_conn, init_db
from pipeline import run_full_pipeline

app = FastAPI(title="Pilgrim GEO/AEO Visibility Engine API")
init_db()


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/api/questions")
def get_questions(limit: int = 30):
    conn = get_conn()
    cur = conn.cursor()
    cur.execute(
        """
        SELECT group_id, question, mentions, latest_date, example_urls
        FROM question_groups
        ORDER BY mentions DESC, latest_date DESC
        LIMIT %s
        """,
        (limit,),
    )
    rows = cur.fetchall()
    cur.close()
    conn.close()
    return [dict(r) for r in rows]


@app.get("/api/sov")
def get_sov():
    conn = get_conn()
    cur = conn.cursor()
    cur.execute(
        """
        SELECT run_date, model, brand, answers_mentioning, total_questions, cited_urls
        FROM sov_runs
        ORDER BY run_date DESC, model, brand
        """
    )
    rows = cur.fetchall()
    cur.close()
    conn.close()
    return [dict(r) for r in rows]


@app.get("/api/drafts")
def get_drafts():
    conn = get_conn()
    cur = conn.cursor()
    cur.execute(
        """
        SELECT id, group_id, title, markdown_content, created_at
        FROM content_drafts
        ORDER BY created_at DESC
        """
    )
    rows = cur.fetchall()
    cur.close()
    conn.close()
    return [dict(r) for r in rows]


@app.post("/api/run-pipeline")
def trigger_pipeline(x_api_key: str = Header(default="", alias="X-API-Key")):
    expected = os.getenv("PIPELINE_SECRET", "").strip()
    if not expected:
        raise HTTPException(
            status_code=503,
            detail="Pipeline trigger is disabled until PIPELINE_SECRET is configured.",
        )
    if not x_api_key or not hmac.compare_digest(x_api_key.strip(), expected):
        raise HTTPException(status_code=401, detail="Invalid or missing X-API-Key header.")
    result = run_full_pipeline()
    return {"status": "ok", **result}
