"""Transparent MPLADS screening rules plus unsupervised outlier detection."""
import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest

SIGNALS = {
    "Possible duplicate recommendation": ("duplicate_record", 75),
    "High amount vs similar work": ("high_amount_flag", 35),
    "Zero/missing amount": ("zero_amount_flag", 20),
    "Unusual amount pattern (ML)": ("ml_flag", 15),
    "Possibly prohibited work (verify)": ("prohibited_flag", 30),
    "Similar-work cluster": ("cluster_flag", 25),
}

def prepare(raw):
    d = raw.copy()
    d.columns = [str(c).strip().upper() for c in d.columns]
    required = ["MP NAME", "WORK", "STATE", "CONSTITUENCY", "RECOMMENDED DATE",
                "ALLOCATION AMOUNT", "IDA APPROVAL", "STATUS"]
    missing = [c for c in required if c not in d.columns]
    if missing:
        raise ValueError("Missing required columns: " + ", ".join(missing))
    text_cols = d.select_dtypes(include="object").columns
    for c in text_cols:
        d[c] = d[c].fillna("").astype(str).str.strip()
    amount_text = d["ALLOCATION AMOUNT"].astype(str).str.replace(",", "", regex=False).str.replace("₹", "", regex=False).str.strip()
    d["amount_missing"] = amount_text.eq("") | amount_text.str.lower().isin(["nan", "none", "null"])
    d["amount"] = pd.to_numeric(amount_text, errors="coerce").fillna(0).clip(lower=0)
    d["recommended_date"] = pd.to_datetime(d["RECOMMENDED DATE"], errors="coerce", format="mixed")
    d["age_days"] = (d["recommended_date"].max() - d["recommended_date"]).dt.days
    d["state"] = d["STATE"].replace("", "Unknown")
    d["mp_name"] = d["MP NAME"].replace("", "Unknown")
    d["work"] = d["WORK"].replace("", "Unspecified")
    d["status"] = d["STATUS"].replace("", "Status not provided")
    d["approval"] = d["IDA APPROVAL"].replace("", "Not provided")
    # Exact repeated rows are treated as one reference record plus duplicate copies.
    # Normalise text so casing/extra spaces do not hide an otherwise exact match.
    key_cols = ["MP NAME", "WORK", "STATE", "CONSTITUENCY", "BLOCK", "VILLAGE", "RECOMMENDED DATE",
                "CITY", "WARD", "IDA", "amount"]
    for c in key_cols:
        if c not in d.columns:
            d[c] = ""
    duplicate_key = d[key_cols].copy()
    for c in key_cols:
        if c != "amount":
            duplicate_key[c] = (duplicate_key[c].fillna("").astype(str)
                                .str.replace(r"\s+", " ", regex=True).str.strip().str.casefold())
    duplicate_groups = duplicate_key.groupby(key_cols, dropna=False, sort=False).ngroup()
    d["duplicate_group_id"] = duplicate_groups.astype(int) + 1
    d["duplicate_group_size"] = duplicate_groups.map(duplicate_groups.value_counts())
    # Preserve the first source row as the reference record for every exact-match group.
    first_index_by_group = pd.Series(d.index, index=duplicate_groups).groupby(level=0, sort=False).first()
    d["duplicate_reference_index"] = duplicate_groups.map(first_index_by_group).astype(str).values
    d["duplicate_role"] = np.where(
        d["duplicate_group_size"].gt(1),
        np.where(duplicate_groups.duplicated(keep="first"), "Duplicate copy", "Original / reference"),
        "Unique record"
    )
    # Only later copies are duplicate alerts. The first occurrence is retained as
    # the reference row, rather than incorrectly labelling every copy as a duplicate.
    d["duplicate_record"] = d["duplicate_role"].eq("Duplicate copy")
    # Compare amounts only within repeated identical work descriptions with at least 10 records.
    medians = d.groupby("WORK")["amount"].agg(["median", "count"])
    d["work_median"] = d["WORK"].map(medians["median"])
    d["work_count"] = d["WORK"].map(medians["count"])
    d["high_amount_flag"] = (
        (d["work_count"] >= 10) & (d["work_median"] > 0) &
        (d["amount"] >= 3 * d["work_median"]) & (d["amount"] >= 1000000)
    )
    d["zero_amount_flag"] = (d["amount"] <= 0) | d["amount_missing"]
    d["pending_old_flag"] = (
        d["approval"].str.contains("pending", case=False, na=False) &
        d["age_days"].ge(45)
    )
    # ML signal: Isolation Forest on amount, and amount relative to work-type and state medians.
    if "CATEGORY" not in d.columns:
        d["CATEGORY"] = ""
    X = pd.DataFrame({"amount": np.log1p(d["amount"].clip(lower=0))})
    for name, col in [("vs_work", "WORK"), ("vs_state", "STATE"), ("vs_category", "CATEGORY")]:
        X[name] = X["amount"] - X["amount"].groupby(d[col]).transform("median")
    model = IsolationForest(n_estimators=100, contamination=0.02, random_state=42)
    d["ml_flag"] = model.fit_predict(X) == -1 if len(d) >= 100 else False
    banned = (r"\b(?:repair(?:s|ing)?|maintenance|residence|residential|temple|mandir|masjid|mosque|"
              r"church|gurudwara|commercial)\b")
    d["prohibited_flag"] = d["WORK"].str.contains(banned, case=False, regex=True)
    month = d["recommended_date"].dt.to_period("M").astype(str)
    size = d.groupby([d["MP NAME"], d["BLOCK"], d["VILLAGE"], d["WORK"], d["amount"], month])["WORK"].transform("size")
    d["cluster_size"] = size
    d["cluster_flag"] = (size >= 3) & ~d["duplicate_record"] & (d["VILLAGE"] != "") & (d["amount"] > 0)
    # For an exact-repeat group, count the first row once as the reference and
    # flag subsequent copies. Do not multiply amount/ML alerts across identical copies.
    repeated_group = d["duplicate_group_size"].gt(1)
    reference_row = d["duplicate_role"].eq("Original / reference")
    duplicate_copy = d["duplicate_role"].eq("Duplicate copy")
    for col in ["high_amount_flag", "zero_amount_flag", "ml_flag", "prohibited_flag", "cluster_flag"]:
        d.loc[repeated_group, col] = False
    d.loc[reference_row, "duplicate_record"] = False
    d.loc[duplicate_copy, "duplicate_record"] = True
    # 0-100 rank of how easily the model isolates a record. Not a fraud probability.
    d["ai_score"] = (pd.Series(-model.score_samples(X), index=d.index).rank(pct=True) * 100).round().astype(int) if len(d) >= 100 else 0
    d.loc[reference_row, "ai_score"] = 0
    d.loc[duplicate_copy, "ai_score"] = 100
    rule = d[[c for c, _ in SIGNALS.values() if c != "ml_flag"]].any(axis=1)
    d["source"] = np.select([rule & d["ml_flag"], rule, d["ml_flag"]], ["Rule + AI", "Rule", "AI only"], "None")
    d["risk_score"] = 0
    d["risk_flags"] = ""
    for label, (col, weight) in SIGNALS.items():
        d["risk_score"] += d[col].astype(int) * weight
        d.loc[d[col], "risk_flags"] += label + "; "
    d["risk_score"] = d["risk_score"].clip(upper=100)
    d["risk_flags"] = d["risk_flags"].str.rstrip("; ")
    d["why"] = ""
    ratio = (d["amount"] / d["work_median"].replace(0, np.nan)).round(1)
    for col, text in [
        ("duplicate_record", "This is a later exact copy of an earlier record with the same MP, work, location, date and amount. "),
        ("high_amount_flag", "Amount is " + ratio.astype(str) + " times the median for this work. "),
        ("zero_amount_flag", "No amount recorded. "),
        ("ml_flag", "Amount is unusual against peer records. "),
        ("prohibited_flag", "Description has a word linked to prohibited work; check the actual scope. "),
        ("cluster_flag", d["cluster_size"].astype(str) + " records share MP, village, work, amount and month. "),
    ]:
        value = text if isinstance(text, str) else text[d[col]]
        d.loc[d[col], "why"] += value
    d["flag_count"] = d[[c for c, _ in SIGNALS.values()]].sum(axis=1)
    return d

