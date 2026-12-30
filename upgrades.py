"""Nigrani 2.0: map, fuzzy duplicates, reports, lifecycle, network, field checks."""
import csv, hashlib, os, re, datetime as dt
from io import BytesIO
from difflib import SequenceMatcher
from pathlib import Path
from xml.sax.saxutils import escape
import pandas as pd, plotly.express as px, plotly.graph_objects as go, streamlit as st
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.neighbors import NearestNeighbors
from detector import SIGNALS

LOG = Path(__file__).parent / "field_reports.csv"
NOTE = "Screening output only. A high score is not proof of fraud or corruption. The data holds recommendations, not payments."
SHOW = ["mp_name", "work", "state", "CONSTITUENCY", "VILLAGE", "amount", "status", "risk_score", "category"]
COORDS = dict(x.split(":") for x in ("Andaman And Nicobar Islands:11.7,92.7|Andhra Pradesh:15.9,79.7|Arunachal Pradesh:28.2,94.7|Assam:26.2,92.9|Bihar:25.1,85.3|Chhattisgarh:21.3,81.9|Delhi:28.7,77.1|Goa:15.3,74.1|Gujarat:22.3,71.2|Haryana:29.1,76.1|Himachal Pradesh:31.9,77.2|Jammu And Kashmir:33.8,75.3|Jharkhand:23.6,85.3|Karnataka:15.3,75.7|Kerala:10.5,76.3|Lakshadweep:10.6,72.6|Madhya Pradesh:23.5,78.7|Maharashtra:19.7,75.7|Manipur:24.7,93.9|Meghalaya:25.5,91.4|Mizoram:23.2,92.9|Nagaland:26.2,94.6|Odisha:20.5,84.4|Puducherry:11.9,79.8|Punjab:31.1,75.3|Rajasthan:27.0,74.2|Sikkim:27.5,88.5|Tamil Nadu:11.1,78.7|Telangana:17.9,79.0|Tripura:23.9,91.9|Uttar Pradesh:26.8,80.9|Uttarakhand:30.1,79.3|West Bengal:23.0,87.9").split("|"))

NAMES = {"mp_name": "MP", "work": "Work", "state": "State", "CONSTITUENCY": "Constituency", "VILLAGE": "Village", "amount": "Amount (Rs)", "status": "Status", "risk_score": "Risk score", "category": "Category", "risk_flags": "Indicators", "why": "Why", "age_days": "Days old"}

def show(t, **kw):
    st.dataframe(t.rename(columns=NAMES), **kw)

def uid(r):
    key = "|".join([str(r[c]).strip().lower() for c in ["mp_name", "work", "state", "CONSTITUENCY", "BLOCK", "VILLAGE", "CITY", "WARD", "IDA", "RECOMMENDED DATE"]] + [f"{float(r['amount']):.0f}"])
    return hashlib.sha1(key.encode()).hexdigest()[:16]

def category(r):
    if uid(r) in confirmed(): return "Confirmed irregularity"
    if r.duplicate_record: return "Duplicate-like record"
    if r.risk_score >= 30: return "Verification required"
    return "Anomaly" if r.flag_count else "No flag"

def field_log():
    return pd.read_csv(LOG, dtype=str).fillna("") if LOG.exists() else pd.DataFrame(columns=["record", "outcome", "evidence_ref", "notes", "gps", "time"])

def confirmed():
    f = field_log()
    return set(f[(f.outcome == "Irregularity independently verified") & (f.evidence_ref != "")].record)

def tag(d):
    ok = confirmed()
    d = d.copy()
    d["category"] = "No flag"
    d.loc[d.flag_count > 0, "category"] = "Anomaly"
    d.loc[d.risk_score >= 30, "category"] = "Verification required"
    d.loc[d.duplicate_record, "category"] = "Duplicate-like record"
    if ok: d.loc[d.apply(uid, axis=1).isin(ok), "category"] = "Confirmed irregularity"
    return d

@st.cache_data(show_spinner="Comparing records...")
def _pairs(d, threshold=0.8):
    """Similar pairs within a constituency. Exact copies are handled by the detector."""
    out = []
    for _, g in d[~d.duplicate_record].groupby(["state", "CONSTITUENCY"]):
        if len(g) < 2: continue
        place = (g.BLOCK + " " + g.VILLAGE + " " + g.CITY + " " + g.WARD).str.lower().str.strip()
        x = TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 4)).fit_transform(g.work.str.replace(r"^NA - ", "", regex=True) + " | " + place)
        dist, near = NearestNeighbors(n_neighbors=min(11, len(g)), metric="cosine").fit(x).kneighbors(x)
        seen = set()
        for i in range(len(g)):
            for gap, j in zip(dist[i], near[i]):
                key = tuple(sorted((i, int(j))))
                if i == j or key in seen or gap > .4 or not place.iat[i] or not place.iat[j]: continue
                seen.add(key)
                a, b = g.iloc[i], g.iloc[j]
                text = SequenceMatcher(None, a.work.removeprefix("NA - ").lower(), b.work.removeprefix("NA - ").lower()).ratio()
                loc = SequenceMatcher(None, place.iat[i], place.iat[j]).ratio()
                amt = min(a.amount, b.amount) / max(a.amount, b.amount, 1)
                score = .5 * text + .3 * loc + .2 * amt
                if score >= threshold:
                    out.append(dict(a=a.name, b=b.name, similarity=round(100 * score), text=round(100 * text), location=round(100 * loc), amount=round(100 * amt), same_mp=a.mp_name == b.mp_name, mp_a=a.mp_name, mp_b=b.mp_name, date_a=a["RECOMMENDED DATE"], date_b=b["RECOMMENDED DATE"], amount_a=a.amount, amount_b=b.amount, work_a=a.work, work_b=b.work, village_a=a.VILLAGE, village_b=b.VILLAGE))
    return pd.DataFrame(out).sort_values("similarity", ascending=False) if out else pd.DataFrame()

def fuzzy(d, threshold=0.8):
    p = _pairs(d, threshold)
    f = LOG.parent / "pair_labels.csv"
    if not len(p) or not f.exists(): return p
    hide = set(pd.read_csv(f).query("label == 'separate'").pair)
    return p[["-".join(sorted([uid(d.loc[a]), uid(d.loc[b])])) not in hide for a, b in zip(p.a, p.b)]]

def report(d, i):
    r = d.loc[i]
    pairs = fuzzy(d[(d.state == r.state) & (d.CONSTITUENCY == r.CONSTITUENCY)])
    sim = pairs[(pairs.a == i) | (pairs.b == i)].head(5) if len(pairs) else pairs
    why = [f"{n}: +{w}" for n, (c, w) in SIGNALS.items() if r[c]] or ["No rule or model signal"]
    checks = ["Obtain the sanction order and estimate from the district authority.", "Visit the site; take dated, geotagged photos."]
    if r.duplicate_record or len(sim): checks.append("Confirm whether the similar entries are separate works (site, scope, beneficiaries).")
    if r.high_amount_flag or r.ml_flag: checks.append("Compare quantities and unit rates with the estimate.")
    if r.pending_old_flag: checks.append("Ask the authority why approval is still pending.")
    return {
        "MP profile": [f"{r.mp_name}, {r.CONSTITUENCY}, {r.state}", f"{(d.mp_name == r.mp_name).sum():,} recommendations in current view"],
        "Project": [f"Record {i}: {r.work}", f"Village/block: {r.VILLAGE or '-'} / {r.BLOCK or '-'}", f"Rs {r.amount:,.0f}; {r.approval}; {r.status}", f"Category: {category(r)}"],
        f"Risk indicators (score {r.risk_score}/100, sum capped at 100)": why,
        "Similar records": [f"Record {p.b if p.a == i else p.a}: {p.similarity}% similar (text {p.text}, location {p.location}, amount {p.amount})" for p in sim.itertuples()] or ["None above 80% (exact copies are listed as a risk indicator)"],
        "Evidence available": [r.why or "Dataset fields only.", f"Field reports on file: {(field_log().record == uid(r)).sum()}"],
        "What to verify": checks, "Caution": [NOTE]}

def pdf(title, sections):
    from reportlab.platypus import SimpleDocTemplate, Paragraph
    from reportlab.lib.styles import getSampleStyleSheet
    s, b = getSampleStyleSheet(), BytesIO()
    flow = [Paragraph(escape(title), s["Title"])]
    for head, lines in sections.items():
        flow.append(Paragraph(escape(head), s["Heading2"]))
        flow += [Paragraph(escape(str(x).replace("₹", "Rs ")), s["BodyText"]) for x in lines]
    SimpleDocTemplate(b).build(flow)
    return b.getvalue()

def pick(d, key):
    top = d.sort_values("risk_score", ascending=False)
    mp = st.selectbox("MP", ["All"] + sorted(d.mp_name.unique()), key=key + "mp")
    if mp != "All": top = top[top.mp_name == mp]
    return st.selectbox("Project (highest risk first, top 300)", top.head(300).index, format_func=lambda i: f"#{i} · {d.at[i,'work'][:60]} · {d.at[i,'VILLAGE']} · risk {d.at[i,'risk_score']}", key=key)

def india_map(d):
    g = d.assign(f=d.flag_count > 0).groupby("state").agg(records=("f", "size"), flagged=("f", "sum"), pending=("pending_old_flag", "sum")).reset_index()
    g["flag_rate"] = (100 * g.flagged / g.records).round(1)
    g = g[g.state.isin(COORDS)]
    g[["lat", "lon"]] = [[float(v) for v in COORDS[s].split(",")] for s in g.state]
    fig = px.scatter_geo(g, lat="lat", lon="lon", size="records", size_max=40, color="flag_rate", color_continuous_scale="YlOrRd", custom_data=["state"], hover_name="state", hover_data={"records": ":,", "flagged": ":,", "flag_rate": True, "lat": False, "lon": False}, labels={"flag_rate": "Flagged %", "records": "Records", "flagged": "Flagged"})
    fig.update_traces(marker_line_color="#333", marker_line_width=1)
    fig.update_geos(projection_type="mercator", lataxis_range=[6, 37], lonaxis_range=[66, 99], resolution=50, showcountries=False, showland=True, landcolor="#eef0ea", showocean=True, oceancolor="#dce8f0")
    fig.update_layout(height=650, margin=dict(l=0, r=0, t=0, b=0))
    ev = st.plotly_chart(fig, on_select="rerun", key="india")
    st.caption("Colour: share of records flagged. Size: number of records. Markers are approximate state centres, not boundaries.")
    pts = ev.selection.points if ev else []
    clicked = pts[0]["customdata"][0] if pts else None
    if clicked and clicked != st.session_state.get("map_last"):
        st.session_state["map_state"] = st.session_state["map_last"] = clicked
    names = sorted(d.state.unique())
    if st.session_state.get("map_state") not in names: st.session_state.pop("map_state", None)
    state = st.selectbox("State (or click a marker)", names, key="map_state")
    s = d[d.state == state]
    st.subheader(state)
    k = st.columns(3)
    k[0].metric("Records", f"{len(s):,}")
    k[1].metric("Flagged", f"{100 * (s.flag_count > 0).mean():.1f}%", f"{100 * ((s.flag_count > 0).mean() - (d.flag_count > 0).mean()):+.1f} points vs all in view", delta_color="inverse")
    k[2].metric("Pending 45+ days", f"{int(s.pending_old_flag.sum()):,}")
    if len(s) < 100: st.warning("Fewer than 100 records: the percentage is unreliable.")
    show(s.groupby("mp_name").agg(projects=("work", "size"), flagged=("flag_count", lambda x: int((x > 0).sum())), pending_45_days=("pending_old_flag", "sum")).sort_values("flagged", ascending=False))
    show(s[s.flag_count > 0].sort_values("risk_score", ascending=False)[SHOW].head(200))

def duplicates(d):
    state = st.selectbox("State", sorted(d.state.unique()))
    t = st.slider("Minimum similarity %", 70, 100, 85)
    p = fuzzy(d[d.state == state], t / 100)
    st.metric("Similar pairs", len(p))
    if len(p):
        show(p)
        st.download_button("Download pairs (CSV)", p.to_csv(index=False), "similar_pairs.csv")
    mp = d[d.state == state].groupby(["mp_name", "work"]).size().reset_index(name="times")
    st.subheader("Repeated recommendations by the same MP")
    show(mp[mp.times > 2].sort_values("times", ascending=False).head(100))

def reports(d):
    i = pick(d, "rep")
    if i is None: return
    sec = report(d, i)
    for h, lines in sec.items():
        st.subheader(h)
        for x in lines: st.text(x)
    st.download_button("Download audit report (PDF)", pdf("Nigrani investigation report", sec), f"nigrani_{i}.pdf")

def lifecycle(d):
    i = pick(d, "life")
    if i is None: return
    r = d.loc[i]
    stages = {"Recommendation": str(r.recommended_date.date()) if pd.notna(r.recommended_date) else "Date missing",
              "District authority": r.IDA or "Not recorded", "Approval": "Approved" if r.approval.startswith("Approved") else r.approval,
              "Sanction": "Recorded" if r.status in ("Sanctioned", "Ongoing", "Completed") else "Not recorded",
              "Completion": "Recorded as completed" if r.status == "Completed" else "Not recorded"}
    for c, (k, v) in zip(st.columns(5), stages.items()):
        c.markdown(f"**{k}**"); c.write(v)
    if r.pending_old_flag: st.warning(f"Approval pending {int(r.age_days)} days, counted to the latest date in the data.")
    st.caption("The data has no dates for approval, sanction or completion, so stage delays cannot be measured.")
    st.subheader("Oldest pending approvals")
    show(d[d.pending_old_flag].sort_values("age_days", ascending=False)[SHOW + ["age_days"]].head(200))

def network(d):
    mp = st.selectbox("MP", sorted(d.mp_name.unique()), key="net")
    m = d[d.mp_name == mp].sort_values("risk_score", ascending=False).head(40)
    labels = []
    def node(x):
        if x not in labels: labels.append(x)
        return labels.index(x)
    links = {}
    for r in m.itertuples():
        path = [mp, "Authority: " + (r.IDA or "not given"), "Place: " + (r.VILLAGE or r.BLOCK or r.CITY or "not given"), "Work: " + r.work[:40]]
        for a, b in zip(path, path[1:]):
            k = (node(a), node(b)); links[k] = links.get(k, 0) + 1
    st.plotly_chart(go.Figure(go.Sankey(node=dict(label=labels), link=dict(source=[a for a, _ in links], target=[b for _, b in links], value=list(links.values())))).update_layout(height=700))
    st.caption("40 highest-risk projects. A shared link is not evidence of wrongdoing.")
    st.subheader("Similar projects in this MP's constituencies")
    show(fuzzy(d[d.CONSTITUENCY.isin(m.CONSTITUENCY) & d.state.isin(m.state)]).head(50))

def gps(photo):
    from PIL import Image
    try:
        g = Image.open(photo).getexif().get_ifd(0x8825)
        deg = lambda v, ref: (float(v[0]) + float(v[1]) / 60 + float(v[2]) / 3600) * (-1 if ref in "SW" else 1)
        return f"{deg(g[2], g[1]):.5f}, {deg(g[4], g[3]):.5f}"
    except Exception:
        return ""

def field(d):
    i = pick(d, "field")
    if i is None: return
    r = d.loc[i]
    st.info(f"Record says: {r.work} · {r.VILLAGE}, {r.BLOCK}, {r.CONSTITUENCY}, {r.state} · Rs {r.amount:,.0f} · {r.status}")
    photo = st.file_uploader("Site photograph", type=["jpg", "jpeg", "png"])
    found = gps(photo) if photo else ""
    where = st.text_input("GPS or address", found)
    seen = st.radio("Work seen on site", ["Matches record", "Partly matches", "Not found", "Cannot tell"])
    notes = st.text_area("Inspection notes")
    secret = os.environ.get("NIGRANI_INVESTIGATOR_KEY")
    typed = st.text_input("Investigator key", type="password") if secret else ""
    verified = st.checkbox("Irregularity independently verified", disabled=not secret or typed != secret) and typed == secret
    ref = st.text_input("Evidence reference (order or report number)") if verified else ""
    if st.button("Save inspection", disabled=not notes or (verified and not ref)):
        new = not LOG.exists()
        with LOG.open("a", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            if new: w.writerow(["record", "outcome", "evidence_ref", "notes", "gps", "time", "observed"])
            w.writerow([uid(r), "Irregularity independently verified" if verified else "Unverified report", ref, notes, where, dt.datetime.now().isoformat(), seen])
        if photo:
            folder = LOG.parent / "field_photos"; folder.mkdir(exist_ok=True)
            (folder / f"{i}_{dt.datetime.now():%Y%m%d%H%M%S}{Path(photo.name).suffix}").write_bytes(photo.getvalue())
        st.success("Inspection saved")
    st.caption("The dataset has no project coordinates, so location must be compared by a person. Marking an irregularity as verified needs the investigator key.")
    show(field_log()[lambda f: f.record == uid(r)])

def copilot_extra(d, q):
    """Return True when the question was answered here."""
    low = q.lower()
    has = lambda x: re.search(r"(?<!\w)" + re.escape(x.lower()) + r"(?!\w)", low)
    names = [n for n in d.mp_name.unique() if has(n)]
    states = [s for s in d.state.unique() if has(s)]
    table = None
    if "compare" in low and len(names) >= 2:
        table = d[d.mp_name.isin(names)].groupby("mp_name").agg(projects=("work", "size"), flagged=("flag_count", lambda x: int((x > 0).sum())), amount=("amount", "sum"), pending_45_days=("pending_old_flag", "sum"))
    elif "most flagged" in low and " mp" in low:
        table = d[d.flag_count > 0].groupby("mp_name").size().nlargest(10).rename("flagged_records").to_frame()
    elif ("duplicate-like" in low or "similar" in low) and states:
        table = fuzzy(d[d.state == states[0]]).head(50)
    elif "why" in low and (num := [int(w.strip("#?.,")) for w in low.split() if w.strip("#?.,").isdigit()]) and num[0] in d.index:
        sec = report(d, num[0])
        for h, lines in sec.items():
            st.markdown(f"**{h}**"); st.text("\n".join(lines))
        st.download_button("Download summary (PDF)", pdf("Investigation summary", sec), "summary.pdf")
        return True
    if table is None: return False
    show(table)
    st.download_button("Download answer (CSV)", table.to_csv(), "answer.csv")
    return True

def anomalies(d):
    st.caption(NOTE)
    st.bar_chart(d.category.value_counts())
    cat = st.selectbox("Category", ["Anomaly", "Duplicate-like record", "Verification required", "Confirmed irregularity"])
    show(d[d.category == cat].sort_values("risk_score", ascending=False)[SHOW + ["risk_flags", "why"]].head(500))

VIEWS = {"🇮🇳 India risk map": india_map, "🧭 Anomaly categories": anomalies, "🧬 Similar records": duplicates, "🧾 Investigation reports": reports,
         "⏱️ Project lifecycle": lifecycle, "🕸️ Connections": network, "📍 Field verification": field}
