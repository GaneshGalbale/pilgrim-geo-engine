import os
import hmac
import streamlit as st
import pandas as pd
from db import get_conn, init_db
from pipeline import run_full_pipeline

st.set_page_config(page_title="Pilgrim GEO/AEO Visibility Engine", layout="wide")
init_db()

st.title("Pilgrim GEO / AEO Visibility Engine")
st.caption("Category: Hair Fall & Hair Growth | Brand: Pilgrim (discoverpilgrim.com)")

def _get_pipeline_secret():
    val = os.getenv("PIPELINE_SECRET", "").strip()
    if val:
        return val
    try:
        return str(st.secrets.get("PIPELINE_SECRET", "")).strip()
    except Exception:
        return ""


with st.sidebar:
    st.header("Controls")
    st.write("Enter the reviewer passphrase (from submission notes) to trigger a live pipeline refresh.")
    passphrase = st.text_input("Reviewer Passphrase", type="password")
    if st.button("Run Pipeline Now", type="primary"):
        expected = _get_pipeline_secret()
        if not expected:
            st.warning("Manual refresh is locked until PIPELINE_SECRET is set.")
        elif not passphrase or not hmac.compare_digest(passphrase.strip(), expected):
            st.error("Invalid passphrase. Check the submission notes for the reviewer key.")
        else:
            with st.spinner("Running pipeline (Bright Data + Tavily + Claude Haiku & Sonnet)..."):
                res = run_full_pipeline()
            st.success(
                f"Done! New signals: {res['new_signals_added']}, Grouped: {res['signals_grouped']}"
            )
            st.rerun()

    st.divider()
    st.markdown("**Tracked Competitors:**")
    st.markdown("- Minimalist\n- Mamaearth\n- The Derma Co\n- Plum\n- WOW Skin Science")

conn = get_conn()
cur = conn.cursor()

tab1, tab2, tab3 = st.tabs(
    ["1. Top Shopper Questions", "2. AI Share of Voice", "3. Content Drafts"]
)

with tab1:
    st.subheader("Recurring Shopper Questions & Pain Points")
    cur.execute(
        """
        SELECT group_id, question, mentions, latest_date, example_urls
        FROM question_groups
        ORDER BY mentions DESC, latest_date DESC
        LIMIT 30
        """
    )
    q_rows = cur.fetchall()
    if q_rows:
        q_df = pd.DataFrame(q_rows)
        col1, col2 = st.columns(2)
        col1.metric("Question Groups Tracked", len(q_df))
        col2.metric("Total Forum Mentions", int(q_df["mentions"].sum()))
        st.dataframe(q_df, use_container_width=True, hide_index=True)
    else:
        st.info("No questions yet. Click 'Run Pipeline Now' in the sidebar.")

with tab2:
    st.subheader("Brand Share of Voice in AI Answers")
    cur.execute(
        """
        SELECT run_date, model, brand, answers_mentioning, total_questions, cited_urls
        FROM sov_runs
        ORDER BY run_date DESC, model, brand
        """
    )
    sov_rows = cur.fetchall()
    if sov_rows:
        sov_df = pd.DataFrame(sov_rows)
        sov_df["sov_pct"] = (
            sov_df["answers_mentioning"] / sov_df["total_questions"] * 100
        ).round(1)

        models = sov_df["model"].unique().tolist()
        selected_model = st.selectbox("Filter by AI Model", ["All"] + models)
        filtered = (
            sov_df if selected_model == "All" else sov_df[sov_df["model"] == selected_model]
        )

        latest_date = filtered["run_date"].max()
        st.caption(f"Latest run ({latest_date}) — % of buyer questions mentioning each brand")
        latest_df = filtered[filtered["run_date"] == latest_date]
        chart_df = latest_df.pivot_table(
            index="brand", columns="model", values="sov_pct", aggfunc="mean"
        )
        st.bar_chart(chart_df, stack=False)

        if filtered["run_date"].nunique() > 1:
            st.subheader("Share of Voice Trend Over Time")
            trend_df = filtered.pivot_table(
                index="run_date", columns="brand", values="sov_pct", aggfunc="mean"
            )
            st.line_chart(trend_df)
        st.dataframe(
            filtered[
                ["run_date", "model", "brand", "answers_mentioning", "total_questions", "sov_pct"]
            ],
            use_container_width=True,
            hide_index=True,
        )

        st.subheader("Sources Cited by AI Search")
        urls = set()
        for u_str in filtered["cited_urls"].dropna():
            for u in u_str.split(" | "):
                if u.strip():
                    urls.add(u.strip())
        if urls:
            for u in sorted(urls):
                st.markdown(f"- {u}")
        else:
            st.caption("Select 'chatgpt-search', 'tavily-ai-answer', or 'All' to view web citations.")
    else:
        st.info("No Share of Voice runs yet.")

with tab3:
    st.subheader("Publish-Ready GEO/AEO Content Drafts (No Medical Claims)")
    cur.execute(
        "SELECT id, title, markdown_content, created_at FROM content_drafts ORDER BY created_at DESC LIMIT 5"
    )
    drafts = cur.fetchall()
    if drafts:
        for d in drafts:
            with st.expander(f"Draft: {d['title']}", expanded=False):
                st.markdown(d["markdown_content"])
    else:
        st.info("No drafts generated yet.")

cur.close()
conn.close()
