import os
import time
import requests

BASE_URL = "https://api.brightdata.com/datasets/v3"
REDDIT_POSTS_DATASET_ID = "gd_lvz8ah06191smkebj4"
CHATGPT_SEARCH_DATASET_ID = "gd_m7aof0k82r803d5bjm"


def _get_headers():
    key = os.getenv("BRIGHTDATA_API_KEY", "").strip()
    if not key:
        return None
    return {
        "Authorization": f"Bearer {key}",
        "Content-Type": "application/json",
    }


def _run_async_job(dataset_id, payload, extra_params=None, timeout_sec=240, poll_sec=8):
    headers = _get_headers()
    if not headers:
        raise RuntimeError("BRIGHTDATA_API_KEY not set")

    params = {
        "dataset_id": dataset_id,
        "notify": "false",
        "include_errors": "true",
    }
    if extra_params:
        params.update(extra_params)

    resp = requests.post(
        f"{BASE_URL}/trigger",
        params=params,
        headers=headers,
        json=payload,
        timeout=30,
    )
    if not resp.ok:
        raise RuntimeError(f"Bright Data trigger HTTP {resp.status_code}: {resp.text[:300]}")

    snapshot_id = resp.json().get("snapshot_id")
    if not snapshot_id:
        raise RuntimeError(f"No snapshot_id returned: {resp.text[:300]}")

    deadline = time.time() + timeout_sec
    while time.time() < deadline:
        time.sleep(poll_sec)
        prog = requests.get(
            f"{BASE_URL}/progress/{snapshot_id}",
            headers=headers,
            timeout=20,
        )
        prog.raise_for_status()
        status = prog.json().get("status")
        if status == "ready":
            break
        if status in ("failed", "canceled"):
            raise RuntimeError(f"Bright Data job {snapshot_id} ended with status: {status}")
    else:
        raise TimeoutError(f"Bright Data job {snapshot_id} timed out after {timeout_sec}s")

    data_resp = requests.get(
        f"{BASE_URL}/snapshot/{snapshot_id}",
        params={"format": "json"},
        headers=headers,
        timeout=30,
    )
    data_resp.raise_for_status()
    rows = data_resp.json()
    return rows if isinstance(rows, list) else []


def fetch_reddit_posts(keywords, date_window="Past year", num_per_keyword=8, timeout_sec=210):
    payload = {
        "input": [
            {"keyword": kw, "date": date_window, "num_of_posts": num_per_keyword}
            for kw in keywords
        ],
        "limit_per_input": num_per_keyword,
    }
    rows = _run_async_job(
        dataset_id=REDDIT_POSTS_DATASET_ID,
        payload=payload,
        extra_params={"type": "discover_new", "discover_by": "keyword"},
        timeout_sec=timeout_sec,
    )
    clean = []
    for r in rows:
        if not isinstance(r, dict) or r.get("error"):
            continue
        url = (r.get("url") or "").strip()
        title = (r.get("title") or "").strip()
        desc = (r.get("description") or "").strip()[:500]
        raw_date = (r.get("date_posted") or "").strip()
        pub_date = raw_date[:10] if len(raw_date) >= 10 and raw_date[4:5] == "-" else None
        if url and title and pub_date:
            clean.append(
                {
                    "url": url,
                    "title": title,
                    "snippet": desc,
                    "published_date": pub_date,
                    "community": r.get("community_name") or "",
                }
            )
    return clean


def fetch_chatgpt_answers(questions, country="IN", timeout_sec=240):
    payload = {
        "input": [
            {
                "url": "https://chatgpt.com/",
                "prompt": q,
                "country": country,
                "web_search": True,
            }
            for q in questions
        ]
    }
    rows = _run_async_job(
        dataset_id=CHATGPT_SEARCH_DATASET_ID,
        payload=payload,
        timeout_sec=timeout_sec,
    )
    results = []
    for r in rows:
        if not isinstance(r, dict) or r.get("error"):
            continue
        text = (r.get("answer_text") or r.get("answer_text_markdown") or "").strip()
        if not text:
            continue
        citations = []
        for field in ("citations", "links_attached"):
            for c in (r.get(field) or []):
                if isinstance(c, dict) and c.get("url"):
                    citations.append(c["url"].strip())
                elif isinstance(c, str) and c.startswith("http"):
                    citations.append(c.strip())
        results.append(
            {
                "prompt": r.get("prompt") or "",
                "answer_text": text,
                "citations": list(dict.fromkeys(citations)),
                "web_search_triggered": bool(r.get("web_search_triggered")),
            }
        )
    return results
