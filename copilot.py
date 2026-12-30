
"""No-API, dataset-grounded Nigrani Copilot for MPLADS."""
import re
import pandas as pd
import streamlit as st

def _money(v):
    return f"₹{float(v):,.0f}"

def _table(df, cols, limit=30):
    keep = [c for c in cols if c in df.columns]
    if df.empty:
        st.info("No matching records were found in the current dataset view.")
    else:
        st.dataframe(df[keep].head(limit), use_container_width=True, hide_index=True)

def _find_mp(data, question):
    names = sorted(data["MP NAME"].dropna().astype(str).unique(), key=len)
    q = question.casefold()
    hits = [n for n in names if n and n.casefold() in q]
    if hits:
        return max(hits, key=len)
    # Support partial names after common phrases.
    m = re.search(r"(?:mp|member|for|of)\s+([a-z][a-z .'-]{2,})", question, re.I)
    if m:
        fragment = m.group(1).strip(" ?.,")
        candidates = [n for n in names if fragment.casefold() in n.casefold()]
        if len(candidates) == 1:
            return candidates[0]
    return None

def _search_records(data, question):
    terms = [x for x in re.findall(r"[A-Za-z][A-Za-z0-9'-]{2,}", question)
             if x.casefold() not in {"show","find","list","what","which","about","project",
             "projects","work","works","records","record","with","from","that","this",
             "have","does","there","their","duplicate","duplicates","same","under","over",
             "many","much","tell","give","please","state","status","pending","flagged",
             "recommendation","recommendations","amount","total","report","summarise",
             "summary","compare","explain","check","investigate","investigation"}]
    if not terms:
        return data.iloc[0:0]
    mask = pd.Series(False, index=data.index)
    for col in ["MP NAME","WORK","STATE","CONSTITUENCY","IDA","BLOCK","VILLAGE","CATEGORY","STATUS"]:
        if col in data.columns:
            s = data[col].astype(str)
            for term in terms:
                mask |= s.str.contains(re.escape(term), case=False, na=False)
    return data[mask]

def _answer(data, q):
    ql = q.casefold()
    total = len(data)
    if any(x in ql for x in ["duplicate","duplicat","repeated","repeat","copy"]):
        dup = data[data["duplicate_record"]].sort_values(["risk_score","amount"], ascending=False)
        groups = data.loc[data["duplicate_group_size"] > 1, "duplicate_group_id"].nunique()
        st.markdown(f"### Duplicate screening\n- **{len(dup):,} later exact-match copies**\n- **{groups:,} duplicate groups**\n\nThe app matches MP, work, location, date and amount. A match is an investigation lead, not proof of duplicate payment or fraud.")
        _table(dup, ["MP NAME","WORK","STATE","CONSTITUENCY","BLOCK","VILLAGE","RECOMMENDED DATE","ALLOCATION AMOUNT","STATUS","duplicate_group_id","duplicate_group_size","duplicate_role"])
        return

    mp = _find_mp(data, q)
    if mp:
        rows = data[data["MP NAME"].astype(str).str.casefold() == mp.casefold()]
        st.markdown(f"### MP profile: {mp}")
        a,b,c,d = st.columns(4)
        a.metric("Recommendations", f"{len(rows):,}")
        b.metric("Recommended amount", _money(rows["amount"].sum()))
        c.metric("Duplicate copies", f"{int(rows['duplicate_record'].sum()):,}")
        d.metric("Flagged records", f"{int((rows['flag_count'] > 0).sum()):,}")
        st.write("**Work status**")
        st.dataframe(rows["status"].value_counts().rename_axis("Status").reset_index(name="Records"), hide_index=True, use_container_width=True)
        st.write("**Projects and review signals**")
        _table(rows.sort_values(["risk_score","amount"], ascending=False),
               ["WORK","STATE","CONSTITUENCY","VILLAGE","RECOMMENDED DATE","ALLOCATION AMOUNT","IDA APPROVAL","STATUS","risk_score","risk_flags","why"])
        return

    if any(x in ql for x in ["pending","backlog","approval","approved","sanctioned"]):
        pending = data[data["approval"].str.contains("pending", case=False, na=False)]
        old = data[data["pending_old_flag"]]
        st.markdown(f"### Approval workflow\n- **{len(pending):,}** records have pending IDA approval\n- **{len(old):,}** are 45+ days old relative to the latest recommendation date in this dataset")
        st.write("**Pending by state**")
        st.dataframe(pending.groupby("state").size().sort_values(ascending=False).head(20).rename("Records").reset_index(), hide_index=True, use_container_width=True)
        _table(old.sort_values("age_days", ascending=False), ["MP NAME","WORK","STATE","CONSTITUENCY","IDA","RECOMMENDED DATE","IDA APPROVAL","STATUS","age_days"])
        return

    if any(x in ql for x in ["state","states","which region"]):
        summary = data.groupby("state", as_index=False).agg(
            recommendations=("WORK","size"), recommended_amount=("amount","sum"),
            flagged_records=("flag_count", lambda s:int((s>0).sum())),
            duplicate_copies=("duplicate_record","sum"),
            pending_approvals=("pending_old_flag","sum")
        ).sort_values("flagged_records", ascending=False)
        st.markdown("### State-wise screening summary")
        _table(summary, ["state","recommendations","recommended_amount","flagged_records","duplicate_copies","pending_approvals"], 40)
        return

    if any(x in ql for x in ["top mp","highest mp","most projects","most recommendations","top members"]):
        summary = data.groupby("MP NAME", as_index=False).agg(
            recommendations=("WORK","size"), recommended_amount=("amount","sum"),
            flagged_records=("flag_count", lambda s:int((s>0).sum()))
        ).sort_values("recommendations", ascending=False)
        st.markdown("### MPs with the most recommendations")
        _table(summary, ["MP NAME","recommendations","recommended_amount","flagged_records"])
        return

    if any(x in ql for x in ["flag","risk","suspicious","unusual","high risk"]):
        flagged = data[data["flag_count"] > 0].sort_values(["risk_score","amount"], ascending=False)
        a,b,c = st.columns(3)
        a.metric("Records in current view", f"{total:,}")
        b.metric("Flagged for review", f"{len(flagged):,}")
        c.metric("High-priority (score ≥70)", f"{int((flagged['risk_score'] >= 70).sum()):,}")
        st.caption("Risk scores rank review priority; they are not fraud probabilities.")
        _table(flagged, ["MP NAME","WORK","STATE","CONSTITUENCY","ALLOCATION AMOUNT","STATUS","risk_score","risk_flags","why"])
        return

    matches = _search_records(data, q)
    if not matches.empty:
        st.markdown(f"### Matching records ({len(matches):,})")
        _table(matches.sort_values(["risk_score","amount"], ascending=False),
               ["MP NAME","WORK","STATE","CONSTITUENCY","VILLAGE","RECOMMENDED DATE","ALLOCATION AMOUNT","IDA APPROVAL","STATUS","risk_score","risk_flags","why"])
        return

    st.markdown("### Current dataset snapshot")
    a,b,c,d = st.columns(4)
    a.metric("Recommendations", f"{total:,}")
    b.metric("Recommended amount", _money(data["amount"].sum()))
    c.metric("Records flagged", f"{int((data['flag_count'] > 0).sum()):,}")
    d.metric("Duplicate copies", f"{int(data['duplicate_record'].sum()):,}")
    st.warning("I couldn't confidently map that question to a dataset query. Try asking about a named MP, a project keyword, duplicates, pending approvals, state-wise trends or risk flags.")
    st.caption("This offline Copilot answers from the loaded CSV. It does not have general web knowledge or a generative language model.")

def copilot_panel(data, scope, dataset_label):
    st.title("🛡️ Nigrani Copilot")
    st.caption("Ask questions about MPs, projects, duplication, approvals and risk signals — no API key required.")
    st.info(f"**Data source:** {dataset_label} · **Scope:** {scope} · **Records:** {len(data):,}")
    st.markdown("#### Try asking")
    samples = [
        "How many duplicate projects are there?",
        "Show all projects for [MP name]",
        "Which states have the most flagged projects?",
        "Show pending approvals",
        "Find projects containing school",
        "Show the highest-risk projects"
    ]
    cols = st.columns(2)
    for i, sample in enumerate(samples):
        if cols[i % 2].button(sample, key=f"copilot_example_{i}", use_container_width=True):
            st.session_state["copilot_question"] = sample
    if "copilot_history" not in st.session_state:
        st.session_state["copilot_history"] = []
    for item in st.session_state["copilot_history"]:
        with st.chat_message(item["role"]):
            st.markdown(item["content"])
    q = st.chat_input("Ask about an MP, project, duplicate, approval or state…")
    if st.session_state.get("copilot_question"):
        q = st.session_state.pop("copilot_question")
    if q:
        st.session_state["copilot_history"].append({"role":"user","content":q})
        with st.chat_message("user"):
            st.markdown(q)
        with st.chat_message("assistant"):
            from upgrades import copilot_extra
            if not copilot_extra(data, q):
                _answer(data, q)
            st.caption("Based on the currently loaded and filtered dataset. Screening flags require human verification.")
        # Store a compact interaction transcript; computed tables are rendered from live data.
        st.session_state["copilot_history"].append({"role":"assistant","content":"Answered using the current dataset."})
    if st.button("Clear chat", key="clear_copilot"):
        st.session_state["copilot_history"] = []
        st.rerun()
    with st.expander("What Copilot can and cannot verify"):
        st.write("- Can: search records, summarize MP activity, count exact duplicate-like copies, and summarize the included workflow and risk fields.")
        st.write("- Cannot: verify actual payments, contractor relationships, physical completion, or prove corruption from this CSV.")
        st.write("- No external AI API, API key or internet connection is required for these dataset queries.")
