import streamlit as st
import pandas as pd
import numpy as np
import plotly.express as px
from pathlib import Path
from io import BytesIO
from ui import CSS, PAGES, render
from command_centre import command_centre, role_filter
from photo_check import photo_panel
from ai_review import review_panel
from copilot import copilot_panel
from detector import prepare, SIGNALS
from upgrades import VIEWS, tag
from more import MORE
VIEWS.update(MORE)

st.set_page_config(page_title="MPLAD AI Guardian", page_icon="🛡️", layout="wide", initial_sidebar_state="collapsed")
DATA_PATH = Path(__file__).parent / "data" / "MPLADS.csv"
import os
KEY = Path(__file__).parent / "investigator_key.txt"
if KEY.exists(): os.environ.setdefault("NIGRANI_INVESTIGATOR_KEY", KEY.read_text().strip())

@st.cache_data
def load_bundled(path):
    return read_mplads(Path(path))

LIMITS_PATH = DATA_PATH.parent / "allocated_limit_for_mps.csv"

def read_mplads(source):
    """Read the supplied semicolon CSV and ordinary comma CSV uploads."""
    if isinstance(source, (str, Path)):
        # The bundled MPLADS file is semicolon-delimited. Sniff uploaded files separately.
        return pd.read_csv(source, sep=";", dtype=str, encoding="utf-8-sig", on_bad_lines="warn", low_memory=False)
    raw = source.getvalue()
    try:
        frame = pd.read_csv(BytesIO(raw), sep=None, engine="python", dtype=str, encoding="utf-8-sig", on_bad_lines="warn")
        if len(frame.columns) == 1:
            frame = pd.read_csv(BytesIO(raw), sep=";", dtype=str, encoding="utf-8-sig", on_bad_lines="warn")
        return frame
    except Exception:
        return pd.read_csv(BytesIO(raw), sep=";", dtype=str, encoding="utf-8-sig", on_bad_lines="warn")

@st.cache_data(show_spinner="Screening records...")
def cached_prepare(raw):
    return prepare(raw)


st.markdown(CSS, unsafe_allow_html=True)

# Reliable navigation: use Streamlit's native popover as a visible menu drawer.
# This avoids trying to manipulate the sidebar's internal DOM/CSS, which varies
# across Streamlit versions and can leave the sidebar permanently collapsed.
if "nigrani_selected_page" not in st.session_state:
    st.session_state.nigrani_selected_page = PAGES[0]

upload = None
menu_col, status_col = st.columns([1, 5])
with menu_col:
    with st.popover("☰  OPEN MENU", use_container_width=True):
        st.markdown("### 🛡️ Nigrani navigation")
        st.radio(
            "Choose a section",
            PAGES + list(VIEWS),
            key="nigrani_selected_page",
            label_visibility="collapsed",
        )
        st.divider()
        upload = st.file_uploader("Upload MPLADS CSV", type=["csv"], key="mplads_upload")
        st.caption("No upload needed — the included dataset loads automatically.")
with status_col:
    st.caption("Select ☰ OPEN MENU to navigate between Dashboard, MP Investigation, Reports and Nigrani Copilot.")

page = st.session_state.nigrani_selected_page

if not upload:
    # Ship a frictionless demo: judges can open the app without first finding/uploading a file.
    if DATA_PATH.exists():
        raw = load_bundled(str(DATA_PATH))
        dataset_label = "Bundled MPLADS.csv (included dataset)"
    else:
        st.markdown("<div class='hero'><h1>🛡️ MPLAD AI Guardian</h1>Risk intelligence for MPLADS works</div>",
                    unsafe_allow_html=True)
        st.error("No bundled dataset found. Upload your MPLADS CSV under Data upload.")
        st.stop()
else:
    try:
        raw = read_mplads(upload)
        dataset_label = upload.name
    except Exception as exc:
        st.error(f"Could not load dataset: {exc}")
        st.stop()

try:
    data = cached_prepare(raw)
except Exception as exc:
    st.error(f"Could not prepare dataset: {exc}")
    st.stop()

data, scope = role_filter(data)
st.caption(f"Dataset: {dataset_label} · {len(data):,} records in view")

if page == "🛡️ Nigrani Copilot":
    copilot_panel(data, scope, dataset_label)
    st.stop()

if page in VIEWS:
    st.header(page)
    VIEWS[page](tag(data))
    st.stop()

render(page, data, scope, SIGNALS)
st.stop()

st.title("🛡️ MPLAD AI Guardian")
st.caption("MPLADS work recommendation monitoring · anomaly screening MVP")
st.warning(
    "Data limitation: this file records recommended allocation amounts and workflow status, "
    "not actual expenditure/vendor payments. Flags are audit leads, not proof of fraud."
)

st.caption(f"Dataset: {dataset_label} · {len(data):,} records · {data['recommended_date'].min().date() if data['recommended_date'].notna().any() else 'date unavailable'} to {data['recommended_date'].max().date() if data['recommended_date'].notna().any() else 'date unavailable'}")
total = data["amount"].sum()
pending = data["approval"].str.contains("pending", case=False, na=False).sum()
sanctioned = data["status"].str.fullmatch("Sanctioned", case=False, na=False).sum()
completed = data["status"].str.fullmatch("Completed", case=False, na=False).sum()
flagged = (data["flag_count"] > 0).sum()

m1,m2,m3,m4,m5 = st.columns(5)
m1.metric("Work recommendations", f"{len(data):,}")
m2.metric("Recommended amount", f"₹{total:,.0f}")
m3.metric("Approval pending", f"{pending:,}", help=f"{int(data['pending_old_flag'].sum()):,} are 45+ days old as of the latest date in the data")
m4.metric("Sanctioned", f"{sanctioned:,}")
m5.metric("Records with review flags", f"{flagged:,}")

tab0, tab1, tab2, tab6, tab5, tab3, tab4, tab7 = st.tabs(["🎯 Command centre", "📊 Overview", "🚩 Risk screening", "⏱️ Slow offices", "🏛️ Constituency limits", "🔎 Work explorer", "📥 Export", "📷 Photo check"])

with tab0:
    command_centre(data, scope)

with tab1:
    c1,c2 = st.columns(2)
    state_amount = data.groupby("state", as_index=False)["amount"].sum().sort_values("amount", ascending=False)
    status_counts = data["status"].value_counts().rename_axis("status").reset_index(name="records")
    with c1:
        st.subheader("Recommended amount by state")
        st.plotly_chart(px.bar(state_amount.head(15), x="amount", y="state", orientation="h",
            labels={"amount":"Recommended amount (₹)", "state":"State"}), width="stretch")
    with c2:
        st.subheader("Work status distribution")
        st.plotly_chart(px.bar(status_counts, x="status", y="records",
            labels={"status":"Status", "records":"Number of records"}), width="stretch")
    c3,c4 = st.columns(2)
    with c3:
        st.subheader("IDA approval workflow")
        approval_counts = data["approval"].value_counts().rename_axis("approval").reset_index(name="records")
        st.plotly_chart(px.pie(approval_counts, names="approval", values="records"), width="stretch")
    with c4:
        st.subheader("Recommendations over time")
        monthly = data.dropna(subset=["recommended_date"]).assign(month=lambda x: x["recommended_date"].dt.to_period("M").astype(str)).groupby("month", as_index=False).size()
        st.plotly_chart(px.line(monthly, x="month", y="size", markers=True,
            labels={"month":"Month", "size":"Recommendations"}), width="stretch")
    st.subheader("Largest recommended amounts")
    show_cols = ["MP NAME","WORK","STATE","CONSTITUENCY","RECOMMENDED DATE","ALLOCATION AMOUNT","IDA APPROVAL","STATUS"]
    st.dataframe(data.sort_values("amount", ascending=False)[show_cols].head(25), width="stretch", hide_index=True)

with tab2:
    st.subheader("Rule-based review signals")
    st.caption("These are five transparent rules plus one machine-learning signal (Isolation Forest). None is a fraud verdict.")
    rules = ["Same MP, work, location, implementing agency, date and amount.",
             "At least ₹10 lakh and ≥3× median for the same work description (minimum 10 records).",
             "Allocation amount is zero or not numeric.",
             "Isolation Forest marks the most unusual 2% by amount against work, state and category peers."]
    rules += ["Description mentions repair, maintenance, residential, commercial or religious terms.",
              "3 or more records with the same MP, village, work, amount and month."]
    flag_summary = pd.DataFrame([{"Signal": label, "Records": int(data[col].sum()), "Score": weight, "Rule": rule}
                                 for (label, (col, weight)), rule in zip(SIGNALS.items(), rules)])
    st.dataframe(flag_summary, width="stretch", hide_index=True)
    flagged_rows = data[data["flag_count"] > 0].copy()
    st.metric("Total records requiring a closer look", f"{len(flagged_rows):,}")
    selected_flag = st.multiselect("Filter by signal", list(SIGNALS))
    if selected_flag:
        flagged_rows = flagged_rows[flagged_rows[[SIGNALS[x][0] for x in selected_flag]].any(axis=1)]
    cols = ["MP NAME","WORK","STATE","CONSTITUENCY","BLOCK","VILLAGE","RECOMMENDED DATE","ALLOCATION AMOUNT","IDA APPROVAL","STATUS","risk_score","risk_flags","why"]
    st.dataframe(flagged_rows.sort_values(["risk_score","amount"], ascending=False)[cols], width="stretch", hide_index=True)

    review_panel(data, flagged_rows)

    st.subheader("Approval backlog (tracked separately, not a risk flag)")
    backlog = data[data["pending_old_flag"]].groupby("state").size().sort_values(ascending=False).head(15)
    st.caption(f"{int(data['pending_old_flag'].sum()):,} records pending 45+ days as of {data['recommended_date'].max():%d %b %Y}")
    st.bar_chart(backlog)

with tab7:
    photo_panel()

with tab6:
    st.subheader("Which implementing district authorities are slowest?")
    if "IDA" in data.columns:
        e = data.assign(backlog=data["pending_old_flag"],
                        rejected=data["approval"].str.contains("reject", case=False),
                        pending_age=data["age_days"].where(data["pending_old_flag"]))
        offices = e.groupby(["state", "IDA"], as_index=False).agg(records=("WORK", "size"), backlog_share=("backlog", "mean"),
            median_pending_days=("pending_age", "median"), rejection_rate=("rejected", "mean"))
        offices = offices[offices["records"] >= 50].sort_values(["backlog_share", "median_pending_days"], ascending=False)
        offices[["backlog_share", "rejection_rate"]] = (offices[["backlog_share", "rejection_rate"]] * 100).round(1)
        st.caption("Offices with 50+ recommendations. Shares are percentages. Age runs from recommendation date "
                   "to the latest date in the data, a stand-in for the date the office received it.")
        st.dataframe(offices, width="stretch", hide_index=True)
    else:
        st.info("The uploaded file has no IDA column.")

with tab5:
    st.subheader("Lok Sabha: recommended amounts beside MP allocated limits")
    st.warning("Context only, not fund utilisation. The limits file lists different (later-term) MPs "
               "than many of the recommendation records, so the two columns cover different periods.")
    if LIMITS_PATH.exists() and "HOUSE" in data.columns:
        def key(state, seat):
            return (state.astype(str) + seat.astype(str)).str.upper().str.replace(r"\(.*?\)|_[A-Z]{2}\b|[^A-Z]", "", regex=True)
        lim = pd.read_csv(LIMITS_PATH).dropna(subset=["Constituency"])
        lim = lim[lim["State"].notna() & (lim["Sr. No."].astype(str) != "Grand Total")]
        lim["key"] = key(lim["State"], lim["Constituency"])
        lim.columns = [c.strip() for c in lim.columns]
        limit_col = next(c for c in lim.columns if c.startswith("Allocated"))
        ls = data[data["HOUSE"] == "Lok Sabha"]
        ls = ls.assign(key=key(ls["STATE"], ls["CONSTITUENCY"]))
        totals = ls.groupby("key", as_index=False).agg(state=("STATE", "first"), constituency=("CONSTITUENCY", "first"),
            mp_in_records=("MP NAME", "first"), records=("WORK", "size"), recommended=("amount", "sum"))
        both = totals.merge(lim[["key", "Hon'ble Members of Parliaments", limit_col]], on="key", how="left")
        st.caption(f"{both[limit_col].notna().sum()} of {len(both)} constituencies matched")
        st.dataframe(both.drop(columns="key"), width="stretch", hide_index=True)

with tab3:
    st.subheader("Search and filter work recommendations")
    states = ["All"] + sorted(data["state"].unique().tolist())
    statuses = ["All"] + sorted(data["status"].unique().tolist())
    a,b,c = st.columns(3)
    state_filter = a.selectbox("State", states)
    status_filter = b.selectbox("Work status", statuses)
    approval_filter = c.selectbox("IDA approval", ["All"] + sorted(data["approval"].unique().tolist()))
    q = st.text_input("Search MP, work, constituency, block or village")
    view = data.copy()
    if state_filter != "All": view = view[view["state"] == state_filter]
    if status_filter != "All": view = view[view["status"] == status_filter]
    if approval_filter != "All": view = view[view["approval"] == approval_filter]
    if q:
        mask = pd.Series(False, index=view.index)
        for col in ["MP NAME","WORK","CONSTITUENCY","BLOCK","VILLAGE"]:
            if col in view.columns:
                mask |= view[col].str.contains(q, case=False, na=False)
        view = view[mask]
    st.caption(f"{len(view):,} matching records")
    st.dataframe(view[["MP NAME","WORK","STATE","CONSTITUENCY","BLOCK","VILLAGE","RECOMMENDED DATE","ALLOCATION AMOUNT","IDA APPROVAL","STATUS","risk_flags"]],
                 width="stretch", hide_index=True)

with tab4:
    st.subheader("Download analysis outputs")
    cleaned = data.copy()
    st.download_button("⬇️ Download all records with risk flags",
        cleaned.to_csv(index=False).encode("utf-8-sig"), "mplads_analysis_with_flags.csv", "text/csv")
    st.download_button("⬇️ Download flagged records only",
        data[data["flag_count"] > 0].to_csv(index=False).encode("utf-8-sig"), "mplads_flagged_records.csv", "text/csv")
    st.download_button("⬇️ Download state summary",
        data.groupby("state", as_index=False).agg(records=("WORK","size"), recommended_amount=("amount","sum"),
            pending_approval=("pending_old_flag","sum"), flagged_records=("flag_count",lambda s:(s>0).sum()))
            .to_csv(index=False).encode("utf-8-sig"), "mplads_state_summary.csv", "text/csv")

st.divider()
st.subheader("What this dataset supports")
left,right = st.columns(2)
with left:
    st.success("Can screen with this file")
    st.write("- Recommended amount patterns by state, MP and work type\n- Workflow status and IDA approval backlogs\n- Duplicate-looking recommendations\n- Statistically unusual amounts (Isolation Forest)\n- Unusually large amounts compared with similar work descriptions")
with right:
    st.warning("Additional data needed")
    st.write("- Actual expenditure and vendor payments\n- Sanctioned amount vs amount spent\n- Project completion dates and physical progress\n- Contractor identity, bills, invoices and inspection evidence")
st.caption("MPLAD AI Guardian · Hackathon MVP · MPLADS work-recommendation dataset")
