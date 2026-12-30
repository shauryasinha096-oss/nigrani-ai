"""Single-record scorecard. Shows only fields and signals that exist in the data."""
import html

import plotly.graph_objects as go
import pandas as pd
import streamlit as st

from command_centre import ACTIONS

COLOURS = {"High": "#b3362f", "Medium": "#d9932b", "Low": "#c9a227", "No flag": "#3d8b55"}


def level_of(score):
    return "High" if score >= 70 else "Medium" if score >= 35 else "Low" if score > 0 else "No flag"


def scorecard(data, idx, signals):
    r = data.loc[idx]
    score, level = int(r["risk_score"]), level_of(r["risk_score"])
    info = {"Record no.": idx, "Work": r["work"].removeprefix("NA - "), "Category": r.get("CATEGORY", ""), "State": r["state"],
            "Constituency": r.get("CONSTITUENCY", ""), "District authority": r.get("IDA", ""),
            "MP": r["mp_name"], "Amount recommended": f"₹{r['amount']:,.0f}",
            "Recommended on": r["RECOMMENDED DATE"], "IDA approval": r["approval"], "Status": r["status"]}
    st.header("Project Scorecard")
    st.info("This score supports human review. It is **not proof of fraud or wrongdoing**.")
    left, middle, right = st.columns([1.2, 1, 1])
    with left.container(border=True):
        st.subheader("Project information")
        cells = "".join(f"<tr><td style='color:#667085;padding:6px 8px 6px 0;border:0'>{k}</td>"
                        f"<td style='text-align:right;font-weight:600;padding:6px 0;border:0'>{html.escape(str(v))}</td></tr>"
                        for k, v in info.items())
        st.markdown(f"<table style='width:100%;border:0'>{cells}</table>", unsafe_allow_html=True)
    with middle.container(border=True):
        st.subheader("Risk score")
        ring = go.Figure(go.Pie(values=[score, 100 - score], hole=0.75, sort=False, textinfo="none",
                                hoverinfo="skip", marker_colors=[COLOURS[level], "#eceef4"]))
        ring.update_layout(showlegend=False, height=260, margin=dict(t=10, b=10, l=10, r=10),
                           annotations=[dict(text=f"<b>{score}</b>/100<br>{level}", showarrow=False, font_size=24)])
        st.plotly_chart(ring, width="stretch")
        st.metric("AI unusualness", f"{int(r['ai_score'])}/100",
                  help="Rank among all records from the Isolation Forest. Not a fraud probability.")
        st.caption(f"Flag source: {r['source']}")
        if r["pending_old_flag"]:
            st.warning(f"Pending {int(r['age_days'])} days at the data's latest date (not part of the score).")
    with right.container(border=True):
        st.subheader("Score breakdown")
        for label, (column, weight) in signals.items():
            points = weight if r[column] else 0
            st.progress(points / 40, text=f"{label}: +{points}")
        st.caption("Fixed weights chosen by the team. The total is capped at 100.")
    with st.container(border=True):
        st.subheader("Detected anomalies")
        st.write(r["why"] or "No checks were triggered.")
        for column, action in ACTIONS.items():
            if r[column]:
                st.markdown(f"- {action}")
    rows = "".join(f"<tr><th align=left>{k}</th><td>{html.escape(str(v))}</td></tr>" for k, v in info.items())
    page = (f"<meta charset='utf-8'><h1>Project Scorecard</h1><p>Risk score: {score}/100 ({level})</p>"
            f"<table>{rows}</table><h2>Findings</h2><p>{html.escape(r['why'] or 'None')}</p>"
            "<p>Not proof of fraud. Verify before any action.</p>")
    # Evidence-grounded MP profile: derived from this dataset, with no invented biography.
    mp_name = str(r.get("MP NAME", "Unknown"))
    mp_rows = data[data["MP NAME"].astype(str).eq(mp_name)].copy()
    mp_dupes = mp_rows[mp_rows.get("duplicate_record", False).astype(bool)] if "duplicate_record" in mp_rows else mp_rows.iloc[0:0]
    duplicate_groups = (mp_dupes["duplicate_group_id"].nunique()
                        if "duplicate_group_id" in mp_dupes.columns else 0)
    st.divider()
    st.header("🤖 AI investigation brief — MP profile")
    st.caption("Evidence-grounded summary generated from the uploaded MPLADS records. It is not a biography, allegation or finding of wrongdoing.")
    p1, p2, p3, p4 = st.columns(4)
    p1.metric("MP name", mp_name)
    p2.metric("Recommendations in dataset", f"{len(mp_rows):,}")
    p3.metric("Duplicate copies", f"{len(mp_dupes):,}")
    p4.metric("Duplicate groups", f"{duplicate_groups:,}")
    if "duplicate_group_id" in r.index and pd.notna(r.get("duplicate_group_id")):
        group_id = r.get("duplicate_group_id")
        group_rows = data[data["duplicate_group_id"].eq(group_id)].copy()
        group_size = len(group_rows)
        copies = max(group_size - 1, 0)
        ref_idx = str(r.get("duplicate_reference_index", ""))
        st.subheader("Selected duplicate group")
        st.write(f"This exact-match group contains **{group_size} matching records**: **1 reference occurrence** and **{copies} later duplicate copy/copies**.")
        reference = group_rows[group_rows["duplicate_role"].eq("Original / reference")].iloc[0]
        if str(r.get("duplicate_role", "")) == "Duplicate copy":
            copy_number = int((group_rows.index <= idx).sum()) - 1
            st.error(f"DUPLICATE DETECTED: this is a later repeated entry (copy #{max(copy_number, 1)} of {copies}).")
        else:
            st.success("REFERENCE RECORD: this is the first occurrence in the supplied dataset, not independently verified as sanctioned.")
        st.markdown("**Original/reference work description**")
        st.info(str(reference.get("WORK", "Work description unavailable")))
        st.write(f"**Reference details:** {reference.get('STATE','')} · {reference.get('CONSTITUENCY','')} · {reference.get('BLOCK','')} / {reference.get('VILLAGE','')} · ₹{float(reference.get('amount', 0)):,.0f} · {reference.get('RECOMMENDED DATE','')}")
        st.markdown("**Why the system matched these records**")
        st.write("The duplicate rule compares MP name, work description, state, constituency, block, village, recommendation date, city, ward, implementing authority and amount. All these matching fields are identical in this group. This is a repeated dataset entry, not proof of duplicate sanction or payment.")
        group_cols = [c for c in ["MP NAME", "WORK", "STATE", "CONSTITUENCY", "BLOCK", "VILLAGE", "RECOMMENDED DATE", "ALLOCATION AMOUNT", "IDA", "IDA APPROVAL", "STATUS", "duplicate_role"] if c in group_rows.columns]
        st.dataframe(group_rows[group_cols], width="stretch", hide_index=True)
    st.subheader("What the dataset says about this MP")
    st.write(f"The uploaded file contains **{len(mp_rows):,}** recommendations associated with **{mp_name}**, across **{mp_rows['STATE'].nunique() if 'STATE' in mp_rows else 0}** state/UT value(s). Their combined recommended amount is **₹{mp_rows['amount'].sum():,.0f}**. The dataset records **{len(mp_dupes):,} later exact duplicate copies** across **{duplicate_groups:,} duplicate group(s)**.")
    if not mp_dupes.empty:
        st.warning("Duplicate records are repeated entries in this file, not proof that money was paid twice. Check the original sanction order and implementing-agency records.")
    mp_cols = [c for c in ["WORK", "STATE", "CONSTITUENCY", "RECOMMENDED DATE", "ALLOCATION AMOUNT", "IDA APPROVAL", "STATUS", "duplicate_role", "duplicate_group_size"] if c in mp_rows.columns]
    with st.expander(f"View all {len(mp_rows):,} records associated with this MP", expanded=False):
        st.dataframe(mp_rows[mp_cols], width="stretch", hide_index=True, height=360)

    st.download_button("⬇️ Download scorecard", page, f"scorecard_{idx}.html", "text/html")
