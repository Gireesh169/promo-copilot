"""Promotion Planning Copilot.  Run with:  streamlit run app.py"""
import pandas as pd
import streamlit as st

from engine import TABLES, score
from explain import explain, llm_explain

st.title("Promotion planning copilot")
files = st.file_uploader("Upload the CSV files", type="csv", accept_multiple_files=True)
named = {f.name.rsplit(".", 1)[0].lower(): f for f in files}
missing = [n + ".csv" for n in TABLES if n not in named]
if missing:
    st.info("Still needed: " + ", ".join(missing))
    st.stop()

tables = {}
for name, f in named.items():
    f.seek(0)
    tables[name] = pd.read_csv(f)
tables["transactions"]["date"] = pd.to_datetime(tables["transactions"].date)

signature = tuple(sorted(f.file_id for f in files))
if st.session_state.get("files") != signature:  # new files, new requests
    st.session_state.files = signature
    st.session_state.requests = {}
requests = st.session_state.requests

# ---------- 4. DASHBOARD AND APPROVAL ----------
role = st.selectbox("I am", ["Marketing", "Merchandising", "Store operations"])

if role == "Marketing":
    goal = st.radio("Goal", ["Grow profit", "Clear excess stock"], horizontal=True)
    region = st.selectbox("Region", ["All"] + sorted(tables["stores"].region.unique()))
    response = st.slider("Assumed discount response", 1.0, 5.0, 3.0, 0.5)
    top = score(tables, goal, region, response)
    if top.empty:
        st.info("No safe offer found. Try another goal or region.")
    else:
        st.dataframe(top[["store", "segment", "product", "discount",
                          "extra_profit", "extra_units", "risk"]], hide_index=True)
        offers = {f"{r.discount} off {r.product}, {r.segment}, {r.store}": r
                  for r in top.itertuples()}
        choice = st.selectbox("Open an offer", list(offers))
        why = explain(offers[choice])
        st.write(why)
        summaries = st.session_state.setdefault("summaries", {})
        if st.button("Explain with AI"):
            with st.spinner("Writing..."):
                text = llm_explain(why)
            if text:
                summaries[why] = text
        if why in summaries:
            st.info(summaries[why])
        if st.button("Submit for approval", disabled=choice in requests):
            requests[choice] = {"why": why, "votes": {}}
            st.rerun()

st.subheader("Approval requests")
if not requests:
    st.write("Nothing submitted yet.")

for name, req in requests.items():
    decisions = [v[0] for v in req["votes"].values()]
    status = ("Rejected" if "Rejected" in decisions
              else "Approved" if len(decisions) == 2 else "Pending")
    with st.container(border=True):
        st.write(f"**{name}**: {status}")
        st.write(req["why"])
        for who, (decision, comment) in req["votes"].items():
            st.write(f"{who}: {decision}. {comment}")
        if role != "Marketing" and status == "Pending" and role not in req["votes"]:
            comment = st.text_input("Comment", key=f"c-{role}-{name}")
            yes, no = st.columns(2)
            if yes.button("Approve", key=f"a-{role}-{name}"):
                req["votes"][role] = ("Approved", comment)
                st.rerun()
            if no.button("Reject", key=f"r-{role}-{name}"):
                req["votes"][role] = ("Rejected", comment)
                st.rerun()
