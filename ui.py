"""Dashboard pages: side menu layout, filters, summary cards and project table."""
import html
import re
import requests
from difflib import SequenceMatcher

import numpy as np
import plotly.express as px
import streamlit as st

from command_centre import command_centre
from photo_check import photo_panel
from scorecard import scorecard
from investigation import search_mp_names

PAGES = ["📊 Dashboard", "🗺️ State risk view", "🔔 Alerts", "🤖 AI insights", "👤 MP investigation", "📄 Reports", "📷 Photo check", "🔬 Detailed analysis", "🛡️ Nigrani Copilot"]
CSS = """<style>
.stApp{background:#f5f7fc;color:#172033}
.block-container{padding-top:2rem;padding-bottom:3rem;max-width:1500px}
[data-testid="stHeader"]{background:transparent}
[data-testid="stToolbar"],[data-testid="stDecoration"]{display:none}
[data-testid="stSidebarCollapsedControl"]{visibility:visible!important;display:flex!important;opacity:1!important}
[data-testid="stSidebarCollapsedControl"] button{background:#142653!important;border:2px solid #f3f6ff!important;border-radius:10px!important;color:#fff!important}
[data-testid="stSidebarCollapsedControl"] svg{fill:#fff!important;stroke:#fff!important}
[data-testid="stSidebar"] [data-testid="stSidebarContent"]{padding-top:1rem}
/* Sidebar: force readable high-contrast text across Streamlit versions. */
[data-testid="stSidebar"]{background:linear-gradient(180deg,#101d46 0%,#1b2d64 100%)}
[data-testid="stSidebar"] *{color:#f3f6ff}
[data-testid="stSidebar"] [data-testid="stWidgetLabel"] p,
[data-testid="stSidebar"] [data-testid="stMarkdownContainer"] p,
[data-testid="stSidebar"] label p{color:#f3f6ff!important}
[data-testid="stSidebar"] [role="radiogroup"]{gap:7px}
[data-testid="stSidebar"] [role="radiogroup"] label{background:transparent;border-radius:11px;padding:9px 12px;min-height:42px}
[data-testid="stSidebar"] [role="radiogroup"] label p{color:#f3f6ff!important;font-size:0.98rem;font-weight:550}
[data-testid="stSidebar"] [role="radiogroup"] label:has(input:checked){background:#f08a24}
[data-testid="stSidebar"] [role="radiogroup"] label:has(input:checked) p{color:#fff!important;font-weight:750}
[data-testid="stSidebar"] [data-testid="stExpander"]{background:#fff;border:1px solid #dce2ef;border-radius:14px}
[data-testid="stSidebar"] [data-testid="stExpander"] *{color:#18233b!important}
[data-testid="stSidebar"] [data-testid="stFileUploaderDropzone"]{background:#f7f8fc}
[data-testid="stVerticalBlockBorderWrapper"],[data-testid="stDataFrame"],[data-testid="stPlotlyChart"]{border-radius:14px}
[data-testid="stMetric"]{background:#fff;border:1px solid #e3e8f2;border-radius:14px;padding:14px 16px;box-shadow:0 3px 12px #1b2a590a}
[data-testid="stMetricLabel"] p{font-size:.88rem;color:#5b6475}
[data-testid="stMetricValue"]{font-weight:750;color:#15264d}
.hero{background:linear-gradient(120deg,#13225a,#3949ab);color:#fff;border-radius:20px;padding:24px 30px;border-bottom:6px solid;border-image:linear-gradient(90deg,#ff9933 33%,#fff 33% 66%,#138808 66%) 1;margin-bottom:8px}
.hero h1{color:#fff;margin:0;padding:0;font-size:2rem}
.cards{display:flex;gap:14px;flex-wrap:wrap;margin:6px 0 14px}
.kpi{flex:1;min-width:170px;border-radius:16px;padding:18px 20px;color:#fff;box-shadow:0 8px 22px #1b2a5926}
.kpi b{display:block;font-size:1.7rem}
</style>"""


def dashboard(data, scope):
    st.markdown(f"<div class='hero'><h1>🛡️ MPLAD AI Guardian</h1>Risk intelligence for MPLADS works · "
                f"📍 {html.escape(scope)}</div>", unsafe_allow_html=True)
    with st.container(border=True):
        a, b, c, d, e, f = st.columns([1.25, 1, 1, 1, 1, 1.2])
        q = a.text_input("Search work / authority", key="general_project_search")
        state = b.selectbox("State", ["All states"] + sorted(data["state"].unique()))
        status = c.selectbox("Status", ["All statuses"] + sorted(data["status"].unique()))
        level = d.selectbox("Risk level", ["All risk levels", "High", "Medium", "Low", "No flag"])
        source = e.selectbox("Flag source", ["All sources", "Rule", "Rule + AI", "AI only"])
        mp_prefix = f.text_input("MP name starts with", placeholder="Type N, A, S…", key="mp_prefix_search").strip().casefold()
        all_mps = sorted(data["MP NAME"].dropna().astype(str).unique(), key=str.casefold)
        matching_mps = [name for name in all_mps if name.casefold().startswith(mp_prefix)] if mp_prefix else all_mps
        chosen_mp = st.selectbox("Matching MP names", ["All matching MPs"] + matching_mps,
                                 key="mp_prefix_result", help="Type one or more starting letters above; this list updates to matching MP names.")
    view = data.assign(level=np.select([data["risk_score"] >= 70, data["risk_score"] >= 35, data["risk_score"] > 0],
                                       ["High", "Medium", "Low"], "No flag"))
    if "IDA" not in view.columns:
        view["IDA"] = ""
    if state != "All states":
        view = view[view["state"] == state]
    if status != "All statuses":
        view = view[view["status"] == status]
    if source != "All sources":
        view = view[view["source"] == source]
    if mp_prefix:
        view = view[view["MP NAME"].astype(str).str.casefold().str.startswith(mp_prefix)]
    if chosen_mp != "All matching MPs":
        view = view[view["MP NAME"].eq(chosen_mp)]
    if level != "All risk levels":
        view = view[view["level"] == level]
    if q:
        text = view["MP NAME"] + " " + view["IDA"] + " " + view["WORK"]
        view = view[text.str.contains(q, case=False, regex=False)]
    approved = view.loc[view["approval"].str.contains("approved", case=False), "amount"].sum()
    items = [("🏛️ Recommendations", f"{len(view):,}", "#3b5bdb,#5c7cfa"),
             ("💰 Recommended", f"₹{view['amount'].sum() / 1e7:,.2f} Cr", "#0b7285,#15aabf"),
             ("✅ IDA approved", f"₹{approved / 1e7:,.2f} Cr", "#2b8a3e,#40c057"),
             ("⚠️ High risk", f"{int((view['level'] == 'High').sum()):,}", "#c92a2a,#fa5252"),
             ("🔔 Flagged", f"{int((view['flag_count'] > 0).sum()):,}", "#d9480f,#ff922b")]
    st.markdown("<div class='cards'>" + "".join(
        f"<div class='kpi' style='background:linear-gradient(135deg,{g})'>{t}<b>{v}</b></div>"
        for t, v, g in items) + "</div>", unsafe_allow_html=True)
    flagged = view[view["flag_count"] > 0]
    if not view.empty:
        left, right = st.columns([1, 2])
        # Include unflagged rows: green means no configured review signal was triggered.
        risk_order = ["High", "Medium", "Low", "No flag"]
        risk_counts = (view["level"].value_counts().reindex(risk_order, fill_value=0)
                       .rename_axis("Risk level").reset_index(name="Records"))
        risk_counts = risk_counts[risk_counts["Records"] > 0]
        pie = px.pie(risk_counts, names="Risk level", values="Records", hole=0.62,
                     title="Risk distribution across all records", color="Risk level",
                     category_orders={"Risk level": risk_order},
                     color_discrete_map={"High": "#e03131", "Medium": "#f08c00",
                                         "Low": "#fab005", "No flag": "#2f9e44"})
        pie.update_traces(textposition="inside", textinfo="percent+label",
                          hovertemplate="%{label}: %{value:,} records (%{percent})<extra></extra>")
        pie.update_layout(height=340, margin=dict(t=55, b=10, l=10, r=10), legend_title_text="Screening result")
        left.plotly_chart(pie, width="stretch")
        if not flagged.empty:
            top = flagged.groupby("state").size().nlargest(8).rename("records").reset_index()
            bar = px.bar(top, x="state", y="records", title="States with most flagged records",
                         color="records", color_continuous_scale=["#91a7ff", "#283593"])
            bar.update_layout(height=340, margin=dict(t=55, b=10, l=10, r=10), coloraxis_showscale=False, xaxis_title=None)
            right.plotly_chart(bar, width="stretch")
        else:
            right.info("No records match the configured review signals in the current filter.")
    st.subheader("All projects")
    table = view.sort_values(["risk_score", "amount"], ascending=False).head(500)
    table = table.assign(ID=table.index, WORK=table["WORK"].str.removeprefix("NA - "), Risk=table["level"].map(
        {"High": "🔴 High", "Medium": "🟠 Medium", "Low": "🟡 Low", "No flag": "🟢 None"}))
    if "duplicate_role" in table.columns:
        table.loc[table["duplicate_role"] == "Original / reference", "Risk"] = "🟢 Original"
    n = st.session_state.get("table_n", 0)
    display_cols = ["Risk", "duplicate_role", "source", "ai_score", "state", "IDA", "WORK", "amount", "recommended_date", "status", "why", "ID"]
    display_cols = [c for c in display_cols if c in table.columns]
    shown = table[display_cols].rename(columns={"duplicate_role": "Record relationship"})
    tint = {"High": "#ffe3e3", "Medium": "#fff3bf", "Low": "#fff9db"}
    shown = shown.style.apply(lambda row: [f"background-color: {tint.get(row['Risk'].split()[-1], '')}"
                                           if c == "Risk" else "" for c in row.index], axis=1)
    picked = st.dataframe(shown,
                 width="stretch", height=480, hide_index=True, on_select="rerun", selection_mode="single-row", key=f"projects_{n}", column_config={
                     "state": "State", "source": "Flag source",
                     "Record relationship": st.column_config.TextColumn("Record relationship", width="medium"),
                     "ai_score": st.column_config.ProgressColumn("AI unusualness", min_value=0, max_value=100, format="%d"),
                     "IDA": st.column_config.TextColumn("District authority", width="medium"),
                     "WORK": st.column_config.TextColumn("Project description", width="medium"),
                     "amount": st.column_config.NumberColumn("Amount (₹)", format="localized"),
                     "recommended_date": st.column_config.DateColumn("Recommended", format="DD MMM YYYY"),
                     "status": "Status", "why": "Why flagged"})
    st.caption("Exact repeated rows are grouped as one green original/reference record and red high-risk duplicate copies. Similar project descriptions at different locations are not automatically treated as duplicates.")
    st.caption(f"Showing {len(table):,} of {len(view):,}, highest risk first. Tick the box beside a row to open its scorecard.")
    if picked.selection.rows:
        st.session_state["record"] = table.index[picked.selection.rows[0]]
        st.rerun()


def ai_insights(data):
    st.header("🤖 What the AI adds")
    st.write("An **Isolation Forest** (unsupervised machine learning) marks the most unusual 2% of amounts. "
             "The other checks are fixed rules.")
    a, b, c = st.columns(3)
    a.metric("Marked by AI", f"{int(data['ml_flag'].sum()):,}", border=True)
    b.metric("Caught only by AI", f"{int((data['source'] == 'AI only').sum()):,}", border=True)
    c.metric("Rule and AI agree", f"{int((data['source'] == 'Rule + AI').sum()):,}", border=True)
    only = data[data["source"] == "AI only"].sort_values(["ai_score", "amount"], ascending=False).head(100)
    st.subheader("Records the rules missed")
    st.dataframe(only[["ai_score", "state", "work", "amount"]], width="stretch", hide_index=True,
                 column_config={"ai_score": "AI unusualness", "state": "State", "work": "Work",
                                "amount": st.column_config.NumberColumn("Amount (₹)", format="localized")})
    st.subheader("Inputs and limits")
    st.markdown("- **Inputs:** the amount, and how it compares with the median for the same work, state and category.\n"
                "- **Score:** a rank from 0 to 100 among all records. It is not a probability of fraud.\n"
                "- **Limits:** there are no confirmed fraud labels, so accuracy is not measured. "
                "The 2% cut-off is a setting chosen by the team.")



@st.cache_data(ttl=86400, show_spinner=False)
def lookup_mp_photo(mp_name):
    """Find a likely matching public MP portrait from Wikipedia; return URL and source URL.

    A conservative title-match check prevents showing a random person's photograph.
    The official Sansad directory remains the authoritative profile directory.
    """
    if not mp_name:
        return None, None
    clean = re.sub(r"^(shri|smt\.?|dr\.?|prof\.?|thiru|sri)\s+", "", str(mp_name).strip(), flags=re.I)
    clean = re.sub(r"\s+", " ", clean).strip(" ,.")
    headers = {"User-Agent": "NigraniAIGuardian/1.0 (MP profile image lookup)"}
    try:
        search = requests.get(
            "https://en.wikipedia.org/w/api.php",
            params={"action":"query", "list":"search", "srsearch":f'"{clean}" Indian politician MP', "srlimit":6, "format":"json"},
            headers=headers, timeout=5
        )
        search.raise_for_status()
        hits = search.json().get("query", {}).get("search", [])
        wanted = re.sub(r"[^a-z0-9 ]", "", clean.lower())
        candidates = []
        for hit in hits:
            title = hit.get("title", "")
            normalized = re.sub(r"[^a-z0-9 ]", "", title.lower())
            score = SequenceMatcher(None, wanted, normalized).ratio()
            # Token overlap helps when Wikipedia titles include a middle name or suffix.
            wt, ht = set(wanted.split()), set(normalized.split())
            overlap = len(wt & ht) / max(1, len(wt))
            candidates.append((max(score, overlap), hit))
        candidates.sort(key=lambda x: x[0], reverse=True)
        if not candidates or candidates[0][0] < 0.55:
            return None, None
        best = candidates[0][1]
        detail = requests.get(
            "https://en.wikipedia.org/w/api.php",
            params={"action":"query", "prop":"pageimages|info", "titles":best["title"], "piprop":"thumbnail", "pithumbsize":500, "inprop":"url", "format":"json"},
            headers=headers, timeout=5
        )
        detail.raise_for_status()
        pages = detail.json().get("query", {}).get("pages", {})
        page = next(iter(pages.values()), {})
        image_url = page.get("thumbnail", {}).get("source")
        page_url = page.get("fullurl") or ("https://en.wikipedia.org/wiki/" + best["title"].replace(" ", "_"))
        return image_url, page_url
    except Exception:
        return None, None


def mp_investigation(data):
    """Search MPs by live prefix and open an evidence-grounded investigation profile."""
    st.header("👤 MP investigation")
    st.caption("Type the first letter(s) of an MP name. The matching list updates immediately.")
    source_names = data["MP NAME"].fillna("").astype(str).str.strip()
    names = sorted({name for name in source_names if name}, key=str.casefold)
    prefix = st.text_input("🔎 Search MP name", placeholder="Type N, Na, Nar…", key="mp_directory_prefix").strip()
    top_a, top_b = st.columns([1, 2])
    top_a.metric("MP names in dataset", f"{len(names):,}")
    matches = search_mp_names(names, prefix)
    top_b.metric("Matching names", f"{len(matches):,}")
    if prefix:
        st.markdown(f"**Names beginning with “{html.escape(prefix)}”**")
    if not matches:
        st.warning("No MP name starts with that text. Try fewer letters or check spelling.")
        return
    preview = matches[:12]
    st.caption("Matching MP names" + (" · showing first 12" if len(matches) > 12 else ""))
    st.write(" · ".join(preview))
    chosen = st.selectbox("Open MP investigation profile", matches, key="mp_directory_choice")
    rows = data[source_names.eq(chosen)].copy()

    # MP portrait/profile card. Images are cached for 24 hours and fall back
    # gracefully when a reliable public portrait cannot be found.
    photo_url, photo_page = lookup_mp_photo(chosen)
    profile_photo_col, profile_info_col = st.columns([1, 4], vertical_alignment="center")
    with profile_photo_col:
        if photo_url:
            st.image(photo_url, width=150, caption="Public profile photo")
        else:
            initials = "".join(part[0] for part in str(chosen).split()[:2] if part).upper() or "MP"
            st.markdown(
                f"<div style='width:150px;height:150px;border-radius:18px;background:linear-gradient(135deg,#172b66,#526bd3);color:white;display:flex;align-items:center;justify-content:center;font-size:42px;font-weight:800'>{html.escape(initials)}</div>",
                unsafe_allow_html=True
            )
    with profile_info_col:
        st.subheader(chosen)
        states = ", ".join(sorted(rows["STATE"].dropna().astype(str).unique())) if "STATE" in rows else "Not available"
        constituencies = ", ".join(sorted(rows["CONSTITUENCY"].dropna().astype(str).unique())[:3]) if "CONSTITUENCY" in rows else "Not available"
        st.write(f"**State:** {states or 'Not available'}  \n**Constituency:** {constituencies or 'Not available'}")
        if photo_page:
            st.caption("Photo source: Wikipedia · "+photo_page)
        else:
            st.caption("No confidently matched public portrait found. Showing initials instead.")
        st.caption("Official member directory: https://sansad.in/ls/members")

    dupes = rows[rows["duplicate_record"].astype(bool)] if "duplicate_record" in rows else rows.iloc[0:0]
    groups = sorted(dupes["duplicate_group_id"].dropna().unique().tolist()) if "duplicate_group_id" in dupes else []
    k1,k2,k3,k4,k5 = st.columns(5)
    k1.metric("Recommendations", f"{len(rows):,}")
    k2.metric("Recommended amount", f"₹{rows['amount'].sum()/1e7:,.2f} Cr")
    k3.metric("Duplicate copies", f"{len(dupes):,}")
    k4.metric("Duplicate groups", f"{len(groups):,}")
    k5.metric("States / UTs", f"{rows['STATE'].nunique() if 'STATE' in rows else 0:,}")
    st.divider()
    st.subheader("Evidence summary")
    if len(dupes):
        st.warning(f"The dataset contains {len(dupes):,} later exact-match duplicate copies for this MP, across {len(groups):,} duplicate group(s). These are repeated entries in the file, not proof of duplicate sanction or payment.")
    else:
        st.success("No later exact-match duplicate copies were detected for this MP under the current exact-match rule.")
    if rows["recommended_date"].notna().any():
        st.write(f"Records span **{rows['recommended_date'].min():%d %b %Y}** to **{rows['recommended_date'].max():%d %b %Y}** in the supplied dataset.")
    left,right=st.columns(2)
    with left:
        st.markdown("**Work status breakdown**")
        st.dataframe(rows["status"].value_counts().rename_axis("Status").reset_index(name="Records"),width="stretch",hide_index=True)
    with right:
        st.markdown("**IDA approval breakdown**")
        st.dataframe(rows["approval"].value_counts().rename_axis("IDA approval").reset_index(name="Records"),width="stretch",hide_index=True)
    if groups:
        st.subheader("🚨 Duplicate investigation — original vs repeated entries")
        def group_label(gid):
            g=data[data["duplicate_group_id"].eq(gid)]
            first=g[g["duplicate_role"].eq("Original / reference")].iloc[0]
            return f"Group {gid} · {len(g)} rows · {first['state']} · ₹{first['amount']:,.0f} · {str(first['work'])[:65]}"
        gid=st.selectbox("Choose a duplicate group",groups,format_func=group_label,key="mp_duplicate_group")
        group_rows=data[data["duplicate_group_id"].eq(gid)].copy()
        group_rows["_sequence"]=np.where(group_rows["duplicate_role"].eq("Original / reference"),0,1)
        group_rows=group_rows.sort_values(["_sequence","recommended_date"],kind="stable").drop(columns="_sequence")
        reference=group_rows[group_rows["duplicate_role"].eq("Original / reference")].iloc[0]
        copies=group_rows[group_rows["duplicate_role"].eq("Duplicate copy")]
        st.error(f"AI/rule finding: {len(copies):,} later row(s) exactly repeat the reference entry. The group contains {len(group_rows):,} rows in total.")
        st.markdown("**Original/reference work found in the dataset**")
        st.success(f"**{reference['WORK']}**")
        st.write(f"**MP:** {reference['MP NAME']} · **State:** {reference['STATE']} · **Constituency:** {reference.get('CONSTITUENCY','')}  \n**Location:** {reference.get('BLOCK','')} / {reference.get('VILLAGE','')} · **Authority:** {reference.get('IDA','')}  \n**Recommended date:** {reference.get('RECOMMENDED DATE','')} · **Amount:** ₹{reference['amount']:,.0f}  \n**Approval:** {reference['IDA APPROVAL']} · **Status:** {reference['STATUS']}")
        st.markdown("**Why this was flagged**")
        st.write("The matching rule found identical MP, work description, state, constituency, block, village, recommendation date, city, ward, implementing authority and amount. The first row is displayed as the reference; later matching rows are marked as duplicate copies.")
        st.markdown("**Original and duplicate rows side by side**")
        fields=[c for c in ["MP NAME","WORK","STATE","CONSTITUENCY","BLOCK","VILLAGE","RECOMMENDED DATE","ALLOCATION AMOUNT","IDA","IDA APPROVAL","STATUS","duplicate_role"] if c in group_rows]
        st.dataframe(group_rows[fields],width="stretch",hide_index=True)
        st.markdown("**Auditor verification checklist**")
        st.write("1. Retrieve the original sanction order / recommendation ID.  2. Compare the project site and implementing agency.  3. Check whether the repeated row is a data-entry duplicate, correction or separate phase.  4. Verify vendor bills and payment records before concluding that public money was paid twice.")
    st.subheader("All recommendations associated with this MP")
    cols=[c for c in ["MP NAME","WORK","STATE","CONSTITUENCY","BLOCK","VILLAGE","RECOMMENDED DATE","ALLOCATION AMOUNT","IDA APPROVAL","STATUS","duplicate_role","duplicate_group_size","risk_score","why"] if c in rows]
    # Sort the full MP result before selecting display columns. The normalized
    # recommended_date field is intentionally not part of the visible table.
    sort_cols = [c for c in ["risk_score", "recommended_date"] if c in rows.columns]
    sort_ascending = [False] * len(sort_cols)
    sorted_rows = rows.sort_values(sort_cols, ascending=sort_ascending) if sort_cols else rows
    st.dataframe(sorted_rows[cols],width="stretch",hide_index=True,height=420)
    st.download_button("Download this MP's investigation data",rows.to_csv(index=False).encode("utf-8-sig"),file_name=f"mp_investigation_{chosen.lower().replace(' ','_')}.csv",mime="text/csv")


def close_scorecard():
    st.session_state.pop("record", None)
    st.session_state["table_n"] = st.session_state.get("table_n", 0) + 1


def render(page, data, scope, signals):
    if page == PAGES[0]:
        record = st.session_state.get("record")
        if record in data.index:
            st.button("← Back to dashboard", on_click=close_scorecard)
            scorecard(data, record, signals)
        else:
            dashboard(data, scope)
    elif page == PAGES[1]:
        st.header("State risk view")
        st.caption("Compare every state and Union Territory using the same measures. Small states remain visible in the table and can be explored individually.")
        state_data = data.copy()
        state_data["state"] = state_data["state"].fillna("Unknown").astype(str).str.strip()
        state_data = state_data[state_data["state"].ne("")]
        state_data["flagged"] = state_data["flag_count"].fillna(0).gt(0)
        by = state_data.groupby("state", as_index=False).agg(
            records=("flagged", "size"), flagged=("flagged", "sum"),
            recommended_amount=("amount", "sum"), pending_45_plus=("pending_old_flag", "sum"))
        by["flagged_share"] = (100 * by["flagged"] / by["records"].clip(lower=1)).round(1)
        by["pending_share"] = (100 * by["pending_45_plus"] / by["records"].clip(lower=1)).round(1)

        pick_col, note_col = st.columns([1, 2])
        with pick_col:
            chosen_state = st.selectbox("Explore a state / UT", sorted(by["state"].tolist()), key="state_risk_select")
        with note_col:
            st.info("A review flag is a screening signal, not evidence of fraud. Check the record count before comparing percentages.")
        selected = by.loc[by["state"].eq(chosen_state)].iloc[0]
        state_rows = state_data[state_data["state"].eq(chosen_state)]

        k1, k2, k3, k4, k5 = st.columns(5)
        k1.metric("Recommendations", f"{int(selected['records']):,}")
        k2.metric("Review-flagged records", f"{int(selected['flagged']):,}")
        k3.metric("Flagged share", f"{selected['flagged_share']:.1f}%")
        k4.metric("Pending 45+ days", f"{int(selected['pending_45_plus']):,}")
        k5.metric("Recommended amount", f"₹{selected['recommended_amount']/1e7:,.2f} Cr")
        st.caption("Pending age is measured to the latest recommendation date in this dataset; it is not a live status feed.")

        st.subheader("State comparison — flagged share")
        order = by.sort_values(["flagged_share", "records"], ascending=[True, True])
        fig = px.bar(order, x="flagged_share", y="state", orientation="h", text="flagged_share",
                     labels={"flagged_share":"Records with review flags (%)", "state":"State / UT"},
                     hover_data={"records":True, "flagged":True, "recommended_amount":":,.0f"},
                     color="flagged_share", color_continuous_scale=["#9bbcf2", "#174ea6"])
        fig.update_traces(texttemplate="%{text:.1f}%", textposition="outside", cliponaxis=False)
        fig.update_layout(height=max(650, 34 * len(order) + 120), margin=dict(l=20, r=70, t=20, b=45),
                          xaxis_range=[0, max(10, float(order["flagged_share"].max()) * 1.2)],
                          yaxis_title=None, xaxis_title="Share of records with review flags (%)",
                          coloraxis_showscale=False, paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                          font=dict(color="#263247"), bargap=0.22)
        st.plotly_chart(fig, width="stretch", config={"displayModeBar":False})

        st.subheader(f"{chosen_state} — records requiring review")
        state_flagged = state_rows[state_rows["flagged"]].copy().sort_values(["risk_score", "amount"], ascending=False)
        if state_flagged.empty:
            st.success("No records in this state currently match the configured review signals.")
        else:
            keep = [c for c in ["MP NAME", "WORK", "CONSTITUENCY", "BLOCK", "VILLAGE", "RECOMMENDED DATE", "ALLOCATION AMOUNT", "STATUS", "risk_score", "why"] if c in state_flagged.columns]
            st.dataframe(state_flagged[keep], width="stretch", hide_index=True, height=360)
            st.download_button("Download this state's review list", state_flagged.to_csv(index=False).encode("utf-8-sig"),
                               file_name=f"{chosen_state.lower().replace(' ', '_')}_review.csv", mime="text/csv")

        st.subheader("All states and UTs — searchable comparison")
        table = by.sort_values(["flagged_share", "records"], ascending=[False, False]).copy()
        table["recommended_amount"] = table["recommended_amount"].round(0)
        st.dataframe(table, width="stretch", hide_index=True, height=460, column_config={
            "state":st.column_config.TextColumn("State / UT", width="large"),
            "records":st.column_config.NumberColumn("Recommendations", format="localized"),
            "flagged":st.column_config.NumberColumn("Review-flagged", format="localized"),
            "flagged_share":st.column_config.NumberColumn("Flagged share", format="%.1f%%"),
            "recommended_amount":st.column_config.NumberColumn("Recommended amount (₹)", format="localized"),
            "pending_45_plus":st.column_config.NumberColumn("Pending 45+ days", format="localized"),
            "pending_share":st.column_config.NumberColumn("Pending share", format="%.1f%%")})
        st.caption("Percentages can be unstable for states with very few records. Use the counts and inspect individual recommendations before drawing conclusions.")
    elif page == PAGES[2]:
        command_centre(data, scope)
    elif page == PAGES[3]:
        ai_insights(data)
    elif page == PAGES[4]:
        mp_investigation(data)
    elif page == PAGES[5]:
        st.header("Reports")
        st.download_button("Download flagged records", data[data["flag_count"] > 0].to_csv(index=False)
                           .encode("utf-8-sig"), "flagged_records.csv", "text/csv")
        st.download_button("Download all records", data.to_csv(index=False).encode("utf-8-sig"),
                           "all_records.csv", "text/csv")
    else:
        photo_panel()
    st.sidebar.info("**Decision support only.** Risk flags highlight records for human review. "
                    "They are not proof of fraud.")
