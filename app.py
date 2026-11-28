"""
IT Operations Dashboard
-----------------------
One place for an IT team to see help desk performance, device health,
Active Directory security risks, and onboarding/offboarding compliance.

Run:  streamlit run app.py
"""
from pathlib import Path

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

DATA = Path(__file__).parent / "data"
ORG_NAME = "Harborview Associates"

# Thresholds - tweak these to match your organization's policies
STALE_DAYS = 90          # account with no logon in this many days = stale
LOW_DISK_PCT = 10        # free disk below this % = needs attention
REFRESH_YEARS = 4        # devices older than this are due for replacement
NOT_SEEN_DAYS = 30       # in-use device not checked in for this long
SLA_TARGET = 90          # % of tickets that should be resolved within SLA
SUPPORTED_OS = {"Windows 11 23H2", "Windows 11 24H2"}  # Windows 10 reached end of support Oct 2025

# Design tokens
INK = "#16233A"
MUTED = "#5B6878"
RULE = "#DCE2E9"
GRID = "#E9EDF2"
BLUE = "#2370CD"        # primary data color
BLUE_LIGHT = "#9DC8F7"  # de-emphasized bars
ORANGE = "#F47230"      # second series only
SEVERITY = {            # reserved for findings, always shown with a text label
    "Critical": "#B42318",
    "High": "#B54708",
    "Medium": "#8A6A00",
    "Low": "#5B6878",
}
PRIORITY_ORDER = ["Critical", "High", "Medium", "Low"]

st.set_page_config(page_title="IT Operations", layout="wide")

# ------------------------------------------------------------------ styles
st.markdown(f"""
<style>
  .block-container {{ padding-top: 2.2rem; padding-bottom: 4rem; max-width: 1280px; }}
  html, body, [class*="st-"] {{ font-variant-numeric: tabular-nums; }}
  h1, h2, h3 {{ letter-spacing: -0.01em; }}

  /* Header */
  .hdr {{ display: flex; justify-content: space-between; align-items: flex-end;
          border-bottom: 2px solid {INK}; padding-bottom: .9rem; margin-bottom: 1.2rem; }}
  .hdr h1 {{ font-size: 1.9rem; font-weight: 700; margin: 0; padding: 0; color: {INK}; line-height: 1.1; }}
  .hdr .org {{ color: {MUTED}; font-size: .95rem; margin-top: .35rem; }}
  .hdr .asof {{ color: {MUTED}; font-size: .9rem; text-align: right; }}
  .hdr .asof b {{ color: {INK}; font-weight: 600; }}

  /* Tabs */
  .stTabs [data-baseweb="tab-list"] {{ gap: 1.75rem; border-bottom: 1px solid {RULE}; }}
  .stTabs [data-baseweb="tab"] {{ padding: .6rem 0; font-weight: 500; color: {MUTED}; }}
  .stTabs [aria-selected="true"] {{ color: {INK}; font-weight: 600; }}
  .stTabs [data-baseweb="tab-highlight"] {{ background: {INK}; height: 2px; }}

  /* KPI strip: one row divided by rules, not separate cards */
  .kpis {{ display: grid; grid-template-columns: repeat(var(--n), 1fr); background: #fff;
           border: 1px solid {RULE}; border-radius: 4px; margin: .4rem 0 1.6rem; }}
  .kpi {{ padding: 1rem 1.25rem; border-left: 1px solid {RULE}; }}
  .kpi:first-child {{ border-left: none; }}
  .kpi .l {{ color: {MUTED}; font-size: .85rem; }}
  .kpi .v {{ color: {INK}; font-size: 1.9rem; font-weight: 600; line-height: 1.2; margin-top: .2rem; }}
  .kpi .n {{ color: {MUTED}; font-size: .8rem; margin-top: .15rem; }}
  .kpi .n.bad {{ color: {SEVERITY["Critical"]}; }}

  /* Triage queue */
  .queue {{ background: #fff; border: 1px solid {RULE}; border-radius: 4px; }}
  .q {{ display: grid; grid-template-columns: 78px 56px 1fr 130px; align-items: center;
        gap: 1rem; padding: .95rem 1.25rem; border-top: 1px solid {RULE}; }}
  .q:first-child {{ border-top: none; }}
  .q .sev {{ font-size: .78rem; font-weight: 600; padding: .2rem .55rem; border-radius: 3px;
             justify-self: start; border: 1px solid currentColor; }}
  .q .cnt {{ font-size: 1.75rem; font-weight: 700; color: {INK}; text-align: right; }}
  .q .t {{ color: {INK}; font-weight: 600; font-size: 1rem; }}
  .q .w {{ color: {MUTED}; font-size: .88rem; margin-top: .15rem; max-width: 68ch; }}
  .q .area {{ color: {MUTED}; font-size: .85rem; text-align: right; }}
  @media (max-width: 760px) {{
    .q {{ grid-template-columns: 72px 1fr; }}
    .q .sev, .q .area {{ display: none; }}
    .kpis {{ grid-template-columns: repeat(2, 1fr); }}
    .kpi:nth-child(3) {{ border-left: none; }}
  }}

  /* Section headings and notes */
  .sec {{ font-size: 1.05rem; font-weight: 600; color: {INK}; margin: 1.6rem 0 .2rem; }}
  .sub {{ color: {MUTED}; font-size: .88rem; margin-bottom: .6rem; max-width: 75ch; }}
  .note {{ border-left: 3px solid {BLUE}; background: #fff; padding: .8rem 1rem;
           color: {INK}; font-size: .93rem; margin: 1rem 0 .4rem; max-width: 90ch; }}
  .empty {{ color: {MUTED}; font-size: .9rem; padding: .5rem 0 1rem; }}
  .foot {{ color: {MUTED}; font-size: .8rem; margin-top: 3rem; border-top: 1px solid {RULE}; padding-top: .8rem; }}

  [data-testid="stVerticalBlockBorderWrapper"] {{ background: #fff; }}
  [data-testid="stDownloadButton"] button {{ font-weight: 500; }}
</style>
""", unsafe_allow_html=True)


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
    st.error("No data found. Run `python generate_sample_data.py`, or add your own CSVs to the data folder.")
    st.stop()

tickets, assets, users, changes = load()
# "Today" = the day after the latest record, so sample data always looks current
TODAY = pd.Timestamp(max(tickets["Opened"].max(), users["LastLogonDate"].max())).normalize() + pd.Timedelta(days=1)

tickets["ResolutionHrs"] = (tickets["Closed"] - tickets["Opened"]).dt.total_seconds() / 3600
tickets["MetSLA"] = tickets["ResolutionHrs"] <= tickets["SLA_Hours"]
tickets["AgeHrs"] = (TODAY - tickets["Opened"]).dt.total_seconds() / 3600

assets["DiskFreePct"] = (assets["DiskFree_GB"] / assets["DiskTotal_GB"] * 100).round(1)
assets["AgeYears"] = ((TODAY - assets["PurchaseDate"]).dt.days / 365.25).round(1)
assets["DaysSinceSeen"] = (TODAY - assets["LastSeen"]).dt.days

users["DaysSinceLogon"] = (TODAY - users["LastLogonDate"]).dt.days
users["IsAdmin"] = users["MemberOf"].str.contains("Domain Admins")


# ------------------------------------------------------------------ helpers
def kpi_strip(items):
    cells = "".join(
        f"<div class='kpi'><div class='l'>{label}</div><div class='v'>{value}</div>"
        f"<div class='n{' bad' if bad else ''}'>{note}</div></div>"
        for label, value, note, bad in items)
    st.markdown(f"<div class='kpis' style='--n:{len(items)}'>{cells}</div>", unsafe_allow_html=True)


def heading(title, sub=None):
    st.markdown(f"<div class='sec'>{title}</div>" + (f"<div class='sub'>{sub}</div>" if sub else ""),
                unsafe_allow_html=True)


def style(fig, height=300, legend=False):
    fig.update_layout(
        height=height, margin=dict(l=0, r=8, t=8, b=0),
        font=dict(family="Public Sans, sans-serif", size=13, color=MUTED),
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        showlegend=legend, legend=dict(orientation="h", y=1.08, x=0, title=None, font=dict(color=INK)),
        hoverlabel=dict(bgcolor="#fff", bordercolor=RULE, font=dict(family="Public Sans", color=INK, size=13)),
        barcornerradius=3, bargap=0.35,
    )
    fig.update_xaxes(showgrid=False, linecolor=RULE, ticks="", title=None, tickfont=dict(color=MUTED))
    fig.update_yaxes(gridcolor=GRID, zeroline=False, linecolor=RULE, ticks="", title=None,
                     tickfont=dict(color=MUTED))
    return fig


def chart(fig):
    st.plotly_chart(fig, width="stretch", config={"displayModeBar": False})


def plural(n, one, many):
    return one if n == 1 else many


# ------------------------------------------------------------------ header + filters
st.markdown(f"""
<div class='hdr'>
  <div><h1>IT operations</h1><div class='org'>{ORG_NAME}</div></div>
  <div class='asof'>Data through <b>{(TODAY - pd.Timedelta(days=1)).strftime('%B %-d, %Y')}</b></div>
</div>""", unsafe_allow_html=True)

f1, f2, _ = st.columns([1.1, 2, 1.4])
with f1:
    range_opt = st.segmented_control("Tickets from the last", ["30 days", "90 days", "180 days"],
                                     default="90 days", key="range") or "90 days"
with f2:
    depts = st.multiselect("Department", sorted(tickets["Department"].unique()), placeholder="All departments")
days = int(range_opt.split()[0])

t = tickets[tickets["Opened"] >= TODAY - pd.Timedelta(days=days)]
users_f = users[users["Department"].isin(depts)] if depts else users
if depts:
    t = t[t["Department"].isin(depts)]

# ------------------------------------------------------------------ findings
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

tab_over, tab_help, tab_assets, tab_sec, tab_life = st.tabs(
    ["Overview", "Help desk", "Devices", "Security audit", "Account lifecycle"])

# ================================================================== OVERVIEW
with tab_over:
    security_issues = len(stale) + len(never_expire) + len(admins_outside_it) + len(disabled_with_groups)
    kpi_strip([
        ("Open tickets", len(open_t), f"{int((open_t['AgeHrs'] > 72).sum())} older than 3 days", False),
        ("Resolved within SLA", f"{sla_rate:.0f}%", f"Target {SLA_TARGET}%", sla_rate < SLA_TARGET),
        ("Devices in use", len(in_use), f"{int((assets['Status'] == 'In Stock').sum())} spares in stock", False),
        ("Security findings", security_issues, "Across Active Directory", security_issues > 0),
    ])

    heading("Needs attention", "Ranked by risk. The right column shows which tab has the full list.")
    items = [
        ("Critical", len(disabled_with_groups),
         plural(len(disabled_with_groups), "disabled account still has group access", "disabled accounts still have group access"),
         "Offboarding didn't remove memberships, so access returns if the account is re-enabled.", "Security audit"),
        ("Critical", len(admins_outside_it),
         plural(len(admins_outside_it), "Domain Admin outside the IT department", "Domain Admins outside the IT department"),
         "Admin rights should be limited to IT staff who need them.", "Security audit"),
        ("High", len(unsupported_os),
         plural(len(unsupported_os), "device on Windows 10", "devices on Windows 10"),
         "Windows 10 no longer receives security updates. Upgrade or replace.", "Devices"),
        ("High", len(stale),
         plural(len(stale), f"account unused for {STALE_DAYS}+ days", f"accounts unused for {STALE_DAYS}+ days"),
         "Confirm with the manager, then disable.", "Security audit"),
        ("Medium", len(never_expire),
         plural(len(never_expire), "password set to never expire", "passwords set to never expire"),
         "Only documented service accounts should be exempt.", "Security audit"),
        ("Medium", len(low_disk),
         plural(len(low_disk), f"device under {LOW_DISK_PCT}% free disk", f"devices under {LOW_DISK_PCT}% free disk"),
         "Clean up before it turns into a ticket.", "Devices"),
        ("Medium", len(missing),
         plural(len(missing), f"device not seen in {NOT_SEEN_DAYS}+ days", f"devices not seen in {NOT_SEEN_DAYS}+ days"),
         "Could be lost, broken or unused. Check with the assigned user.", "Devices"),
        ("Low", len(due_refresh),
         plural(len(due_refresh), f"device {REFRESH_YEARS}+ years old", f"devices {REFRESH_YEARS}+ years old"),
         "Add to next year's hardware refresh budget.", "Devices"),
    ]
    rows = "".join(
        f"<div class='q'><span class='sev' style='color:{SEVERITY[sev]}'>{sev}</span>"
        f"<span class='cnt'>{n}</span><div><div class='t'>{title}</div><div class='w'>{why}</div></div>"
        f"<span class='area'>{area}</span></div>"
        for sev, n, title, why, area in items if n)
    st.markdown(f"<div class='queue'>{rows}</div>" if rows else "<div class='empty'>Nothing needs attention.</div>",
                unsafe_allow_html=True)

    heading("Tickets per week")
    weekly = t.set_index("Opened").resample("W-MON", label="left", closed="left")["TicketID"].count()
    weekly = weekly.iloc[:-1] if len(weekly) > 1 else weekly  # drop the partial current week
    fig = go.Figure(go.Scatter(x=weekly.index, y=weekly.values, mode="lines+markers",
                               line=dict(color=BLUE, width=2), marker=dict(size=7, color=BLUE,
                               line=dict(color="#fff", width=2)),
                               hovertemplate="Week of %{x|%b %-d}<br><b>%{y} tickets</b><extra></extra>"))
    chart(style(fig, 240))

# ================================================================== HELP DESK
with tab_help:
    kpi_strip([
        ("Tickets", len(t), f"Last {days} days", False),
        ("Median time to resolve", f"{closed['ResolutionHrs'].median():.1f} h" if len(closed) else "N/A",
         "Closed tickets", False),
        ("Resolved within SLA", f"{sla_rate:.0f}%", f"Target {SLA_TARGET}%", sla_rate < SLA_TARGET),
        ("Open more than 3 days", int((open_t["AgeHrs"] > 72).sum()), f"{len(open_t)} open in total", False),
    ])

    top = t["Category"].value_counts()
    if len(top):
        share = top.iloc[0] / len(t) * 100
        st.markdown(f"<div class='note'><b>{top.index[0]}</b> accounts for {share:.0f}% of tickets. "
                    f"A self-service reset or a knowledge-base article here would remove the most volume.</div>",
                    unsafe_allow_html=True)

    left, right = st.columns(2, gap="large")
    with left:
        heading("Tickets by category")
        cat = t["Category"].value_counts().sort_values().reset_index()
        cat["c"] = [BLUE if i == len(cat) - 1 else BLUE_LIGHT for i in range(len(cat))]
        fig = go.Figure(go.Bar(x=cat["count"], y=cat["Category"], orientation="h", marker_color=cat["c"],
                               text=cat["count"], textposition="outside", textfont=dict(color=INK),
                               hovertemplate="%{y}<br><b>%{x} tickets</b><extra></extra>", cliponaxis=False))
        fig = style(fig, 360)
        fig.update_xaxes(showticklabels=False, range=[0, (cat["count"].max() or 1) * 1.1])
        chart(fig)
    with right:
        heading("Median hours to resolve")
        res = closed.groupby("Category")["ResolutionHrs"].median().sort_values().reset_index()
        fig = go.Figure(go.Bar(x=res["ResolutionHrs"], y=res["Category"], orientation="h", marker_color=BLUE,
                               text=res["ResolutionHrs"].round(1), textposition="outside", textfont=dict(color=INK),
                               hovertemplate="%{y}<br><b>%{x:.1f} hours</b><extra></extra>", cliponaxis=False))
        fig = style(fig, 360)
        fig.update_xaxes(showticklabels=False, range=[0, (res["ResolutionHrs"].max() or 1) * 1.12])
        chart(fig)

    left, right = st.columns(2, gap="large")
    with left:
        heading("Resolved within SLA, by priority", f"Dashed line is the {SLA_TARGET}% target.")
        sla = closed.groupby("Priority")["MetSLA"].mean().mul(100).reindex(PRIORITY_ORDER).dropna().reset_index()
        fig = go.Figure(go.Bar(x=sla["Priority"], y=sla["MetSLA"], marker_color=BLUE, width=0.5,
                               text=sla["MetSLA"].round(0).astype(int).astype(str) + "%", textposition="outside",
                               textfont=dict(color=INK), cliponaxis=False,
                               hovertemplate="%{x}<br><b>%{y:.0f}% within SLA</b><extra></extra>"))
        fig.add_hline(y=SLA_TARGET, line_dash="dash", line_color=INK, line_width=1)
        fig = style(fig, 280)
        fig.update_yaxes(range=[0, 105], ticksuffix="%")
        chart(fig)
    with right:
        heading("Tickets by department")
        d = t["Department"].value_counts().reset_index()
        fig = go.Figure(go.Bar(x=d["Department"], y=d["count"], marker_color=BLUE,
                               hovertemplate="%{x}<br><b>%{y} tickets</b><extra></extra>"))
        chart(style(fig, 280))

    heading("Open tickets", "Oldest first.")
    st.dataframe(open_t.sort_values("Opened")[["TicketID", "Opened", "Status", "Priority", "Category",
                                               "Department", "AssignedTech"]],
                 hide_index=True, width="stretch",
                 column_config={"Opened": st.column_config.DatetimeColumn(format="MMM D, h:mm a"),
                                "TicketID": "Ticket", "AssignedTech": "Assigned to"})

# ================================================================== DEVICES
with tab_assets:
    kpi_strip([
        ("Total devices", len(assets), f"{len(in_use)} in use", False),
        ("On Windows 10", len(unsupported_os), "End of support", len(unsupported_os) > 0),
        ("Average age", f"{in_use['AgeYears'].mean():.1f} yrs", f"Refresh at {REFRESH_YEARS} years", False),
        ("Spares in stock", int((assets["Status"] == "In Stock").sum()), "Ready to deploy", False),
    ])

    left, right = st.columns(2, gap="large")
    with left:
        heading("Operating system", "In-use devices.")
        os_c = in_use["OS"].value_counts().reindex(sorted(in_use["OS"].unique())).reset_index()
        os_c["Support"] = os_c["OS"].isin(SUPPORTED_OS).map({True: "Supported", False: "End of support"})
        fig = px.bar(os_c, x="OS", y="count", color="Support", text="count",
                     color_discrete_map={"Supported": BLUE, "End of support": SEVERITY["Critical"]})
        fig.update_traces(width=0.5, textposition="outside", textfont=dict(color=INK), cliponaxis=False,
                          hovertemplate="%{x}<br><b>%{y} devices</b><extra></extra>")
        chart(style(fig, 280, legend=True))
    with right:
        heading("Device age", f"Years since purchase. Dashed line marks the {REFRESH_YEARS}-year refresh point.")
        fig = go.Figure(go.Histogram(x=in_use["AgeYears"], xbins=dict(size=0.5), marker_color=BLUE,
                                     marker_line=dict(color="#fff", width=2),
                                     hovertemplate="%{x} years<br><b>%{y} devices</b><extra></extra>"))
        fig.add_vline(x=REFRESH_YEARS, line_dash="dash", line_color=INK, line_width=1)
        fig = style(fig, 280)
        fig.update_layout(bargap=0.05)
        fig.update_xaxes(dtick=1)
        chart(fig)

    flags = in_use.copy()
    flags["Issues"] = ""
    flags.loc[~flags["OS"].isin(SUPPORTED_OS), "Issues"] += "Windows 10, "
    flags.loc[flags["DiskFreePct"] < LOW_DISK_PCT, "Issues"] += "Low disk, "
    flags.loc[flags["DaysSinceSeen"] > NOT_SEEN_DAYS, "Issues"] += "Not seen recently, "
    flags.loc[flags["AgeYears"] >= REFRESH_YEARS, "Issues"] += "Due for refresh, "
    flags = flags[flags["Issues"] != ""]
    flags["Issues"] = flags["Issues"].str.rstrip(", ")

    heading(f"Devices needing action ({len(flags)})")
    st.dataframe(flags[["AssetTag", "Hostname", "Model", "OS", "AssignedTo", "AgeYears", "DiskFreePct",
                        "DaysSinceSeen", "Issues"]].sort_values("Issues"),
                 hide_index=True, width="stretch",
                 column_config={"AssetTag": "Asset tag", "AssignedTo": "Assigned to",
                                "AgeYears": st.column_config.NumberColumn("Age (yrs)", format="%.1f"),
                                "DiskFreePct": st.column_config.ProgressColumn("Free disk", format="%.0f%%",
                                                                               min_value=0, max_value=100),
                                "DaysSinceSeen": "Days since seen"})
    st.download_button("Download this list (CSV)", flags.to_csv(index=False), "devices_needing_action.csv")

    with st.expander("Full inventory"):
        st.dataframe(assets.drop(columns=["DiskFreePct", "AgeYears", "DaysSinceSeen"]),
                     hide_index=True, width="stretch")

# ================================================================== SECURITY
with tab_sec:
    kpi_strip([
        ("Enabled accounts", int(users_f["Enabled"].sum()), f"{int((~users_f['Enabled']).sum())} disabled", False),
        (f"Unused {STALE_DAYS}+ days", len(stale), "Candidates to disable", len(stale) > 0),
        ("Domain Admins", len(admins), f"{len(admins_outside_it)} outside IT", len(admins_outside_it) > 0),
        ("Password never expires", len(never_expire), "Policy exceptions", len(never_expire) > 0),
    ])

    def finding(sev, title, df, cols, why, labels=None):
        st.markdown(f"<div class='sec'><span class='sev-inline' style='color:{SEVERITY[sev]};font-size:.8rem;"
                    f"font-weight:600;border:1px solid currentColor;border-radius:3px;padding:.1rem .45rem;"
                    f"margin-right:.6rem;vertical-align:2px'>{sev}</span>{title} ({len(df)})</div>"
                    f"<div class='sub'>{why}</div>", unsafe_allow_html=True)
        if len(df):
            st.dataframe(df[cols], hide_index=True, width="stretch", column_config=labels or {})
        else:
            st.markdown("<div class='empty'>No findings.</div>", unsafe_allow_html=True)

    names = {"SamAccountName": "Username", "DisplayName": "Name", "MemberOf": "Groups",
             "LastLogonDate": st.column_config.DateColumn("Last sign-in", format="MMM D, YYYY"),
             "PasswordLastSet": st.column_config.DateColumn("Password set", format="MMM D, YYYY"),
             "DaysSinceLogon": "Days unused"}
    finding("Critical", "Disabled accounts with group memberships", disabled_with_groups,
            ["SamAccountName", "DisplayName", "Department", "LastLogonDate", "MemberOf"],
            "Offboarding should remove every group. If one of these accounts is re-enabled, its access comes back.",
            names)
    finding("Critical", "Domain Admins outside IT", admins_outside_it,
            ["SamAccountName", "DisplayName", "Department", "LastLogonDate"],
            "Least privilege: only IT staff who need it should have domain-wide admin rights.", names)
    finding("High", f"Accounts unused for {STALE_DAYS}+ days", stale.sort_values("DaysSinceLogon", ascending=False),
            ["SamAccountName", "DisplayName", "Department", "LastLogonDate", "DaysSinceLogon"],
            "Unused accounts are a common way in for attackers. Confirm with the manager, then disable.", names)
    finding("Medium", "Passwords set to never expire", never_expire,
            ["SamAccountName", "DisplayName", "Department", "PasswordLastSet"],
            "Allowed only for documented service accounts.", names)

    heading(f"All Domain Admins ({len(admins)})", "Review this list every quarter.")
    st.dataframe(admins[["SamAccountName", "DisplayName", "Department", "LastLogonDate"]],
                 hide_index=True, width="stretch", column_config=names)

    report = pd.concat([
        disabled_with_groups.assign(Finding="Disabled account with group access"),
        admins_outside_it.assign(Finding="Domain Admin outside IT"),
        stale.assign(Finding=f"Unused {STALE_DAYS}+ days"),
        never_expire.assign(Finding="Password never expires"),
    ])[["Finding", "SamAccountName", "DisplayName", "Department", "LastLogonDate"]]
    st.download_button("Download audit report (CSV)", report.to_csv(index=False),
                       f"ad_audit_{TODAY.strftime('%Y%m%d')}.csv", type="primary")

# ================================================================== LIFECYCLE
with tab_life:
    ch = changes[changes["Date"] >= TODAY - pd.Timedelta(days=365)]
    if depts:
        ch = ch[ch["Department"].isin(depts)]
    onb = ch[ch["Action"] == "Onboard"]
    off = ch[ch["Action"] == "Offboard"]
    off_ok = (off["GroupsRemoved"] == "Yes").mean() * 100 if len(off) else 100
    incomplete = off[off["GroupsRemoved"] == "No"]

    kpi_strip([
        ("Onboarded", len(onb), "Past 12 months", False),
        ("Offboarded", len(off), "Past 12 months", False),
        ("Offboardings complete", f"{off_ok:.0f}%", f"{len(incomplete)} still have group access", len(incomplete) > 0),
    ])

    heading("Accounts created and disabled per month")
    monthly = ch.assign(Month=ch["Date"].dt.to_period("M").dt.to_timestamp()) \
                .groupby(["Month", "Action"]).size().reset_index(name="Accounts")
    monthly["Action"] = monthly["Action"].map({"Onboard": "Onboarded", "Offboard": "Offboarded"})
    fig = px.bar(monthly, x="Month", y="Accounts", color="Action", barmode="group",
                 color_discrete_map={"Onboarded": BLUE, "Offboarded": ORANGE},
                 category_orders={"Action": ["Onboarded", "Offboarded"]})
    fig.update_traces(marker_line=dict(color="#fff", width=2),
                      hovertemplate="%{x|%B %Y}<br><b>%{y} accounts</b><extra></extra>")
    fig = style(fig, 280, legend=True)
    fig.update_xaxes(dtick="M1", tickformat="%b")
    fig.update_yaxes(dtick=1)
    chart(fig)

    heading(f"Incomplete offboardings ({len(incomplete)})",
            "The account was disabled but its group memberships weren't removed. Re-run the offboarding script.")
    if len(incomplete):
        st.dataframe(incomplete[["Date", "SamAccountName", "Department", "PerformedBy"]],
                     hide_index=True, width="stretch",
                     column_config={"Date": st.column_config.DateColumn(format="MMM D, YYYY"),
                                    "SamAccountName": "Username", "PerformedBy": "Performed by"})
    else:
        st.markdown("<div class='empty'>Every offboarding is complete.</div>", unsafe_allow_html=True)

    heading("Change log")
    st.dataframe(ch.sort_values("Date", ascending=False), hide_index=True, width="stretch",
                 column_config={"Date": st.column_config.DateColumn(format="MMM D, YYYY"),
                                "SamAccountName": "Username", "PerformedBy": "Performed by",
                                "GroupsRemoved": "Groups removed"})

st.markdown(f"<div class='foot'>Sample data for a fictional {len(users)}-person organization. Replace the CSV files "
            f"in the data folder with exports from Active Directory, your ticketing system and inventory scripts."
            f"</div>", unsafe_allow_html=True)
