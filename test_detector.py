"""Fast smoke tests for the bundled MPLADS dataset and screening engine."""
from pathlib import Path
import pandas as pd
from detector import prepare, SIGNALS
from investigation import search_mp_names

ROOT = Path(__file__).parent
raw = pd.read_csv(ROOT / "data" / "MPLADS.csv", sep=";", dtype=str, encoding="utf-8-sig", low_memory=False)
assert len(raw) == 60359, f"Unexpected row count: {len(raw)}"
result = prepare(raw)
assert len(result) == len(raw)
assert "flag_count" in result.columns
assert result["risk_score"].between(0, 100).all()
assert result[list(col for col, _ in SIGNALS.values())].notna().all().all()
assert result["recommended_date"].notna().all()
assert result["amount"].ge(0).all()
# Duplicate group invariant: one reference row, all later rows are copies.
repeated = result[result["duplicate_group_size"] > 1]
if not repeated.empty:
    counts = repeated.groupby("duplicate_group_id")["duplicate_role"].agg(list)
    assert all(roles.count("Original / reference") == 1 for roles in counts)
    assert all(roles.count("Duplicate copy") == len(roles) - 1 for roles in counts)
assert search_mp_names(["Narendra Example", "A. Name", "Nitin Example", "naveen example"], "N") == ["Narendra Example", "naveen example", "Nitin Example"]
assert search_mp_names(["Narendra Example", "Nitin Example"], "Na") == ["Narendra Example"]
print("PASS: dataset loaded, screening completed, duplicate groups and MP prefix search validated")
print(f"Rows: {len(result):,}")
print(f"Rows with review signals: {(result.flag_count > 0).sum():,}")
print(f"Pending 45+ days at latest dataset date: {result.pending_old_flag.sum():,}")
print("Signals:", {name: int(result[col].sum()) for name, (col, _) in SIGNALS.items()})
print("Reminder: these are screening leads, not confirmed fraud findings.")
