"""Priority queue, cases, extra checks, accuracy, data quality, shape map."""
import json, re, datetime as dt
from pathlib import Path
import pandas as pd, plotly.express as px, streamlit as st
import upgrades as u

ROOT = Path(__file__).parent
CASES, LABELS, GEO = ROOT / "case_log.csv", ROOT / "pair_labels.csv", ROOT / "data" / "india_states.geojson"
EVIDENCE = ["Sanction order", "Estimate", "Site photos", "Completion certificate"]

def read(p, cols):
    return pd.read_csv(p, dtype=str).fillna("") if p.exists() else pd.DataFrame(columns=cols)

def append(p, row):
    pd.DataFrame([row]).to_csv(p, mode="a", header=not p.exists(), index=False)

def priority(d):
    age = (d.age_days.fillna(0) / 365).clip(upper=1) * d.approval.str.contains("pending", case=False)
    return (.6 * d.risk_score + 25 * d.amount.rank(pct=True) + 15 * age).round()

def queue(d):
    top = d[d.flag_count > 0].assign(priority=priority(d)).sort_values("priority", ascending=False)
    st.subheader("Top 10 to check")
    u.show(top.head(10)[["work", "mp_name", "state", "amount", "priority", "why"]])
    st.caption("Priority = 60% risk score + 25% amount rank + 15% pending age (up to one year).")
    if top.empty: return
    i = st.selectbox("Case", top.head(300).index, format_func=lambda i: f"#{i} {d.at[i,'work'][:60]} · {d.at[i,'mp_name']}")
    rid = u.uid(d.loc[i])
    log = read(CASES, ["record", "status", "evidence", "note", "reply", "who", "time"])
    hist = log[log.record == rid]
    st.write("Current status:", hist.status.iloc[-1] if len(hist) else "New")
    with st.expander("Innocent explanations to rule out first"):
        st.write("Separate sites with the same generic description; phased works; bulk purchase at a standard rate; a larger scope than similar works; data entry gaps.")
    status = st.selectbox("New status", ["New", "Under review", "Cleared", "Escalated"])
    have = st.multiselect("Evidence received", EVIDENCE, hist.evidence.iloc[-1].split("; ") if len(hist) and hist.evidence.iloc[-1] else [], key="ev" + rid)
    note = st.text_input("Reason for change")
    reply = st.text_area("Reply from MP office or district authority (published on the public portal)")
    who, ok = investigator()
    if st.button("Save case", disabled=not (ok and who and note)):
        append(CASES, dict(record=rid, status=status, evidence="; ".join(have), note=note, reply=reply, who=who, time=dt.datetime.now().isoformat(timespec="seconds")))
        st.success("Saved")
    st.dataframe(hist)

def investigator():
    import os
    who = st.text_input("Your name")
    key = st.text_input("Investigator key", type="password", key="casekey")
    return who, bool(key) and key == os.environ.get("NIGRANI_INVESTIGATOR_KEY")

def checks(d):
    a, b, c, e = st.tabs(["Split works", "Below a limit", "Vague descriptions", "March share"])
    with a:
        g = d[d.VILLAGE != ""].groupby(["mp_name", "state", "VILLAGE", "work"]).agg(works=("amount", "size"), total=("amount", "sum"), largest=("amount", "max"), first=("recommended_date", "min"), last=("recommended_date", "max")).reset_index()
        u.show(g[(g.works >= 3) & ((g["last"] - g["first"]).dt.days <= 90)].sort_values("total", ascending=False))
    with b:
        limit = st.number_input("Limit to test (Rs), from the MPLADS guidelines", 10000, value=500000, step=50000)
        u.show(d[d.amount.between(.95 * limit, limit, inclusive="left")][u.SHOW])
    with c:
        u.show(d[(d.VILLAGE + d.CITY + d.WARD + d.BLOCK).str.strip() == ""][u.SHOW].head(500))
        st.caption("No village, city, ward or block, so the site cannot be identified from the data.")
    with e:
        m = d.assign(march=d.recommended_date.dt.month == 3).groupby("mp_name").agg(records=("march", "size"), march_share=("march", "mean"))
        st.dataframe(m[m.records >= 30].sort_values("march_share", ascending=False))

def accuracy(d):
    state = st.selectbox("State", sorted(d.state.unique()), key="accs")
    p = u.fuzzy(d[d.state == state])
    done = read(LABELS, ["pair", "label"])
    if len(p):
        p["pair"] = ["-".join(sorted([u.uid(d.loc[x]), u.uid(d.loc[y])])) for x, y in zip(p.a, p.b)]
        sample = p.sample(min(100, len(p)), random_state=1)
        left = sample[~sample.pair.isin(done.pair)]
        judged = done[done.pair.isin(sample.pair)]
        if len(judged): st.metric("Share judged real lookalikes", f"{(judged.label == 'lookalike').mean():.0%}", f"{len(judged)} of {len(sample)} checked", delta_color="off")
        if len(left):
            r = left.iloc[0]
            st.table(d.loc[[r.a, r.b], ["mp_name", "work", "VILLAGE", "BLOCK", "amount", "RECOMMENDED DATE"]].T.astype(str))
            x, y = st.columns(2)
            for col, text, label in [(x, "Real lookalike", "lookalike"), (y, "Separate works (hide)", "separate")]:
                if col.button(text):
                    append(LABELS, dict(pair=r.pair, label=label)); st.rerun()

def quality(d):
    cols = ["VILLAGE", "BLOCK", "CITY", "WARD", "IDA", "CATEGORY"]
    miss = {c: round(100 * d[c].eq("").mean(), 1) for c in cols if c in d}
    miss["Recommendation date"] = round(100 * d.recommended_date.isna().mean(), 1)
    miss["Amount"] = round(100 * d.amount_missing.mean(), 1)
    st.plotly_chart(px.bar(x=list(miss.values()), y=list(miss), orientation="h", labels={"x": "% missing", "y": "Field"}))

def district(ida):
    return re.sub(r"_IDA$|DISTRICT|COLLECTOR|MAGISTRATE|DEPUTY|COMMISSIONER", "", ida.upper()).strip(" ,-") or "Unknown"

def shape_map(d):
    metric = st.selectbox("Colour by", ["Flagged %", "Duplicate-like %", "Pending 45+ days %", "Recommended amount"])
    g = d.assign(f=d.flag_count > 0).groupby("state").agg(**{"Flagged %": ("f", "mean"), "Duplicate-like %": ("duplicate_record", "mean"), "Pending 45+ days %": ("pending_old_flag", "mean"), "Recommended amount": ("amount", "sum"), "Records": ("f", "size")}).reset_index()
    g[g.columns[1:4]] = (100 * g[g.columns[1:4]]).round(1)
    if GEO.exists():
        geo = json.loads(GEO.read_text(encoding="utf-8"))
        props = geo["features"][0]["properties"]
        key = next((k for k in ["ST_NM", "st_nm", "STNAME", "stname", "State_Name", "NAME_1", "state", "name"] if k in props), list(props)[0])
        norm = lambda n: re.sub(r"[^a-z]|and", "", str(n).lower().replace("&", "and"))
        names = {norm(n): n for n in g.state}
        for f in geo["features"]:
            f["properties"][key] = names.get(norm(f["properties"][key]), f["properties"][key])
        fig = px.choropleth(g, geojson=geo, featureidkey="properties." + key, locations="state", color=metric, color_continuous_scale="YlOrRd", hover_data=["Records"])
        fig.update_geos(fitbounds="locations", visible=False)
        st.plotly_chart(fig.update_layout(height=650, margin=dict(l=0, r=0, t=0, b=0)))
    else:
        st.info("For filled state shapes, save an official-boundary GeoJSON as data/india_states.geojson.")
        st.plotly_chart(px.bar(g.sort_values(metric), x=metric, y="state", orientation="h", height=800, hover_data=["Records"]))
    s = d[d.state == st.selectbox("Drill into state", sorted(d.state.unique()), key="drill")]
    s = s.assign(district=s.IDA.map(district))
    st.subheader("By district (approximate, read from authority names)")
    st.dataframe(s.groupby("district").agg(records=("amount", "size"), flags=("flag_count", "sum"), amount=("amount", "sum")).sort_values("flags", ascending=False))
    lim = pd.read_csv(ROOT / "data" / "allocated_limit_for_mps.csv", dtype=str).iloc[:, [2, 4]]
    lim.columns = ["n", "limit"]
    norm = lambda n: " ".join(sorted(w for w in re.findall(r"[a-z]+", n.lower()) if w not in {"mr", "mrs", "ms", "dr", "shri", "smt", "prof", "adv"}))
    lookup = dict(zip(lim.n.fillna("").map(norm), pd.to_numeric(lim["limit"].str.replace(",", ""), errors="coerce")))
    total = d.groupby("mp_name").amount.sum()
    m = total[total.index.isin(s.mp_name)].to_frame("recommended")
    m["% of allocated limit"] = [round(100 * v / lookup[norm(n)], 1) if lookup.get(norm(n), 0) > 0 else None for n, v in m.recommended.items()]
    st.subheader("MPs against allocated limit")
    st.dataframe(m.sort_values("recommended", ascending=False))

MORE = {"🎯 Priority and cases": queue, "🗺️ State and district map": shape_map, "🔎 Extra checks": checks, "✅ Accuracy check": accuracy, "🧹 Data quality": quality}
