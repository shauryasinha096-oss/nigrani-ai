"""Role-based view and ranked alerts. A view filter for the demo, not access control."""
import plotly.express as px
import streamlit as st

ROLES = {"Ministry": None, "State Nodal Authority": "STATE", "District Authority": "IDA",
         "Member of Parliament": "MP NAME"}
ACTIONS = {
    "duplicate_record": "Compare the sanction papers and site of the matching records.",
    "high_amount_flag": "Check the cost estimate against similar works.",
    "zero_amount_flag": "Correct or confirm the recorded amount.",
    "ml_flag": "Review why the amount differs from peers.",
    "prohibited_flag": "Verify eligibility under the guidelines.",
    "cluster_flag": "Check whether similar works are separate and needed.",
}


def role_filter(data):
    with st.sidebar:
        st.header("View as")
        role = st.selectbox("Role", list(ROLES))
        column = ROLES[role]
        if column is None or column not in data.columns:
            return data, "All India"
        choice = st.selectbox("Select", sorted(x for x in data[column].unique() if x))
    return data[data[column] == choice], choice


def command_centre(data, scope):
    st.subheader(f"Command centre: {scope}")
    flagged = data[data["flag_count"] > 0]
    high = flagged[flagged["risk_score"] >= 70]
    a, b, c, d = st.columns(4)
    a.metric("High-risk alerts", f"{len(high):,}")
    b.metric("Records to review", f"{len(flagged):,}")
    c.metric("Recommended amount flagged", f"₹{flagged['amount'].sum() / 1e7:,.1f} Cr")
    d.metric("Pending over 45 days", f"{int(data['pending_old_flag'].sum()):,}")
    if flagged.empty:
        st.success("No alerts in this view.")
        return
    level = "state" if scope == "All India" else "work"
    top = flagged.groupby(level).size().nlargest(10).rename("records").reset_index()
    st.plotly_chart(px.bar(top, x="records", y=level, orientation="h",
                           title=f"Records to review by {level}"), width="stretch")
    st.markdown("#### Priority alerts")
    for _, r in flagged.sort_values(["risk_score", "amount"], ascending=False).head(10).iterrows():
        icon = "🔴" if r["risk_score"] >= 70 else ("🟠" if r["risk_score"] >= 35 else "🟡")
        with st.expander(f"{icon} {r['risk_score']} · ₹{r['amount']:,.0f} · {r['work'][:80]}"):
            st.write(f"**MP:** {r['MP NAME']}  \n**Office:** {r.get('IDA', '')}  \n**Why:** {r['why']}")
            for column, action in ACTIONS.items():
                if r[column]:
                    st.write(f"- {action}")
