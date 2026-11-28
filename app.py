"""
IT Operations Dashboard
-----------------------
One place for an IT team to see help desk performance, device health,
Active Directory security risks, and onboarding/offboarding compliance.

Run:  streamlit run app.py
"""
from datetime import datetime
from pathlib import Path

import pandas as pd
import plotly.express as px
import streamlit as st

DATA = Path(__file__).parent / "data"

# Thresholds - tweak these to match your organization's policies
STALE_DAYS = 90          # account with no logon in this many days = stale
LOW_DISK_PCT = 10        # free disk below this % = needs attention
REFRESH_YEARS = 4        # devices older than this are due for replacement
NOT_SEEN_DAYS = 30       # in-use device not checked in for this long
SUPPORTED_OS = {"Windows 11 23H2", "Windows 11 24H2"}  # Windows 10 reached end of support Oct 2025

PRIORITY_ORDER = ["Critical", "High", "Medium", "Low"]
COLORS = {"Critical": "#c0392b", "High": "#e67e22", "Medium": "#2e86c1", "Low": "#95a5a6"}

st.set_page_config(page_title="IT Operations Dashboard", page_icon="🖥️", layout="wide")


# ------------------------------------------------------------------ data
@st.cache_data
def load():
    t = pd.read_csv(DATA / "tickets.csv", parse_dates=["Opened", "Closed"])
    a = pd.read_csv(DATA / "assets.csv", parse_dates=["PurchaseDate", "LastSeen"])
    u = pd.read_csv(DATA / "ad_users.csv", parse_dates=["Created", "LastLogonDate", "PasswordLastSet"])
    c = pd.read_csv(DATA / "account_changes.csv", parse_dates=["Date"])
    u["MemberOf"] = u["MemberOf"].fillna("")
    a["AssignedTo"] = a["AssignedTo"].fillna("")
    return t, a, u, c


if not (DATA / "tickets.csv").exists():
    st.error("No data found. Run `python generate_sample_data.py` first, or drop your own CSVs into ./data.")
    st.stop()

tickets, assets, users, changes = load()
# "Today" = the latest date in the data, so sample data always looks current
TODAY = pd.Timestamp(max(tickets["Opened"].max(), users["LastLogonDate"].max())).normalize() + pd.Timedelta(days=1)

# Derived fields
tickets["ResolutionHrs"] = (tickets["Closed"] - tickets["Opened"]).dt.total_seconds() / 3600
tickets["MetSLA"] = tickets["ResolutionHrs"] <= tickets["SLA_Hours"]
tickets["Month"] = tickets["Opened"].dt.to_period("M").dt.to_timestamp()
tickets["AgeHrs"] = (TODAY - tickets["Opened"]).dt.total_seconds() / 3600

assets["DiskFreePct"] = (assets["DiskFree_GB"] / assets["DiskTotal_GB"] * 100).round(1)
assets["AgeYears"] = ((TODAY - assets["PurchaseDate"]).dt.days / 365.25).round(1)
assets["DaysSinceSeen"] = (TODAY - assets["LastSeen"]).dt.days

users["DaysSinceLogon"] = (TODAY - users["LastLogonDate"]).dt.days
users["IsAdmin"] = users["MemberOf"].str.contains("Domain Admins")

# ------------------------------------------------------------------ sidebar
st.sidebar.title("🖥️ IT Ops")
st.sidebar.caption(f"Data as of {(TODAY - pd.Timedelta(days=1)).strftime('%b %d, %Y')}")
range_opt = st.sidebar.selectbox("Ticket date range", ["Last 30 days", "Last 90 days", "Last 180 days"], index=1)
days = int(range_opt.split()[1])
depts = st.sidebar.multiselect("Departments", sorted(tickets["Department"].unique()))
st.sidebar.divider()
st.sidebar.caption("Sample data for a fictional 120-person org. Replace the CSVs in `data/` with real exports "
                   "from AD, your ticketing system and inventory scripts.")

t = tickets[tickets["Opened"] >= TODAY - pd.Timedelta(days=days)]
if depts:
    t = t[t["Department"].isin(depts)]
    users_f = users[users["Department"].isin(depts)]
else:
    users_f = users

# ------------------------------------------------------------------ findings (shared)
stale = users_f[users_f["Enabled"] & (users_f["DaysSinceLogon"] > STALE_DAYS)]
never_expire = users_f[users_f["Enabled"] & users_f["PasswordNeverExpires"]]
admins = users_f[users_f["Enabled"] & users_f["IsAdmin"]]
admins_outside_it = admins[admins["Department"] != "IT"]
disabled_with_groups = users_f[~users_f["Enabled"] & (users_f["MemberOf"] != "")]

in_use = assets[assets["Status"] == "In Use"]
low_disk = in_use[in_use["DiskFreePct"] < LOW_DISK_PCT]
unsupported_os = in_use[~in_use["OS"].isin(SUPPORTED_OS)]
due_refresh = in_use[in_use["AgeYears"] >= REFRESH_YEARS]
missing = in_use[in_use["DaysSinceSeen"] > NOT_SEEN_DAYS]

closed = t[t["Status"] == "Closed"]
open_t = t[t["Status"] != "Closed"]
sla_rate = closed["MetSLA"].mean() * 100 if len(closed) else 0

# ------------------------------------------------------------------ header
st.title("IT Operations Dashboard")
st.caption("Help desk, device inventory, Active Directory security and account lifecycle — in one view.")

tab_over, tab_help, tab_assets, tab_sec, tab_life = st.tabs(
    ["📋 Overview", "🎫 Help Desk", "💻 Assets", "🔐 Security Audit", "👤 Onboarding / Offboarding"])

# ================================================================== OVERVIEW
with tab_over:
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Open tickets", len(open_t))
    c2.metric("SLA met", f"{sla_rate:.0f}%")
    c3.metric("Devices in use", len(in_use))
    security_issues = len(stale) + len(never_expire) + len(admins_outside_it) + len(disabled_with_groups)
    c4.metric("Security findings", security_issues)

    st.subheader("Needs attention")
    items = [
        (len(disabled_with_groups), "🔴", "disabled accounts still have group access",
         "Offboarding didn't remove memberships — former staff could regain access if re-enabled."),
        (len(admins_outside_it), "🔴", "accounts outside IT are Domain Admins",
         "Admin rights should be limited to IT. Review and remove."),
        (len(unsupported_os), "🟠", "in-use devices run an unsupported OS",
         "Windows 10 no longer gets security updates. Plan upgrades or replacements."),
        (len(stale), "🟠", f"enabled accounts haven't signed in for {STALE_DAYS}+ days",
         "Confirm with managers, then disable."),
        (len(never_expire), "🟡", "accounts have passwords set to never expire",
         "Against most password policies unless it's a documented service account."),
        (len(low_disk), "🟡", f"devices have under {LOW_DISK_PCT}% free disk space",
         "Clean up or upgrade before users start opening tickets."),
        (len(missing), "🟡", f"in-use devices haven't checked in for {NOT_SEEN_DAYS}+ days",
         "Could be lost, broken or sitting in a drawer. Follow up with the assigned user."),
        (len(due_refresh), "⚪", f"devices are {REFRESH_YEARS}+ years old",
         "Include in next fiscal year's hardware refresh budget."),
    ]
    for n, icon, text, why in items:
        if n:
            st.markdown(f"{icon} **{n}** {text}  \n<span style='color:gray;font-size:0.9em'>{why}</span>",
                        unsafe_allow_html=True)

    st.subheader("Ticket volume")
    weekly = t.set_index("Opened").resample("W")["TicketID"].count().reset_index(name="Tickets")
    fig = px.area(weekly, x="Opened", y="Tickets")
    fig.update_layout(height=260, margin=dict(l=0, r=0, t=10, b=0), xaxis_title=None)
    st.plotly_chart(fig, width="stretch")

# ================================================================== HELP DESK
with tab_help:
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Tickets", len(t))
    c2.metric("Median resolution", f"{closed['ResolutionHrs'].median():.1f} hrs" if len(closed) else "—")
    c3.metric("SLA met", f"{sla_rate:.0f}%")
    c4.metric("Open > 3 days", int((open_t["AgeHrs"] > 72).sum()))

    left, right = st.columns(2)
    with left:
        st.markdown("**Tickets by category**")
        cat = t["Category"].value_counts().sort_values().reset_index()
        fig = px.bar(cat, x="count", y="Category", orientation="h")
        fig.update_layout(height=340, margin=dict(l=0, r=0, t=10, b=0), xaxis_title="Tickets", yaxis_title=None)
        st.plotly_chart(fig, width="stretch")
    with right:
        st.markdown("**Median hours to resolve, by category**")
        res = closed.groupby("Category")["ResolutionHrs"].median().sort_values().reset_index()
        fig = px.bar(res, x="ResolutionHrs", y="Category", orientation="h")
        fig.update_layout(height=340, margin=dict(l=0, r=0, t=10, b=0), xaxis_title="Hours", yaxis_title=None)
        st.plotly_chart(fig, width="stretch")

    left, right = st.columns(2)
    with left:
        st.markdown("**SLA compliance by priority**")
        sla = closed.groupby("Priority")["MetSLA"].mean().mul(100).reindex(PRIORITY_ORDER).dropna().reset_index()
        fig = px.bar(sla, x="Priority", y="MetSLA", color="Priority", color_discrete_map=COLORS)
        fig.update_layout(height=300, showlegend=False, margin=dict(l=0, r=0, t=10, b=0),
                          yaxis_title="% within SLA", yaxis_range=[0, 100], xaxis_title=None)
        st.plotly_chart(fig, width="stretch")
    with right:
        st.markdown("**Tickets by department**")
        d = t["Department"].value_counts().reset_index()
        fig = px.bar(d, x="Department", y="count")
        fig.update_layout(height=300, margin=dict(l=0, r=0, t=10, b=0), yaxis_title="Tickets", xaxis_title=None)
        st.plotly_chart(fig, width="stretch")

    top = t["Category"].value_counts()
    if len(top):
        share = top.iloc[0] / len(t) * 100
        st.info(f"💡 **{top.index[0]}** makes up {share:.0f}% of tickets. A self-service option or a "
                f"knowledge-base article for this category would cut the most volume.")

    st.markdown("**Open tickets**")
    st.dataframe(open_t.sort_values("Opened")[["TicketID", "Opened", "Status", "Priority", "Category",
                                               "Department", "AssignedTech"]],
                 hide_index=True, width="stretch")

# ================================================================== ASSETS
with tab_assets:
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Total devices", len(assets))
    c2.metric("In use", len(in_use))
    c3.metric("Spare (in stock)", int((assets["Status"] == "In Stock").sum()))
    c4.metric("Avg. device age", f"{in_use['AgeYears'].mean():.1f} yrs")

    left, right = st.columns(2)
    with left:
        st.markdown("**OS versions (in-use devices)**")
        os_c = in_use["OS"].value_counts().reset_index()
        os_c["Supported"] = os_c["OS"].isin(SUPPORTED_OS).map({True: "Supported", False: "End of support"})
        fig = px.bar(os_c, x="OS", y="count", color="Supported",
                     color_discrete_map={"Supported": "#2e86c1", "End of support": "#c0392b"})
        fig.update_layout(height=300, margin=dict(l=0, r=0, t=10, b=0), yaxis_title="Devices",
                          xaxis_title=None, legend_title=None)
        st.plotly_chart(fig, width="stretch")
    with right:
        st.markdown("**Device age**")
        fig = px.histogram(in_use, x="AgeYears", nbins=12)
        fig.add_vline(x=REFRESH_YEARS, line_dash="dash", line_color="#c0392b",
                      annotation_text="Refresh threshold")
        fig.update_layout(height=300, margin=dict(l=0, r=0, t=10, b=0), xaxis_title="Years",
                          yaxis_title="Devices")
        st.plotly_chart(fig, width="stretch")

    st.markdown("**Devices needing action**")
    flags = in_use.copy()
    flags["Issues"] = ""
    flags.loc[flags["DiskFreePct"] < LOW_DISK_PCT, "Issues"] += "Low disk; "
    flags.loc[~flags["OS"].isin(SUPPORTED_OS), "Issues"] += "Unsupported OS; "
    flags.loc[flags["AgeYears"] >= REFRESH_YEARS, "Issues"] += "Due for refresh; "
    flags.loc[flags["DaysSinceSeen"] > NOT_SEEN_DAYS, "Issues"] += "Not seen recently; "
    flags = flags[flags["Issues"] != ""]
    flags["Issues"] = flags["Issues"].str.rstrip("; ")
    st.dataframe(flags[["AssetTag", "Hostname", "Model", "OS", "AssignedTo", "AgeYears", "DiskFreePct",
                        "DaysSinceSeen", "Issues"]].sort_values("Issues"),
                 hide_index=True, width="stretch")
    st.download_button("⬇️ Download as CSV", flags.to_csv(index=False), "devices_needing_action.csv")

    with st.expander("Full inventory"):
        st.dataframe(assets.drop(columns=["DiskFreePct", "AgeYears", "DaysSinceSeen"]),
                     hide_index=True, width="stretch")

# ================================================================== SECURITY
with tab_sec:
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Enabled accounts", int(users_f["Enabled"].sum()))
    c2.metric(f"Stale ({STALE_DAYS}+ days)", len(stale))
    c3.metric("Domain Admins", len(admins))
    c4.metric("Password never expires", len(never_expire))

    def section(title, df, cols, why):
        st.markdown(f"**{title}** ({len(df)})")
        st.caption(why)
        if len(df):
            st.dataframe(df[cols], hide_index=True, width="stretch")
        else:
            st.success("No findings.")

    section("Disabled accounts that still have group memberships", disabled_with_groups,
            ["SamAccountName", "DisplayName", "Department", "LastLogonDate", "MemberOf"],
            "Offboarding should remove all groups. If one of these accounts is re-enabled, access comes back.")
    section("Domain Admins outside IT", admins_outside_it,
            ["SamAccountName", "DisplayName", "Department", "LastLogonDate"],
            "Least privilege: only IT staff who need it should have domain-wide admin rights.")
    section(f"Stale accounts (no sign-in for {STALE_DAYS}+ days)", stale.sort_values("DaysSinceLogon", ascending=False),
            ["SamAccountName", "DisplayName", "Department", "LastLogonDate", "DaysSinceLogon"],
            "Unused accounts are a common way in for attackers. Confirm with the manager, then disable.")
    section("Passwords set to never expire", never_expire,
            ["SamAccountName", "DisplayName", "Department", "PasswordLastSet"],
            "Allowed only for documented service accounts.")
    section("All Domain Admins", admins,
            ["SamAccountName", "DisplayName", "Department", "LastLogonDate"],
            "Review this list every quarter.")

    report = pd.concat([
        disabled_with_groups.assign(Finding="Disabled account with group access"),
        admins_outside_it.assign(Finding="Domain Admin outside IT"),
        stale.assign(Finding=f"Stale account ({STALE_DAYS}+ days)"),
        never_expire.assign(Finding="Password never expires"),
    ])[["Finding", "SamAccountName", "DisplayName", "Department", "LastLogonDate"]]
    st.download_button("⬇️ Download audit report (CSV)", report.to_csv(index=False),
                       f"ad_audit_{TODAY.strftime('%Y%m%d')}.csv")

# ================================================================== LIFECYCLE
with tab_life:
    ch = changes[changes["Date"] >= TODAY - pd.Timedelta(days=365)]
    if depts:
        ch = ch[ch["Department"].isin(depts)]
    onb = ch[ch["Action"] == "Onboard"]
    off = ch[ch["Action"] == "Offboard"]
    off_ok = (off["GroupsRemoved"] == "Yes").mean() * 100 if len(off) else 100

    c1, c2, c3 = st.columns(3)
    c1.metric("Onboarded (12 mo)", len(onb))
    c2.metric("Offboarded (12 mo)", len(off))
    c3.metric("Offboarding fully complete", f"{off_ok:.0f}%",
              help="Share of offboarded accounts that had all group memberships removed.")

    monthly = ch.assign(Month=ch["Date"].dt.to_period("M").dt.to_timestamp()) \
                .groupby(["Month", "Action"]).size().reset_index(name="Accounts")
    fig = px.bar(monthly, x="Month", y="Accounts", color="Action", barmode="group",
                 color_discrete_map={"Onboard": "#27ae60", "Offboard": "#7f8c8d"})
    fig.update_layout(height=300, margin=dict(l=0, r=0, t=10, b=0), xaxis_title=None, legend_title=None)
    st.plotly_chart(fig, width="stretch")

    incomplete = off[off["GroupsRemoved"] == "No"]
    st.markdown(f"**Incomplete offboardings** ({len(incomplete)})")
    st.caption("Account was disabled but group memberships were not removed. Re-run the offboarding script.")
    if len(incomplete):
        st.dataframe(incomplete[["Date", "SamAccountName", "Department", "PerformedBy"]],
                     hide_index=True, width="stretch")
    else:
        st.success("All offboardings complete.")

    st.markdown("**Change log**")
    st.dataframe(ch.sort_values("Date", ascending=False), hide_index=True, width="stretch")
