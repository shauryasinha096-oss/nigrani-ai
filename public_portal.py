"""Separate public app: run with `streamlit run public_portal.py`. No scores or internal notes."""
import os
from urllib.parse import quote
from pathlib import Path
import pandas as pd, streamlit as st

COLS = ["MP NAME", "STATE", "CONSTITUENCY", "BLOCK", "VILLAGE", "WORK", "ALLOCATION AMOUNT", "RECOMMENDED DATE", "IDA APPROVAL", "STATUS", "CITY", "WARD", "IDA"]

@st.cache_data
def load():
    return pd.read_csv(Path(__file__).parent / "data" / "MPLADS.csv", sep=";", dtype=str, encoding="utf-8-sig", usecols=COLS, on_bad_lines="skip").fillna("")[COLS]

st.set_page_config(page_title="Nigrani public portal", layout="wide")
T = {"English": ("Search MPLADS work recommendations", "Amounts are recommended allocations, not money spent.", "Village or block"),
     "हिन्दी": ("MPLADS कार्य अनुशंसाएँ खोजें", "राशि अनुशंसित आवंटन है, खर्च की गई राशि नहीं।", "गाँव या ब्लॉक"),
     "ગુજરાતી": ("MPLADS કામની ભલામણો શોધો", "રકમ ભલામણ કરેલી ફાળવણી છે, ખર્ચાયેલી રકમ નહીં.", "ગામ અથવા બ્લોક")}
title, note, near = T[st.radio("Language", list(T), horizontal=True)]
st.title(title)
st.caption(note)
d = load()
mp = st.text_input("MP name")
state = st.selectbox("State", ["All"] + sorted(d.STATE.unique()))
district = st.text_input("District or constituency (the data has no separate district column)")
place = st.text_input(near, st.query_params.get("place", ""))
if place: d = d[d.VILLAGE.str.contains(place, case=False, regex=False) | d.BLOCK.str.contains(place, case=False, regex=False)]
if mp: d = d[d["MP NAME"].str.contains(mp, case=False, regex=False)]
if state != "All": d = d[d.STATE == state]
if district: d = d[d.CONSTITUENCY.str.contains(district, case=False, regex=False)]
st.write(f"{len(d):,} records (first 500 shown)")
st.dataframe(d.head(500), hide_index=True)

base = os.environ.get("PUBLIC_URL")
if base and place:
    from reportlab.graphics.barcode.qr import QrCodeWidget
    from reportlab.graphics.shapes import Drawing
    from reportlab.graphics import renderSVG
    q = QrCodeWidget(f"{base}?place={quote(place)}")
    x0, y0, x1, y1 = q.getBounds()
    art = Drawing(200, 200, transform=[200 / (x1 - x0), 0, 0, 200 / (y1 - y0), 0, 0])
    art.add(q)
    st.download_button("Download QR code for this place", renderSVG.drawToString(art), "place_qr.svg")

log = Path(__file__).parent / "case_log.csv"
if log.exists() and place and len(d):
    from upgrades import uid
    replies = pd.read_csv(log, dtype=str).fillna("")
    for _, r in d.head(500).iterrows():
        row = {"mp_name": r["MP NAME"], "work": r.WORK, "state": r.STATE, "CONSTITUENCY": r.CONSTITUENCY, "BLOCK": r.BLOCK, "VILLAGE": r.VILLAGE, "CITY": r.CITY, "WARD": r.WARD, "IDA": r.IDA, "RECOMMENDED DATE": r["RECOMMENDED DATE"], "amount": float(r["ALLOCATION AMOUNT"] or 0)}
        for text in replies[(replies.record == uid(row)) & (replies.reply != "")].reply:
            st.info(f"Official reply on {r.WORK}, {r.VILLAGE}: {text}")
