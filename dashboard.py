"""Optional local human review screen. Run with streamlit run dashboard.py."""
from contextlib import closing
import json
import streamlit as st
from agents import FIXTURES
from queue_store import connect, review, submit, work_one

st.title("Data quality incident review")
with closing(connect("incidents.sqlite")) as db:
    with st.form("intake"):
        feed = st.selectbox("Feed", list(FIXTURES))
        note = st.text_input("Incident note", max_chars=1000)
        if st.form_submit_button("Queue incident") and note.strip():
            st.success(f"Queued incident {submit(db,feed,note)}")
    if st.button("Process next incident"):
        number = work_one(db)
        st.info(f"Processed incident {number}" if number else "Queue is empty")
    for row in db.execute("SELECT * FROM incidents ORDER BY id DESC").fetchall():
        with st.expander(f"#{row['id']} · {row['feed']} · {row['state']}"):
            st.text(row["note"])
            st.json(json.loads(row["evidence"] or "[]"))
            st.text(row["proposal"] or "")
            if row["state"] == "awaiting_review":
                with st.form(f"review-{row['id']}"):
                    decision = st.radio("Decision", ["approve","reject"])
                    reason = st.text_input("Reason")
                    if st.form_submit_button("Record decision") and reason.strip():
                        review(db,row["id"],decision,reason)
                        st.rerun()
            elif row["decision"]:
                st.text(f"{row['decision']} — {row['reason']}")
